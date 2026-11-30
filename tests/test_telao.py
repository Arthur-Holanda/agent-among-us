"""Testes offline do Telão (Tela 4) com AppTest. A geração das rodadas usa o Modo Replay."""

from pathlib import Path

import pytest

from core.models import GamePhase
from core.orchestrator import generate_round
from core.prompts import get_scenario_by_id, load_scenarios
from core.store import get_store

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent
PROXIMA = "➡️ Próxima Fala"


@pytest.fixture(autouse=True)
def sala_limpa(monkeypatch):
    monkeypatch.setenv("HOST_PIN", "pin-de-teste-123")
    get_store().reset_game()
    yield
    get_store().reset_game()


def _preparar_partida():
    """Lobby -> votação de cenário -> Rodada 1 pronta (replay), como a Tela 2 deixa."""
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    p2 = store.register_player("Beto")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)  # replay: o cliente de LLM não é usado
    return store, p1, p2


def _abrir_telao(autenticado: bool = True):
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    if autenticado:
        at.session_state["is_host_authenticated"] = True
    at.run()
    return at.switch_page("views/tela_4_jogo.py").run()


def _botao(at, rotulo: str):
    for b in list(at.button) + list(at.sidebar.button):
        if b.label == rotulo:
            return b
    raise AssertionError(f"botão não encontrado: {rotulo!r}; há {[b.label for b in at.button]}")


def _clicar(at, rotulo: str):
    return _botao(at, rotulo).click().run()


def _revelar_tudo(at, store):
    for _ in range(30):
        if store.visible_messages_count >= len(store.messages):
            return at
        at = _clicar(at, PROXIMA)
        assert not at.exception
    raise AssertionError("não conseguiu revelar todas as falas")


def _texto(at) -> str:
    return " ".join(m.value for m in at.markdown)


def _nao_impostor(store):
    return next(r for r in store.alive_roles if r != store.impostor_role)


# ---------------------------------------------------------------------------

def test_telao_exige_pin():
    _preparar_partida()
    at = _abrir_telao(autenticado=False)
    assert not at.exception
    assert not any("Quadro de Decisões" in s.value for s in at.subheader)
    assert at.text_input, "deveria cair na Tela 1 (PIN)"


def test_telao_fora_do_jogo_volta_para_o_lobby():
    get_store().open_lobby()
    at = _abrir_telao()
    assert not at.exception
    assert "Lobby" in [t.value for t in at.title]


def test_rodada_1_revela_uma_fala_por_clique():
    store, _, _ = _preparar_partida()
    total = len(store.messages)
    assert total >= 5 and store.visible_messages_count == 0

    at = _abrir_telao()
    assert not at.exception
    assert "Rodada 1: Propostas" in _texto(at)
    assert any("Quadro de Decisões" in s.value for s in at.subheader)
    assert "DIRETORIA / CONTROLADOR DETERMINÍSTICO" not in _texto(at)  # nada revelado ainda

    at = _clicar(at, PROXIMA)
    assert store.visible_messages_count == 1
    assert "DIRETORIA / CONTROLADOR DETERMINÍSTICO" in _texto(at)  # 1ª fala é a abertura do Chefe
    at = _clicar(at, PROXIMA)
    assert store.visible_messages_count == 2

    at = _revelar_tudo(at, store)
    assert store.visible_messages_count == total
    assert "▶️ Gerar Rodada 2 (Debate Cruzado)" in [b.label for b in at.button]


def test_auto_avanco_nao_dispara_cascata():
    store, _, _ = _preparar_partida()
    at = _abrir_telao()
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert store.visible_messages_count == 0  # a guarda de tempo evita revelar tudo de uma vez


