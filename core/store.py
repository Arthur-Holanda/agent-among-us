"""Estado global Singleton thread-safe (`GameStore`) da partida.

Gerencia jogadores, urnas isoladas de votação, máquina de estados (`GamePhase`),
Blackboard de mensagens/decisões e métricas de telemetria MLOps sob `threading.RLock`.
"""

from __future__ import annotations

import html
import random
import re
import threading
import time
from typing import Literal, Optional
import uuid

import streamlit as st

from core.models import (
    SUSPECT_ROLES,
    CallMetric,
    ChatMessage,
    GamePhase,
    PlayerRecord,
    RoleId,
)

VOTE_BUCKETS: tuple[str, ...] = ("scenario", "interrogation", "vote_1", "vote_2")
MAX_USERNAME_LENGTH = 20
DEFAULT_BOARD_PLACEHOLDER = "Aguardando proposta inicial..."
_WHITESPACE_RE = re.compile(r"\s+")


def _empty_votes() -> dict[str, dict[str, str]]:
    return {bucket: {} for bucket in VOTE_BUCKETS}


def _initial_decision_board() -> dict[RoleId, str]:
    return {role: DEFAULT_BOARD_PLACEHOLDER for role in SUSPECT_ROLES}


class GameStore:
    """Repositório global em memória protegido por `threading.RLock`."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.state_version: int = 0
        self._init_game_fields()

    def _init_game_fields(self) -> None:
        self.phase: GamePhase = GamePhase.START
        self.replay_mode: bool = False
        self.players: dict[str, PlayerRecord] = {}
        self.votes: dict[str, dict[str, str]] = _empty_votes()
        self.scenario_id: Optional[str] = None
        self.impostor_role: Optional[RoleId] = None
        self.alive_roles: list[RoleId] = list(SUSPECT_ROLES)
        self.fired_roles: list[RoleId] = []
        self.covering_map: dict[RoleId, RoleId] = {}
        self.selected_question: Optional[str] = None
        self.messages: list[ChatMessage] = []
        self.visible_messages_count: int = 0
        self.decision_board: dict[RoleId, str] = _initial_decision_board()
        self.metrics: list[CallMetric] = []
        self.vote_1_summary: dict[str, int] = {}
        self.vote_2_summary: dict[str, int] = {}
        self.vote_1_outcome: Optional[str] = None
        self.winner: Optional[Literal["TURMA", "SABOTADOR"]] = None
        self.phase_started_at: float = time.time()
        self.reading_started_at: Optional[float] = None

    def open_lobby(self) -> None:
        with self.lock:
            self.phase = GamePhase.LOBBY
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1

    def open_scenario_voting(self) -> None:
        with self.lock:
            self.votes["scenario"].clear()
            self.phase = GamePhase.VOTING_SCENARIO
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1

    def set_phase(self, new_phase: GamePhase) -> None:
        """Transiciona a fase de forma segura e limpa a urna ao abrir nova votação."""
        with self.lock:
            if new_phase == GamePhase.VOTING_SCENARIO:
                self.votes["scenario"].clear()
            elif new_phase == GamePhase.INTERROGATION_VOTE:
                self.votes["interrogation"].clear()
            elif new_phase == GamePhase.VOTE_1:
                self.votes["vote_1"].clear()
            elif new_phase == GamePhase.VOTE_2:
                self.votes["vote_2"].clear()
            self.phase = new_phase
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1

    def set_replay_mode(self, enabled: bool) -> None:
        with self.lock:
            self.replay_mode = bool(enabled)
            self.state_version += 1

    def register_player(self, username: str) -> PlayerRecord:
        """Registra participante com sanitização HTML e deduplicação (`#2`, `#3`...).

        Aceita entradas mesmo após o Lobby para não travar atrasados de Wi-Fi.
        """
        with self.lock:
            normalized = _WHITESPACE_RE.sub(" ", (username or "").strip())
            base_raw = normalized[:MAX_USERNAME_LENGTH].strip() or "Anônimo"

            existing_lower = {p.username.lower() for p in self.players.values()}

            candidate_safe = html.escape(base_raw, quote=True)
            if candidate_safe.lower() in existing_lower:
                suffix_num = 2
                while True:
                    suffix = f"#{suffix_num}"
                    allowed_base_len = max(1, MAX_USERNAME_LENGTH - len(suffix))
                    candidate_raw = f"{base_raw[:allowed_base_len].rstrip()}{suffix}"
                    candidate_safe = html.escape(candidate_raw, quote=True)
                    if candidate_safe.lower() not in existing_lower:
                        break
                    suffix_num += 1

            player_id = uuid.uuid4().hex[:8]
            while player_id in self.players:
                player_id = uuid.uuid4().hex[:8]

            record = PlayerRecord(player_id=player_id, username=candidate_safe)
            self.players[player_id] = record
            return record

    def cast_vote(self, bucket: str, player_id: str, choice: str) -> bool:
        """Registra no máximo 1 voto por `player_id` em cada urna isolada."""
        with self.lock:
            if bucket not in self.votes:
                return False
            if player_id not in self.players:
                return False
            if not isinstance(choice, str) or not choice.strip():
                return False
            cleaned_choice = choice.strip()
            if player_id in self.votes[bucket]:
                return False
            if bucket in ("vote_1", "vote_2"):
                valid_role_values = {role.value for role in self.alive_roles}
                if cleaned_choice not in valid_role_values:
                    return False

            self.votes[bucket][player_id] = cleaned_choice
            return True

    def get_vote_count(self, bucket: str) -> int:
        with self.lock:
            return len(self.votes.get(bucket, {}))

    def has_voted(self, bucket: str, player_id: str) -> bool:
        with self.lock:
            return player_id in self.votes.get(bucket, {})

    def close_scenario_voting(self, scenario_ids: list[str]) -> str:
        """Apura cenário vencedor (desempate aleatório), sorteia impostor e vai para PHASE1_R1."""
        if not scenario_ids:
            raise ValueError("scenario_ids não pode ser vazio.")

        with self.lock:
            counts: dict[str, int] = {sid: 0 for sid in scenario_ids}
            for choice in self.votes["scenario"].values():
                if choice in counts:
                    counts[choice] += 1

            max_votes = max(counts.values())
            leaders = [sid for sid, total in counts.items() if total == max_votes]
            winning_scenario = random.choice(leaders)

            self.scenario_id = winning_scenario
            self.alive_roles = list(SUSPECT_ROLES)
            self.fired_roles = []
            self.covering_map = {}
            self.impostor_role = random.choice(self.alive_roles)
            self.phase = GamePhase.PHASE1_R1
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1
            return winning_scenario

    def close_interrogation_voting(self, questions: list[str]) -> str:
        """Apura pergunta vencedora (desempate aleatório) e avança para INTERROGATION_ANSWERS."""
        if not questions:
            raise ValueError("questions não pode ser vazio.")

        with self.lock:
            counts: dict[str, int] = {q: 0 for q in questions}
            for choice in self.votes["interrogation"].values():
                if choice in counts:
                    counts[choice] += 1

            max_votes = max(counts.values())
            leaders = [q for q, total in counts.items() if total == max_votes]
            winning_question = random.choice(leaders)

            self.selected_question = winning_question
            self.phase = GamePhase.INTERROGATION_ANSWERS
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1
            return winning_question

    def close_dismissal_vote(self, vote_number: Literal[1, 2]) -> dict[str, int]:
        """Apura a 1ª ou 2ª votação de demissão aplicando as regras oficiais de empate."""
        if vote_number not in (1, 2):
            raise ValueError("vote_number deve ser 1 ou 2.")

        bucket = "vote_1" if vote_number == 1 else "vote_2"

        with self.lock:
            summary: dict[str, int] = {role.value: 0 for role in self.alive_roles}
            for choice in self.votes[bucket].values():
                if choice in summary:
                    summary[choice] += 1

            max_votes = max(summary.values(), default=0)
            leaders = [role_val for role_val, count in summary.items() if count == max_votes]
            is_tie = (max_votes == 0) or (len(leaders) != 1)

            if vote_number == 1:
                self.vote_1_summary = dict(summary)
                if is_tie:
                    self.vote_1_outcome = "TIE"
                    self.phase = GamePhase.VOTE_1_RESULT
                else:
                    target_role = RoleId(leaders[0])
                    if target_role == self.impostor_role:
                        self.alive_roles.remove(target_role)
                        self.fired_roles.append(target_role)
                        self.winner = "TURMA"
                        self.vote_1_outcome = "HIT_IMPOSTOR"
                        self.phase = GamePhase.AUDIT
                    else:
                        self.alive_roles.remove(target_role)
                        self.fired_roles.append(target_role)
                        if self.alive_roles:
                            coverer = random.choice(self.alive_roles)
                            self.covering_map[coverer] = target_role
                        self.vote_1_outcome = "FIRED_INNOCENT"
                        self.phase = GamePhase.VOTE_1_RESULT
            else:
                self.vote_2_summary = dict(summary)
                if not is_tie:
                    target_role = RoleId(leaders[0])
                    if target_role in self.alive_roles:
                        self.alive_roles.remove(target_role)
                        self.fired_roles.append(target_role)
                    if target_role == self.impostor_role:
                        self.winner = "TURMA"
                    else:
                        self.winner = "SABOTADOR"
                else:
                    # Empate na votação final dá vitória ao sabotador
                    self.winner = "SABOTADOR"
                self.phase = GamePhase.AUDIT

            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1
            return dict(summary)

    def append_round_messages(
        self,
        msgs: list[ChatMessage],
        metrics: list[CallMetric],
        board_updates: dict[RoleId, str],
    ) -> None:
        """Grava falas, métricas e atualiza o Quadro de Decisões em lote.

        Mantém `visible_messages_count` no ponto anterior para revelação 1 fala por clique.
        """
        with self.lock:
            self.messages.extend(msgs)
            self.metrics.extend(metrics)
            for role, summary_text in board_updates.items():
                if role in SUSPECT_ROLES and isinstance(summary_text, str) and summary_text.strip():
                    self.decision_board[role] = summary_text.strip()
            self.phase_started_at = time.time()
            self.reading_started_at = None
            self.state_version += 1

    def reveal_next_message(self) -> bool:
        """Revela 1 fala adicional no telão sem bloqueio (`time.sleep`)."""
        with self.lock:
            if self.visible_messages_count < len(self.messages):
                self.visible_messages_count += 1
                if self.visible_messages_count == len(self.messages):
                    self.reading_started_at = time.time()
                return True
            return False

    def reset_game(self) -> None:
        """Zera completamente a partida para `GamePhase.START` preservando incremento de versão."""
        with self.lock:
            self._init_game_fields()
            self.state_version += 1


@st.cache_resource
def get_store() -> GameStore:
    """Retorna a instância Singleton global compartilhada entre Host e Plateia."""
    return GameStore()
