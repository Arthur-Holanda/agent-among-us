"""Testes unitários e de concorrência para `core/models.py` e `core/store.py`.

Execução:
    python -m unittest tests/test_store.py -v
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.models import (  # noqa: E402
    SUSPECT_ROLES,
    AgentTurnOutput,
    CallMetric,
    ChatMessage,
    GamePhase,
    PlayerRecord,
    RoleId,
)
from core.store import GameStore, get_store  # noqa: E402


class TestModelsContracts(unittest.TestCase):
    """Garante integridade e imutabilidade dos contratos Pydantic."""

    def test_enums_values(self) -> None:
        self.assertEqual(
            [r.value for r in RoleId],
            ["financeiro", "rh", "controladoria", "compras", "chefe"],
        )
        self.assertEqual(
            [p.value for p in GamePhase],
            [
                "START",
                "LOBBY",
                "VOTING_SCENARIO",
                "PHASE1_R1",
                "PHASE1_R2",
                "INTERROGATION_VOTE",
                "INTERROGATION_ANSWERS",
                "VOTE_1",
                "VOTE_1_RESULT",
                "PHASE2_CRISIS",
                "VOTE_2",
                "AUDIT",
            ],
        )

    def test_models_are_immutable(self) -> None:
        out = AgentTurnOutput(
            pensamento_privado="Plano secreto",
            fala_publica="Fala curta em português",
            decisao_curta="Resumo técnico",
        )
        with self.assertRaises(ValidationError):
            out.fala_publica = "Tentativa de mutação"  # type: ignore[misc]


class TestGameStore(unittest.TestCase):
    """Testa concorrência, votos únicos, sanitização, desempates e regras de demissão."""

    def setUp(self) -> None:
        self.store = GameStore()

    def test_register_player_sanitizes_html_and_deduplicates(self) -> None:
        p1 = self.store.register_player("<b>Ana</b>")
        self.assertEqual(p1.username, "&lt;b&gt;Ana&lt;/b&gt;")
        self.assertEqual(len(p1.player_id), 8)

        p2 = self.store.register_player("Maria")
        p3 = self.store.register_player("Maria")
        p4 = self.store.register_player("maria")
        self.assertEqual(p2.username, "Maria")
        self.assertEqual(p3.username, "Maria#2")
        self.assertEqual(p4.username, "maria#3")

        # Aceita jogadores atrasados mesmo após o Lobby (ex.: durante PHASE1_R1)
        self.store.set_phase(GamePhase.PHASE1_R1)
        late = self.store.register_player("AtrasadoWiFi")
        self.assertIn(late.player_id, self.store.players)

    def test_duplicate_vote_blocked_and_invalid_player_rejected(self) -> None:
        p1 = self.store.register_player("João")
        self.store.open_scenario_voting()

        self.assertTrue(self.store.cast_vote("scenario", p1.player_id, "clinica_popular"))
        # Segundo voto na mesma urna deve ser bloqueado
        self.assertFalse(self.store.cast_vote("scenario", p1.player_id, "fechamento_trimestre"))
        self.assertEqual(self.store.votes["scenario"][p1.player_id], "clinica_popular")

        # Player inexistente deve ser bloqueado
        self.assertFalse(self.store.cast_vote("scenario", "deadbeef", "clinica_popular"))
        # Urna inválida deve ser bloqueada
        self.assertFalse(self.store.cast_vote("urna_invalida", p1.player_id, "clinica_popular"))
        # Chefe nunca pode receber voto de demissão
        self.assertFalse(self.store.cast_vote("vote_1", p1.player_id, RoleId.CHEFE.value))

    def test_concurrent_30_threads_registration_and_voting(self) -> None:
        self.store.open_scenario_voting()
        scenarios = ["clinica_popular", "fechamento_trimestre", "moderador_campus"]

        def worker(idx: int) -> tuple[str, bool, bool]:
            player = self.store.register_player(f"Aluno_{idx % 5}")
            first_vote = self.store.cast_vote("scenario", player.player_id, scenarios[idx % 3])
            duplicate_vote = self.store.cast_vote("scenario", player.player_id, scenarios[(idx + 1) % 3])
            return player.player_id, first_vote, duplicate_vote

        with ThreadPoolExecutor(max_workers=30) as pool:
            results = list(pool.map(worker, range(30)))

        self.assertEqual(len(self.store.players), 30)
        self.assertEqual(self.store.get_vote_count("scenario"), 30)
        self.assertTrue(all(first for _, first, _ in results))
        self.assertTrue(all(not dup for _, _, dup in results))
        # Todos os apelidos deduplicados devem ser únicos (case-insensitive)
        usernames = [p.username.lower() for p in self.store.players.values()]
        self.assertEqual(len(usernames), len(set(usernames)))

    def test_close_scenario_voting_random_tiebreak_and_impostor_draw(self) -> None:
        self.store.open_scenario_voting()
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        self.store.cast_vote("scenario", p1.player_id, "clinica_popular")
        self.store.cast_vote("scenario", p2.player_id, "fechamento_trimestre")

        scenarios = ["clinica_popular", "fechamento_trimestre", "moderador_campus"]
        with patch("core.store.random.choice", side_effect=["fechamento_trimestre", RoleId.RH]) as mock_choice:
            winner = self.store.close_scenario_voting(scenarios)

        self.assertEqual(winner, "fechamento_trimestre")
        self.assertEqual(self.store.scenario_id, "fechamento_trimestre")
        self.assertEqual(self.store.impostor_role, RoleId.RH)
        self.assertEqual(self.store.phase, GamePhase.PHASE1_R1)
        # Primeiro random.choice recebeu apenas os 2 empatados na liderança
        leaders_arg = mock_choice.call_args_list[0][0][0]
        self.assertCountEqual(leaders_arg, ["clinica_popular", "fechamento_trimestre"])

    def test_close_interrogation_voting_random_tiebreak(self) -> None:
        self.store.set_phase(GamePhase.INTERROGATION_VOTE)
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        questions = ["Q1", "Q2", "Q3", "Q4"]
        self.store.cast_vote("interrogation", p1.player_id, "Q2")
        self.store.cast_vote("interrogation", p2.player_id, "Q4")

        with patch("core.store.random.choice", return_value="Q4") as mock_choice:
            chosen = self.store.close_interrogation_voting(questions)

        self.assertEqual(chosen, "Q4")
        self.assertEqual(self.store.selected_question, "Q4")
        self.assertEqual(self.store.phase, GamePhase.INTERROGATION_ANSWERS)
        self.assertCountEqual(mock_choice.call_args[0][0], ["Q2", "Q4"])

    def test_vote_1_tie_nobody_fired(self) -> None:
        self.store.impostor_role = RoleId.COMPRAS
        self.store.set_phase(GamePhase.VOTE_1)
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        self.store.cast_vote("vote_1", p1.player_id, RoleId.FINANCEIRO.value)
        self.store.cast_vote("vote_1", p2.player_id, RoleId.RH.value)

        summary = self.store.close_dismissal_vote(1)
        self.assertEqual(summary["financeiro"], 1)
        self.assertEqual(summary["rh"], 1)
        self.assertEqual(self.store.vote_1_outcome, "TIE")
        self.assertEqual(self.store.phase, GamePhase.VOTE_1_RESULT)
        self.assertEqual(self.store.fired_roles, [])
        self.assertEqual(len(self.store.alive_roles), 4)
        self.assertEqual(self.store.covering_map, {})
        self.assertIsNone(self.store.winner)

    def test_vote_1_hits_impostor_ends_in_audit(self) -> None:
        self.store.impostor_role = RoleId.CONTROLADORIA
        self.store.set_phase(GamePhase.VOTE_1)
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        self.store.cast_vote("vote_1", p1.player_id, RoleId.CONTROLADORIA.value)
        self.store.cast_vote("vote_1", p2.player_id, RoleId.CONTROLADORIA.value)

        self.store.close_dismissal_vote(1)
        self.assertEqual(self.store.vote_1_outcome, "HIT_IMPOSTOR")
        self.assertEqual(self.store.winner, "TURMA")
        self.assertEqual(self.store.phase, GamePhase.AUDIT)
        self.assertIn(RoleId.CONTROLADORIA, self.store.fired_roles)
        self.assertNotIn(RoleId.CONTROLADORIA, self.store.alive_roles)

    def test_vote_1_fires_innocent_assigns_cover_and_vote_2_tie_sabotador_wins(self) -> None:
        self.store.impostor_role = RoleId.COMPRAS
        self.store.set_phase(GamePhase.VOTE_1)
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        p3 = self.store.register_player("C")
        self.store.cast_vote("vote_1", p1.player_id, RoleId.FINANCEIRO.value)
        self.store.cast_vote("vote_1", p2.player_id, RoleId.FINANCEIRO.value)
        self.store.cast_vote("vote_1", p3.player_id, RoleId.RH.value)

        with patch("core.store.random.choice", return_value=RoleId.CONTROLADORIA):
            self.store.close_dismissal_vote(1)

        self.assertEqual(self.store.vote_1_outcome, "FIRED_INNOCENT")
        self.assertEqual(self.store.phase, GamePhase.VOTE_1_RESULT)
        self.assertEqual(self.store.fired_roles, [RoleId.FINANCEIRO])
        self.assertNotIn(RoleId.FINANCEIRO, self.store.alive_roles)
        self.assertEqual(self.store.covering_map, {RoleId.CONTROLADORIA: RoleId.FINANCEIRO})
        self.assertIsNone(self.store.winner)

        # Voto 2: agente demitido não pode mais receber voto; empate dá vitória ao SABOTADOR
        self.store.set_phase(GamePhase.VOTE_2)
        self.assertFalse(self.store.cast_vote("vote_2", p1.player_id, RoleId.FINANCEIRO.value))
        self.assertTrue(self.store.cast_vote("vote_2", p1.player_id, RoleId.COMPRAS.value))
        self.assertTrue(self.store.cast_vote("vote_2", p2.player_id, RoleId.RH.value))

        summary2 = self.store.close_dismissal_vote(2)
        self.assertEqual(summary2["compras"], 1)
        self.assertEqual(summary2["rh"], 1)
        self.assertEqual(self.store.winner, "SABOTADOR")
        self.assertEqual(self.store.phase, GamePhase.AUDIT)

    def test_vote_2_hits_impostor_turma_wins(self) -> None:
        self.store.impostor_role = RoleId.COMPRAS
        self.store.set_phase(GamePhase.VOTE_2)
        p1 = self.store.register_player("A")
        p2 = self.store.register_player("B")
        self.store.cast_vote("vote_2", p1.player_id, RoleId.COMPRAS.value)
        self.store.cast_vote("vote_2", p2.player_id, RoleId.COMPRAS.value)

        self.store.close_dismissal_vote(2)
        self.assertEqual(self.store.winner, "TURMA")
        self.assertEqual(self.store.phase, GamePhase.AUDIT)

    def test_append_messages_reveal_and_reset(self) -> None:
        msg = ChatMessage(
            msg_id="m1",
            phase=GamePhase.PHASE1_R1,
            role_id=RoleId.FINANCEIRO,
            fala_publica="Vamos separar banco analítico do banco transacional.",
            pensamento_privado="Proteger latência do OLTP.",
            decisao_curta="Pagamentos só com dupla aprovação.",
            is_impostor_msg=False,
            timestamp=time.time(),
        )
        metric = CallMetric(
            phase=GamePhase.PHASE1_R1,
            role_id=RoleId.FINANCEIRO,
            provider="groq",
            model="openai/gpt-oss-120b",
            key_label="GROQ_#1",
            latency_ms=750,
            prompt_tokens=200,
            completion_tokens=140,
        )
        self.store.append_round_messages(
            [msg],
            [metric],
            {RoleId.FINANCEIRO: "Pagamentos só com dupla aprovação."},
        )
        self.assertEqual(len(self.store.messages), 1)
        self.assertEqual(self.store.visible_messages_count, 0)
        self.assertEqual(
            self.store.decision_board[RoleId.FINANCEIRO],
            "Pagamentos só com dupla aprovação.",
        )

        self.assertTrue(self.store.reveal_next_message())
        self.assertEqual(self.store.visible_messages_count, 1)
        self.assertFalse(self.store.reveal_next_message())

        version_before_reset = self.store.state_version
        self.store.reset_game()
        self.assertEqual(self.store.phase, GamePhase.START)
        self.assertGreater(self.store.state_version, version_before_reset)
        self.assertEqual(self.store.players, {})
        self.assertEqual(self.store.messages, [])
        self.assertEqual(self.store.visible_messages_count, 0)
        self.assertEqual(self.store.alive_roles, list(SUSPECT_ROLES))
        self.assertIsNone(self.store.winner)

    def test_singleton_get_store(self) -> None:
        s1 = get_store()
        s2 = get_store()
        self.assertIs(s1, s2)
        self.assertIsInstance(s1, GameStore)


if __name__ == "__main__":
    unittest.main(verbosity=2)
