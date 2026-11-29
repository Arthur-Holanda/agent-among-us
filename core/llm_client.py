"""Encapsulador de LLMs para o Among Us dos Agentes.

Responsabilidades:
- Carregamento híbrido de credenciais e configurações (os.environ via python-dotenv
  com fallback para st.secrets no Streamlit Cloud), sem jamais expor chaves reais.
- Rotação thread-safe (round-robin) para chaves Groq (1..5) e Gemini (1..3).
- Parser tolerante de JSON estruturado (`parse_agent_json`) com sinalização
  `parse_repaired`.
- Política fail-fast com retry entre chaves Groq e fallback silencioso para Gemini,
  lançando `LLMUnavailableError` apenas quando todas as tentativas falham.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
import logging
import os
import re
import threading
import time
from typing import Any, Literal, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

# Compatibilidade progressiva entre Etapa 1 e Etapa 2:
# Usa os contratos canônicos de `core.models` assim que estiverem disponíveis.
try:
    from core.models import AgentTurnOutput, CallMetric, GamePhase, RoleId
except ImportError:  # pragma: no cover - fallback usado apenas antes da Etapa 2

    class RoleId(str, Enum):
        FINANCEIRO = "financeiro"
        RH = "rh"
        CONTROLADORIA = "controladoria"
        COMPRAS = "compras"
        CHEFE = "chefe"

    class GamePhase(str, Enum):
        START = "START"
        LOBBY = "LOBBY"
        VOTING_SCENARIO = "VOTING_SCENARIO"
        PHASE1_R1 = "PHASE1_R1"
        PHASE1_R2 = "PHASE1_R2"
        INTERROGATION_VOTE = "INTERROGATION_VOTE"
        INTERROGATION_ANSWERS = "INTERROGATION_ANSWERS"
        VOTE_1 = "VOTE_1"
        VOTE_1_RESULT = "VOTE_1_RESULT"
        PHASE2_CRISIS = "PHASE2_CRISIS"
        VOTE_2 = "VOTE_2"
        AUDIT = "AUDIT"

    class AgentTurnOutput(BaseModel):
        pensamento_privado: str = Field(..., min_length=1)
        fala_publica: str = Field(..., min_length=1)
        decisao_curta: str = Field(..., min_length=1)

    class CallMetric(BaseModel):
        phase: GamePhase
        role_id: RoleId
        provider: Literal["groq", "gemini", "replay"]
        model: str
        key_label: str
        latency_ms: int
        prompt_tokens: int
        completion_tokens: int
        fallback_triggered: bool = False
        parse_repaired: bool = False


logger = logging.getLogger(__name__)

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_HOST_PIN = "2026"
DEFAULT_TIMEOUT_SECONDS = 8.0
GEMINI_MIN_TIMEOUT_MS = 10_000  # Google GenAI API rejeita deadline manual < 10s (400 INVALID_ARGUMENT)
GROQ_TEMPERATURE = 0.7
# gpt-oss-120b soma tokens de raciocínio interno + JSON final em max_completion_tokens
GROQ_MAX_COMPLETION_TOKENS = 800
GROQ_REASONING_EFFORT = "low"
GEMINI_TEMPERATURE = 0.7

_PLACEHOLDER_KEYS = {"", "gsk_...", "AIza...", "your_key_here", "changeme"}
_CODE_FENCE_OPEN_RE = re.compile(r"^\s*```(?:json)?\s*", re.IGNORECASE)
_CODE_FENCE_CLOSE_RE = re.compile(r"\s*```\s*$")
_JSON_OBJECT_RE = re.compile(r"\{[\s\S]*\}")


class LLMUnavailableError(RuntimeError):
    """Lançada quando todas as tentativas (Groq e Gemini) falham.

    Permite ao Host ativar imediatamente o Modo Replay Offline (Plano C).
    """


@dataclass(frozen=True)
class _KeySlot:
    label: str
    api_key: str = field(repr=False)


def get_config_value(key: str, default: Optional[str] = None) -> Optional[str]:
    """Lê configuração primeiro em `os.environ` e, se ausente, em `st.secrets`."""
    env_val = os.environ.get(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()

    try:
        import streamlit as st  # type: ignore

        if key in st.secrets:
            secret_val = st.secrets[key]
            if secret_val is not None and str(secret_val).strip() != "":
                return str(secret_val).strip()
    except Exception:
        # Execuções em CLI, testes unitários ou sem secrets.toml caem aqui sem erro.
        pass

    return default


def get_host_pin() -> str:
    """Retorna o PIN configurado para autenticação do apresentador."""
    load_dotenv(override=False)
    return get_config_value("HOST_PIN", DEFAULT_HOST_PIN) or DEFAULT_HOST_PIN


def _is_usable_api_key(value: Optional[str]) -> bool:
    if value is None:
        return False
    cleaned = value.strip()
    return bool(cleaned) and cleaned not in _PLACEHOLDER_KEYS


def _sanitize_error_message(message: str, slots: list[_KeySlot]) -> str:
    """Remove qualquer vestígio de chave real de mensagens de log ou exceção."""
    sanitized = message
    for slot in slots:
        if slot.api_key and slot.api_key in sanitized:
            sanitized = sanitized.replace(slot.api_key, f"<REDACTED:{slot.label}>")
    return sanitized


def _validate_non_empty_output(data: Any) -> AgentTurnOutput:
    output = AgentTurnOutput.model_validate(data)
    pensamento = output.pensamento_privado.strip()
    fala = output.fala_publica.strip()
    decisao = output.decisao_curta.strip()
    if not pensamento or not fala or not decisao:
        raise ValueError("Campos obrigatórios de AgentTurnOutput não podem ser vazios.")
    return AgentTurnOutput(
        pensamento_privado=pensamento,
        fala_publica=fala,
        decisao_curta=decisao,
    )


def parse_agent_json(raw_text: str) -> tuple[AgentTurnOutput, bool]:
    """Faz parsing tolerante da resposta JSON do LLM.

    Fluxo:
    1. Tenta `json.loads()` direto e valida com `AgentTurnOutput.model_validate()`.
    2. Se falhar, remove cercas Markdown (```json ... ```) e extrai o objeto JSON
       via regex `r"\\{[\\s\\S]*\\}"`, marcando `parse_repaired=True`.
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Resposta vazia recebida do LLM.")

    stripped = raw_text.strip()

    # Caminho feliz: JSON puro direto
    try:
        parsed = json.loads(stripped)
        return _validate_non_empty_output(parsed), False
    except (json.JSONDecodeError, ValidationError, ValueError):
        pass

    # Caminho de reparo: remove cercas Markdown e textos residuais fora do JSON
    cleaned = _CODE_FENCE_OPEN_RE.sub("", stripped)
    cleaned = _CODE_FENCE_CLOSE_RE.sub("", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
        return _validate_non_empty_output(parsed), True
    except (json.JSONDecodeError, ValidationError, ValueError):
        pass

    match = _JSON_OBJECT_RE.search(cleaned)
    if not match:
        raise ValueError("Nenhum objeto JSON válido encontrado na resposta do LLM.")

    extracted = match.group(0)
    try:
        parsed = json.loads(extracted)
        return _validate_non_empty_output(parsed), True
    except (json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise ValueError(f"Falha ao validar JSON extraído do LLM: {exc}") from exc


class LLMClient:
    """Encapsulador thread-safe com pool Groq (round-robin) e fallback Gemini."""

    def __init__(
        self,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        load_env_file: bool = True,
        groq_model: Optional[str] = None,
        gemini_model: Optional[str] = None,
    ) -> None:
        if load_env_file:
            load_dotenv(override=False)

        self.timeout_seconds = float(timeout_seconds)
        self.groq_model = groq_model or get_config_value("GROQ_MODEL", DEFAULT_GROQ_MODEL) or DEFAULT_GROQ_MODEL
        self.gemini_model = (
            gemini_model or get_config_value("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL
        )
        self.host_pin = get_config_value("HOST_PIN", DEFAULT_HOST_PIN) or DEFAULT_HOST_PIN

        self._groq_slots: list[_KeySlot] = self._load_key_pool("GROQ_API_KEY_", "GROQ_#", max_slots=5)
        self._gemini_slots: list[_KeySlot] = self._load_key_pool("GEMINI_API_KEY_", "GEMINI_#", max_slots=3)

        self._groq_lock = threading.Lock()
        self._gemini_lock = threading.Lock()
        self._groq_idx = 0
        self._gemini_idx = 0

    @staticmethod
    def _load_key_pool(env_prefix: str, label_prefix: str, max_slots: int) -> list[_KeySlot]:
        slots: list[_KeySlot] = []
        for idx in range(1, max_slots + 1):
            raw_key = get_config_value(f"{env_prefix}{idx}")
            if _is_usable_api_key(raw_key):
                slots.append(_KeySlot(label=f"{label_prefix}{idx}", api_key=raw_key))  # type: ignore[arg-type]
        return slots

    @property
    def has_groq_keys(self) -> bool:
        return len(self._groq_slots) > 0

    @property
    def has_gemini_keys(self) -> bool:
        return len(self._gemini_slots) > 0

    def get_pool_summary(self) -> dict[str, Any]:
        """Retorna resumo seguro (apenas rótulos, nunca valores de chave)."""
        return {
            "groq_model": self.groq_model,
            "groq_keys": [slot.label for slot in self._groq_slots],
            "gemini_model": self.gemini_model,
            "gemini_keys": [slot.label for slot in self._gemini_slots],
        }

    def _acquire_next_groq_slot(self) -> Optional[_KeySlot]:
        with self._groq_lock:
            if not self._groq_slots:
                return None
            slot = self._groq_slots[self._groq_idx % len(self._groq_slots)]
            self._groq_idx = (self._groq_idx + 1) % len(self._groq_slots)
            return slot

    def _acquire_next_gemini_slot(self) -> Optional[_KeySlot]:
        with self._gemini_lock:
            if not self._gemini_slots:
                return None
            slot = self._gemini_slots[self._gemini_idx % len(self._gemini_slots)]
            self._gemini_idx = (self._gemini_idx + 1) % len(self._gemini_slots)
            return slot

    def _call_groq(
        self,
        slot: _KeySlot,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, int, int]:
        from groq import Groq

        client = Groq(
            api_key=slot.api_key,
            timeout=self.timeout_seconds,
            max_retries=0,  # Política fail-fast controlada pelo encapsulador
        )
        kwargs: dict[str, Any] = {
            "model": self.groq_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": GROQ_TEMPERATURE,
            "max_completion_tokens": GROQ_MAX_COMPLETION_TOKENS,
            "reasoning_effort": GROQ_REASONING_EFFORT,
            "response_format": {"type": "json_object"},
            "timeout": self.timeout_seconds,
        }
        response = client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content if response.choices else ""
        usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        return content or "", prompt_tokens, completion_tokens

    def _call_gemini(
        self,
        slot: _KeySlot,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, int, int]:
        from google import genai
        from google.genai import types

        timeout_ms = max(GEMINI_MIN_TIMEOUT_MS, int(self.timeout_seconds * 1000))
        client = genai.Client(
            api_key=slot.api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=GEMINI_TEMPERATURE,
            response_mime_type="application/json",
            response_schema=AgentTurnOutput,
        )
        response = client.models.generate_content(
            model=self.gemini_model,
            contents=user_prompt,
            config=config,
        )

        raw_text = getattr(response, "text", None) or ""
        if not raw_text:
            parsed_obj = getattr(response, "parsed", None)
            if isinstance(parsed_obj, BaseModel):
                raw_text = parsed_obj.model_dump_json()
            elif isinstance(parsed_obj, dict):
                raw_text = json.dumps(parsed_obj, ensure_ascii=False)

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return raw_text, prompt_tokens, completion_tokens

    def invoke_agent_turn(
        self,
        system_prompt: str,
        user_prompt: str,
        phase: GamePhase = GamePhase.PHASE1_R1,
        role_id: RoleId = RoleId.FINANCEIRO,
        *,
        force_gemini: bool = False,
    ) -> tuple[AgentTurnOutput, CallMetric]:
        """Executa um turno de agente com retry fail-fast Groq -> fallback Gemini.

        Política de tentativas:
        - Tentativa 1: Próxima chave Groq (`idx`).
        - Tentativa 2 (se falhar): Próxima chave Groq (`idx + 1`).
        - Tentativa 3 (fallback silencioso): Próxima chave Gemini (`g_idx`).
        - Tentativa 4 (se falhar): Próxima chave Gemini (`g_idx + 1`).
        """
        all_slots = self._groq_slots + self._gemini_slots
        errors: list[str] = []

        # Fase 1: até 2 tentativas no motor principal Groq (exceto se force_gemini=True)
        if not force_gemini and self._groq_slots:
            groq_attempts = min(2, len(self._groq_slots)) if len(self._groq_slots) >= 2 else 2
            for attempt_num in range(1, groq_attempts + 1):
                slot = self._acquire_next_groq_slot()
                if slot is None:
                    break
                start = time.perf_counter()
                try:
                    raw_text, prompt_tokens, completion_tokens = self._call_groq(
                        slot, system_prompt, user_prompt
                    )
                    output, parse_repaired = parse_agent_json(raw_text)
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    metric = CallMetric(
                        phase=phase,
                        role_id=role_id,
                        provider="groq",
                        model=self.groq_model,
                        key_label=slot.label,
                        latency_ms=latency_ms,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        fallback_triggered=False,
                        parse_repaired=parse_repaired,
                    )
                    return output, metric
                except Exception as exc:
                    safe_msg = _sanitize_error_message(str(exc), all_slots)
                    entry = f"Groq tentativa {attempt_num} ({slot.label}): {type(exc).__name__}: {safe_msg}"
                    errors.append(entry)
                    logger.warning(entry)
                    # Se só há 1 chave Groq e o erro não é de parsing, não desperdiça tempo na mesma chave
                    if len(self._groq_slots) == 1 and not isinstance(exc, ValueError):
                        break

        # Fase 2: até 2 tentativas no fallback silencioso Gemini
        if self._gemini_slots:
            gemini_attempts = min(2, len(self._gemini_slots)) if len(self._gemini_slots) >= 2 else 2
            for attempt_num in range(1, gemini_attempts + 1):
                slot = self._acquire_next_gemini_slot()
                if slot is None:
                    break
                start = time.perf_counter()
                try:
                    raw_text, prompt_tokens, completion_tokens = self._call_gemini(
                        slot, system_prompt, user_prompt
                    )
                    output, parse_repaired = parse_agent_json(raw_text)
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    metric = CallMetric(
                        phase=phase,
                        role_id=role_id,
                        provider="gemini",
                        model=self.gemini_model,
                        key_label=slot.label,
                        latency_ms=latency_ms,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        fallback_triggered=True,
                        parse_repaired=parse_repaired,
                    )
                    return output, metric
                except Exception as exc:
                    safe_msg = _sanitize_error_message(str(exc), all_slots)
                    entry = f"Gemini tentativa {attempt_num} ({slot.label}): {type(exc).__name__}: {safe_msg}"
                    errors.append(entry)
                    logger.warning(entry)
                    if len(self._gemini_slots) == 1 and not isinstance(exc, ValueError):
                        break

        if not errors:
            raise LLMUnavailableError(
                "Nenhuma chave de API configurada (GROQ_API_KEY_1..5 ou GEMINI_API_KEY_1..3). "
                "Ative o Modo Replay Offline ou configure o arquivo .env."
            )

        raise LLMUnavailableError(
            "Todas as tentativas de LLM falharam (Groq + fallback Gemini). "
            "Ative o Modo Replay Offline. Detalhes: " + " | ".join(errors)
        )
