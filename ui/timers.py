"""Temporizadores configuráveis via Secrets / variáveis de ambiente.

Não importa `llm_client` nem `orchestrator`, podendo ser usado tanto nas telas do
Host quanto na tela da Plateia sem quebrar o isolamento da plateia.

Chaves suportadas (em `.streamlit/secrets.toml`, Streamlit Cloud Secrets ou `.env`):
- `READING_TIMER_SECONDS`: segundos de leitura após todos os agentes terminarem de falar na rodada (padrão: 20; 0 desativa).
- `VOTING_TIMER_SECONDS`: segundos para cada etapa de votação (padrão: 30; 0 desativa).
"""

from __future__ import annotations

import html
import math
import os
import time
from typing import Optional

from dotenv import load_dotenv

READING_TIMER_KEY = "READING_TIMER_SECONDS"
VOTING_TIMER_KEY = "VOTING_TIMER_SECONDS"

DEFAULT_READING_TIMER_SECONDS = 20
DEFAULT_VOTING_TIMER_SECONDS = 30


def _read_config(key: str) -> Optional[str]:
    """Lê a configuração primeiro em `os.environ` e, se ausente, em `st.secrets`."""
    load_dotenv(override=False)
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
        # Execuções em testes ou sem secrets.toml caem no valor padrão.
        pass

    return None


def _parse_seconds(raw: Optional[str], default: int) -> int:
    if raw is None:
        return default
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return default
    if value <= 0:
        return 0
    return value


def get_reading_timer_seconds() -> int:
    """Retorna o tempo (em segundos) de leitura após o fim das falas de uma rodada (0 = desativado)."""
    return _parse_seconds(_read_config(READING_TIMER_KEY), DEFAULT_READING_TIMER_SECONDS)


def get_voting_timer_seconds() -> int:
    """Retorna o tempo (em segundos) para cada etapa de votação (0 = desativado)."""
    return _parse_seconds(_read_config(VOTING_TIMER_KEY), DEFAULT_VOTING_TIMER_SECONDS)


def remaining_seconds(
    started_at: Optional[float],
    duration_seconds: int,
    *,
    now: Optional[float] = None,
) -> Optional[int]:
    """Calcula quantos segundos inteiros restam (None se o temporizador estiver desativado/não iniciado)."""
    if duration_seconds <= 0 or started_at is None:
        return None
    current = time.time() if now is None else now
    elapsed = max(0.0, current - started_at)
    left = duration_seconds - elapsed
    if left <= 0.0:
        return 0
    return min(duration_seconds, int(math.ceil(left)))


def timer_banner_html(
    label: str,
    remaining: int,
    total: int,
    *,
    paused: bool = False,
) -> str:
    """Renderiza barra regressiva de alto contraste para telão e celular."""
    safe_total = max(1, int(total))
    safe_rem = max(0, min(int(remaining), safe_total))
    pct = int(round((safe_rem / safe_total) * 100))

    if paused:
        cor = "#9AA4B2"
        texto = f"⏸️ {label}: pausado ({safe_rem}s)"
    elif safe_rem == 0:
        cor = "#E53935"
        texto = f"⏱️ {label}: tempo esgotado!"
    elif safe_rem <= 5:
        cor = "#E53935"
        texto = f"⏱️ {label}: {safe_rem}s"
    elif safe_rem <= 10:
        cor = "#F9A825"
        texto = f"⏱️ {label}: {safe_rem}s"
    else:
        cor = "#00ACC1"
        texto = f"⏱️ {label}: {safe_rem}s"

    return (
        f'<div class="timer-box" style="--timer-color: {cor};">'
        f'<div class="timer-header"><span>{html.escape(texto, quote=True)}</span>'
        f'<span class="timer-total">limite: {safe_total}s</span></div>'
        f'<div class="timer-track"><div class="timer-fill" style="width: {pct}%;"></div></div>'
        "</div>"
    )
