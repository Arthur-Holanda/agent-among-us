"""Testes offline das Telas 1 e 2 do Host (AppTest) e dos helpers de `ui/host.py`.

Nenhum teste chama API de LLM: a geração da Rodada 1 usa o Modo Replay.
"""

from pathlib import Path

import pytest

from core.models import GamePhase
from core.store import get_store
from ui import host

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent
PIN_TESTE = "pin-de-teste-123"


@pytest.fixture(autouse=True)
def sala_limpa(monkeypatch):
    monkeypatch.setenv("HOST_PIN", PIN_TESTE)
    get_store().reset_game()
    yield
    get_store().reset_game()


def _app() -> "testing.AppTest":
    return testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)


def _titulos(at) -> list[str]:
    return [t.value for t in at.title]


def _abrir_tela_2(autenticado: bool):
    """Roda a página padrão e troca para o Lobby (o AppTest exige uma 1ª execução antes do switch_page)."""
    at = _app()
    if autenticado:
        at.session_state["is_host_authenticated"] = True
    at.run()
    return at.switch_page("views/tela_2_lobby.py").run()


# ---------- helpers puros ----------

def test_pin_correto_e_incorreto():
    assert host.check_host_pin(PIN_TESTE)
    assert not host.check_host_pin("errado")
    assert not host.check_host_pin("")
    assert not host.check_host_pin(None)


def test_url_de_cadastro_local_e_publica():
    assert host.cadastro_url_padrao({}) == "http://localhost:8501/Cadastro"
    assert host.cadastro_url_padrao({"Host": "localhost:8501"}) == "http://localhost:8501/Cadastro"
    assert host.cadastro_url_padrao({"Host": "192.168.1.20:8501"}) == "http://192.168.1.20:8501/Cadastro"
    assert host.cadastro_url_padrao({"Host": "meu-app.streamlit.app"}) == "https://meu-app.streamlit.app/Cadastro"
    assert (
        host.cadastro_url_padrao({"Host": "meu-tunel.exemplo.dev", "X-Forwarded-Proto": "https"})
        == "https://meu-tunel.exemplo.dev/Cadastro"
    )


def test_tela_do_host_por_fase():
    store = get_store()
    assert host.host_view_for_store(store) == host.VIEW_INICIO
    store.open_lobby()
    assert host.host_view_for_store(store) == host.VIEW_LOBBY
    store.open_scenario_voting()
    assert host.host_view_for_store(store) == host.VIEW_LOBBY
    store.close_scenario_voting(["a"])  # PHASE1_R1 sem falas: Lobby oferece tentar de novo
    assert host.host_view_for_store(store) == host.VIEW_LOBBY
    store.set_phase(GamePhase.PHASE1_R2)
    assert host.host_view_for_store(store) == host.VIEW_JOGO
    store.set_phase(GamePhase.AUDIT)
    assert host.host_view_for_store(store) == host.VIEW_AUDITORIA


# ---------- Tela 1 ----------

def test_tela1_pin_incorreto_nao_abre_a_sala():
    at = _app().run()
    at.text_input[0].set_value("errado")
    at.button[0].click().run()
    assert [e.value for e in at.error] == ["PIN incorreto."]
    assert get_store().phase == GamePhase.START
    assert "is_host_authenticated" not in at.session_state or at.session_state["is_host_authenticated"] is False


def test_tela1_pin_correto_abre_lobby_e_vai_para_a_tela_2():
    at = _app().run()
    at.text_input[0].set_value(PIN_TESTE)
    at.button[0].click().run()
    assert get_store().phase == GamePhase.LOBBY
    assert at.session_state["is_host_authenticated"] is True
    assert "Lobby" in _titulos(at)


# ---------- Tela 2 ----------

def test_tela2_sem_pin_volta_para_a_tela_1():
    at = _abrir_tela_2(autenticado=False)
    assert not at.exception
    assert "Lobby" not in _titulos(at)
    assert not any(s.value == "Entre pelo celular" for s in at.subheader)
    assert at.text_input, "deveria mostrar o campo de PIN da Tela 1"


def test_tela2_fluxo_completo_com_replay():
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)  # evita qualquer chamada de API
    store.register_player("Ana")
    p2 = store.register_player("<b>Beto</b>")

    at = _abrir_tela_2(autenticado=True)
    assert not at.exception
    assert "Lobby" in _titulos(at)
    assert any(m.label == "Alunos Conectados" and m.value == "2" for m in at.metric)

    # abre a votação de cenário
    at.button[0].click().run()
    assert store.phase == GamePhase.VOTING_SCENARIO
    corpo = " ".join(m.value for m in at.markdown)
    for titulo in ("Fechamento do Trimestre", "Nova Filial", "Plano de Corte"):
        assert titulo in corpo
    assert "0 / 2 votos recebidos" in corpo

    # voto de um aluno: contador sobe, sem expor parciais por cenário
    assert store.cast_vote("scenario", p2.player_id, "nova_filial")
    at.run()
    assert "1 / 2 votos recebidos" in " ".join(m.value for m in at.markdown)

    # encerra a votação: gera a Rodada 1 (replay) e segue para o Telão
    at.button[0].click().run()
    assert not at.exception
    assert store.phase == GamePhase.PHASE1_R1
    assert len(store.messages) >= 5  # abertura do Chefe + 4 falas
    assert store.visible_messages_count == 0
    assert store.impostor_role is not None
    assert any("Quadro de Decisões" in sub.value for sub in at.subheader)  # chegou ao Telão


def test_tela2_recupera_quando_a_rodada_1_nao_foi_gerada():
    store = get_store()
    store.open_lobby()
    store.open_scenario_voting()
    store.close_scenario_voting(["fechamento_trimestre"])  # sem gerar a rodada
    assert store.phase == GamePhase.PHASE1_R1 and not store.messages

    at = _abrir_tela_2(autenticado=True)
    assert not at.exception
    rotulos = [b.label for b in at.button]
    assert "🔁 Tentar de novo (ao vivo)" in rotulos
    assert "📼 Usar Modo Replay Offline" in rotulos

    botao = next(b for b in at.button if b.label == "📼 Usar Modo Replay Offline")
    botao.click().run()
    assert store.replay_mode is True
    assert store.messages, "o replay deveria ter gerado a Rodada 1"
    assert any("Quadro de Decisões" in sub.value for sub in at.subheader)  # chegou ao Telão


# ---------- aviso de PIN fraco ----------

@pytest.mark.parametrize("pin, fraco", [("2026", True), ("abc12", True), ("troque-este-pin-9", False), ("abcdef", False)])
def test_pin_fraco_e_detectado(monkeypatch, pin, fraco):
    monkeypatch.setenv("HOST_PIN", pin)
    assert host.host_pin_is_weak() is fraco


def test_lobby_avisa_do_pin_fraco_so_quando_for_o_caso(monkeypatch):
    get_store().open_lobby()
    monkeypatch.setenv("HOST_PIN", "2026")
    at = _abrir_tela_2(autenticado=True)
    assert not at.exception
    assert any("PIN do Host" in w.value for w in at.warning)

    monkeypatch.setenv("HOST_PIN", "um-pin-bem-longo-77")
    at = _abrir_tela_2(autenticado=True)
    assert not any("PIN do Host" in w.value for w in at.warning)