def test_partida_completa_ate_a_auditoria():
    store, p1, p2 = _preparar_partida()
    at = _abrir_telao()

    # Rodada 1 -> Rodada 2
    at = _revelar_tudo(at, store)
    at = _clicar(at, "▶️ Gerar Rodada 2 (Debate Cruzado)")
    assert store.phase == GamePhase.PHASE1_R2
    at = _revelar_tudo(at, store)

    # Interrogatório: votação da plateia
    at = _clicar(at, "🎤 Abrir Votação de Interrogatório")
    assert store.phase == GamePhase.INTERROGATION_VOTE
    perguntas = get_scenario_by_id(store.scenario_id)["perguntas_interrogatorio"]
    corpo = _texto(at)
    assert all(f"Pergunta {n}" in corpo for n in range(1, 5))
    assert "0 / 2 votos recebidos" in corpo
    assert store.cast_vote("interrogation", p1.player_id, perguntas[1])
    assert store.cast_vote("interrogation", p2.player_id, perguntas[1])
    at.run()
    assert "2 / 2 votos recebidos" in _texto(at)

    at = _clicar(at, "✅ Encerrar e Perguntar aos Agentes")
    assert store.phase == GamePhase.INTERROGATION_ANSWERS
    assert store.selected_question == perguntas[1]
    assert "Pergunta da turma" in _texto(at)
    at = _revelar_tudo(at, store)

    # 1ª votação: a turma erra (demite um inocente)
    at = _clicar(at, "🗳️ Abrir 1ª Votação de Demissão")
    assert store.phase == GamePhase.VOTE_1
    assert "Empate na 1ª = ninguém sai | Empate na final = sabotador vence" in " ".join(w.value for w in at.warning)
    inocente = _nao_impostor(store)
    assert store.cast_vote("vote_1", p1.player_id, inocente.value)
    assert store.cast_vote("vote_1", p2.player_id, inocente.value)
    at = _clicar(at, "🔨 Encerrar Votação e Revelar Resultado")
    assert store.phase == GamePhase.VOTE_1_RESULT
    corpo = _texto(at)
    assert "DEMITIDO" in corpo and "era INOCENTE!" in corpo

    # Crise: sobreviventes e cobertura
    at = _clicar(at, "🚨 Iniciar Rodada de Crise (Fase 2)")
    assert store.phase == GamePhase.PHASE2_CRISIS
    at = _revelar_tudo(at, store)

    # Votação final: acerta o sabotador
    at = _clicar(at, "🗳️ Abrir Votação Final")
    assert store.phase == GamePhase.VOTE_2
    assert store.cast_vote("vote_2", p1.player_id, store.impostor_role.value)
    assert store.cast_vote("vote_2", p2.player_id, store.impostor_role.value)
    at = _clicar(at, "🔨 Encerrar Votação e Revelar Resultado")
    assert store.phase == GamePhase.AUDIT
    assert store.winner == "TURMA"
    assert not at.exception
    assert any("VITÓRIA DA TURMA" in x.value for x in at.success)  # redireciona sozinho para a Tela 6


def test_empate_no_voto_1_mostra_empate():
    store, p1, p2 = _preparar_partida()
    store.set_phase(GamePhase.VOTE_1)
    a, b = store.alive_roles[0], store.alive_roles[1]
    store.cast_vote("vote_1", p1.player_id, a.value)
    store.cast_vote("vote_1", p2.player_id, b.value)
    at = _abrir_telao()
    at = _clicar(at, "🔨 Encerrar Votação e Revelar Resultado")
    assert store.vote_1_outcome == "TIE"
    assert "EMPATE" in _texto(at) and "Ninguém foi demitido" in _texto(at)
    assert not store.fired_roles


def test_barra_lateral_replay_e_reset():
    store, _, _ = _preparar_partida()
    at = _abrir_telao()
    assert any("Modo Replay Offline ativo" in s.value for s in at.sidebar.success)

    # reset só funciona depois de confirmar
    assert _botao(at, "🔄 Resetar Sala / Nova Partida").disabled
    at.sidebar.checkbox[0].check().run()
    at = _clicar(at, "🔄 Resetar Sala / Nova Partida")
    assert store.phase == GamePhase.START
    assert not store.messages and not store.players
    assert "Among Us dos Agentes" in _texto(at)  # voltou para a Tela 1


def test_sem_falas_na_fase_oferece_gerar_de_novo():
    store, _, _ = _preparar_partida()
    # simula falha de geração: fase de respostas sem nenhuma fala gravada
    store.set_phase(GamePhase.INTERROGATION_ANSWERS)
    store.selected_question = get_scenario_by_id(store.scenario_id)["perguntas_interrogatorio"][0]
    at = _abrir_telao()
    assert not at.exception
    assert "🔁 Gerar agora" in [b.label for b in at.button]
    at = _clicar(at, "🔁 Gerar agora")
    assert any(m.phase == GamePhase.INTERROGATION_ANSWERS for m in store.messages)
