"""Testes offline das cartas detalhadas de perfil e dos temporizadores configuráveis."""

from pathlib import Path
import time

import pytest

from core.models import SUSPECT_ROLES, GamePhase, RoleId
from core.orchestrator import generate_round
from core.prompts import load_scenarios
from core.store import get_store
from ui import styles, timers

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    monkeypatch.setenv("HOST_PIN", "pin-de-teste-123")
    monkeypatch.delenv(timers.READING_TIMER_KEY, raising=False)
    monkeypatch.delenv(timers.VOTING_TIMER_KEY, raising=False)
    get_store().reset_game()
    yield
    get_store().reset_game()


def _texto(at) -> str:
    return " ".join(m.value for m in at.markdown)


# ----------------------------- cartas detalhadas de perfil -----------------------------


def test_cartas_de_perfil_mostram_inocente_e_sabotador():
    for role in SUSPECT_ROLES:
        card = styles.role_profile_card_html(role)
        assert "Inocente:" in card
        assert "Se for o sabotador:" in card
        assert styles.ROLE_META[role]["perfil_normal"][:25] in card
        assert styles.ROLE_META[role]["perfil_sabotador"][:25] in card
        assert "agent-fired" not in card

    demitido = styles.role_profile_card_html(RoleId.COMPRAS, fired=True)
    assert "agent-fired" in demitido and "DEMITIDO" in demitido

    chefe = styles.role_profile_card_html(RoleId.CHEFE)
    assert "Inocente:" in chefe
    assert "Se for o sabotador:" not in chefe


# ----------------------------- leitura de secrets/env e cálculo -----------------------------


def test_timers_leem_env_secrets_e_defaults(monkeypatch):
    assert timers.get_reading_timer_seconds() == timers.DEFAULT_READING_TIMER_SECONDS
    assert timers.get_voting_timer_seconds() == timers.DEFAULT_VOTING_TIMER_SECONDS

    monkeypatch.setenv(timers.READING_TIMER_KEY, "15")
    monkeypatch.setenv(timers.VOTING_TIMER_KEY, "45")
    assert timers.get_reading_timer_seconds() == 15
    assert timers.get_voting_timer_seconds() == 45

    monkeypatch.setenv(timers.READING_TIMER_KEY, "0")
    monkeypatch.setenv(timers.VOTING_TIMER_KEY, "-5")
    assert timers.get_reading_timer_seconds() == 0
    assert timers.get_voting_timer_seconds() == 0


def test_remaining_seconds_e_banner():
    assert timers.remaining_seconds(100.0, 30, now=100.0) == 30
    assert timers.remaining_seconds(100.0, 30, now=110.2) == 20
    assert timers.remaining_seconds(100.0, 30, now=135.0) == 0
    assert timers.remaining_seconds(100.0, 0, now=105.0) is None
    assert timers.remaining_seconds(None, 30, now=105.0) is None

    banner = timers.timer_banner_html("Votação encerra em", 4, 30)
    assert "Votação encerra em: 4s" in banner
    assert "#E53935" in banner


# ----------------------------- integração nas telas -----------------------------


def test_lobby_exibe_dossie_e_encerra_votacao_ao_zerar_timer(monkeypatch):
    monkeypatch.setenv(timers.VOTING_TIMER_KEY, "10")
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")

    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    at.session_state["is_host_authenticated"] = True
    at.run()
    at = at.switch_page("views/tela_2_lobby.py").run()
    assert not at.exception
    assert "Se for o sabotador:" in _texto(at)

    # Abre votação e retroage o relógio para simular tempo esgotado
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.phase_started_at = time.time() - 15
    at.run()
    assert not at.exception
    assert store.phase == GamePhase.PHASE1_R1
    assert store.messages, "ao zerar o timer, o Lobby deve encerrar a votação e gerar a Rodada 1"


def test_telao_avanca_apos_timer_de_leitura_e_respeita_pausa(monkeypatch):
    monkeypatch.setenv(timers.READING_TIMER_KEY, "10")
    monkeypatch.setenv(timers.VOTING_TIMER_KEY, "15")

    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)

    # Revela todas as falas da Rodada 1: dispara o relógio de leitura
    while store.reveal_next_message():
        pass
    assert store.reading_started_at is not None

    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    at.session_state["is_host_authenticated"] = True
    at.run()
    at = at.switch_page("views/tela_4_jogo.py").run()
    assert not at.exception
    assert "Tempo de leitura das mensagens" in _texto(at)
    assert "Se for o sabotador:" in _texto(at)

    # Com pausa ligada, não deve avançar mesmo com tempo esgotado
    store.reading_started_at = time.time() - 20
    at.session_state["pausar_timers"] = True
    at.run()
    assert store.phase == GamePhase.PHASE1_R1
    assert "pausado" in _texto(at)

    # Despausando com tempo zerado: gera Rodada 2 automaticamente
    at.session_state["pausar_timers"] = False
    at.run()
    assert not at.exception
    assert store.phase == GamePhase.PHASE1_R2


def test_plateia_exibe_cartas_detalhadas_e_timer_de_votacao(monkeypatch):
    monkeypatch.setenv(timers.VOTING_TIMER_KEY, "25")
    store = get_store()
    store.open_lobby()
    p1 = store.register_player("Lia")

    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    at.session_state["player_id"] = p1.player_id
    at.run()
    at = at.switch_page("views/tela_5_plateia.py").run()
    assert not at.exception
    assert "Conheça os 4 agentes" in _texto(at)
    assert "Se for o sabotador:" in _texto(at)

    store.open_scenario_voting()
    at.run()
    assert not at.exception
    assert "Tempo para votar" in _texto(at)
    assert "limite: 25s" in _texto(at)
