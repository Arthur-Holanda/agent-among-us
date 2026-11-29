"""Contratos de dados imutáveis e Enums centrais do Among Us dos Agentes.

Atenção: Este módulo define o contrato central do projeto. Telas, prompts,
orquestrador e encapsulador de LLMs devem usar exclusivamente estes schemas.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict


class RoleId(str, Enum):
    """Os 4 suspeitos (setores da empresa) + Controlador Determinístico (Diretoria)."""

    FINANCEIRO = "financeiro"
    RH = "rh"
    CONTROLADORIA = "controladoria"
    COMPRAS = "compras"
    CHEFE = "chefe"


SUSPECT_ROLES: tuple[RoleId, ...] = (
    RoleId.FINANCEIRO,
    RoleId.RH,
    RoleId.CONTROLADORIA,
    RoleId.COMPRAS,
)


class GamePhase(str, Enum):
    """Máquina de estados global da partida."""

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
    """Schema estruturado obrigatório retornado pelo LLM a cada turno."""

    model_config = ConfigDict(frozen=True)

    pensamento_privado: str
    fala_publica: str
    decisao_curta: str


class ChatMessage(BaseModel):
    """Mensagem registrada no Blackboard durante a partida."""

    model_config = ConfigDict(frozen=True)

    msg_id: str
    phase: GamePhase
    role_id: RoleId
    covering_role_id: Optional[RoleId] = None
    fala_publica: str
    pensamento_privado: str
    decisao_curta: str
    is_impostor_msg: bool = False
    timestamp: float


class CallMetric(BaseModel):
    """Telemetria nativa de observabilidade MLOps por chamada de agente."""

    model_config = ConfigDict(frozen=True)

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


class PlayerRecord(BaseModel):
    """Participante da plateia conectado pelo celular."""

    model_config = ConfigDict(frozen=True)

    player_id: str
    username: str
