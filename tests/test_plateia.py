"""Testes offline das Telas 3 (/Cadastro) e 5 (/Plateia) com AppTest. Nenhuma chamada de API."""

from pathlib import Path

import pytest

from core.models import GamePhase
from core.orchestrator import generate_round
from core.prompts import get_scenario_by_id, load_scenarios
from core.store import get_store

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def sala_limpa():
    get_store().reset_game()
    yield
    get_store().reset_game()


def _abrir(pagina: str, pid_na_url: str | None = None, pid_na_sessao: str | None = None):
    """Abre uma página. A 1ª execução passa pela raiz (que redireciona e limpa a URL), então o
    `?pid=` é definido depois dela, como no uso real em que o aluno entra direto em /Cadastro?pid=."""
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    if pid_na_sessao:
        at.session_state["player_id"] = pid_na_sessao
    at.run()
    if pid_na_url:
        at.query_params["pid"] = pid_na_url
    return at.switch_page(f"views/{pagina}.py").run()


def _texto(at) -> str:
    return " ".join(m.value for m in at.markdown)


def _rotulos(at) -> list[str]:
    return [b.label for b in at.button]


def _partida_em_andamento():
    """Sala com 2 jogadores e Rodada 1 pronta (replay), como o Host deixa depois do Lobby."""
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    p2 = store.register_player("Beto")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)
    return store, p1, p2


# ----------------------------- Tela 3: cadastro -----------------------------

def test_cadastro_com_sala_fechada_so_avisa():
    at = _abrir("tela_3_cadastro")
    assert not at.exception
    assert any("ainda está sendo preparada" in i.value for i in at.info)
    assert not at.text_input  # sem formulário


def test_cadastro_registra_e_vai_para_a_plateia():
    store = get_store()
    store.open_lobby()
    at = _abrir("tela_3_cadastro")
    assert at.text_input[0].label == "Seu Nome / Apelido:"
    at.text_input[0].set_value("Carla")
    at.button[0].click().run()
    assert not at.exception
    assert len(store.players) == 1
    pid = next(iter(store.players))
    assert at.session_state["player_id"] == pid
    assert at.query_params["pid"] == [pid] or at.query_params["pid"] == pid
    assert any("Olá, Carla" in m.value for m in at.markdown)  # já está na Plateia (fase LOBBY)


def test_apelido_malicioso_nao_vira_html_na_tela():
    store = get_store()
    store.open_lobby()
    jogador = store.register_player("<script>alert(1)</script>")
    at = _abrir("tela_5_plateia", pid_na_sessao=jogador.player_id)
    assert not at.exception
    assert "<script>" not in _texto(at)


def test_cadastro_com_pid_valido_redireciona_para_a_plateia():
    store = get_store()
    store.open_lobby()
    jogador = store.register_player("Duda")
    at = _abrir("tela_3_cadastro", pid_na_url=jogador.player_id)
    assert not at.exception
    assert not at.text_input
    assert any("Olá, Duda" in m.value for m in at.markdown)
    assert len(store.players) == 1  # não cadastrou de novo


# ----------------------------- Tela 5: identificação -----------------------------

def test_plateia_sem_cadastro_volta_para_o_cadastro():
    get_store().open_lobby()
    at = _abrir("tela_5_plateia")
    assert not at.exception
    assert at.text_input and at.text_input[0].label == "Seu Nome / Apelido:"


def test_plateia_com_pid_de_sala_resetada_volta_para_o_cadastro():
    store = get_store()
    store.open_lobby()
    jogador = store.register_player("Eva")
    store.reset_game()
    store.open_lobby()
    at = _abrir("tela_5_plateia", pid_na_url=jogador.player_id)
    assert not at.exception
    assert at.text_input and at.text_input[0].label == "Seu Nome / Apelido:"


def test_plateia_guarda_versao_para_o_fragmento_de_sincronizacao():
    store = get_store()
    store.open_lobby()
    jogador = store.register_player("Fabi")
    at = _abrir("tela_5_plateia", pid_na_sessao=jogador.player_id)
    assert at.session_state["last_seen_version"] == (store.phase, store.state_version)


# ----------------------------- Tela 5: votações -----------------------------

def test_votacao_de_cenario_um_voto_por_aluno():
    store = get_store()
    store.open_lobby()
    jogador = store.register_player("Gil")
    store.open_scenario_voting()

    at = _abrir("tela_5_plateia", pid_na_sessao=jogador.player_id)
    assert len([r for r in _rotulos(at) if r in {c["titulo"] for c in load_scenarios()}]) == 3

    botao = next(b for b in at.button if "Nova Filial" in b.label)
    botao.click().run()
    assert store.votes["scenario"] == {jogador.player_id: "nova_filial"}
    assert any("Voto registrado" in s.value for s in at.success)
    assert not [r for r in _rotulos(at) if "Nova Filial" in r], "os botões somem depois do voto"

    # um 2º voto direto no store também é recusado
    assert store.cast_vote("scenario", jogador.player_id, "corte_custos") is False


def test_votacao_de_interrogatorio_usa_as_perguntas_do_cenario():
    store, p1, _ = _partida_em_andamento()
    store.set_phase(GamePhase.INTERROGATION_VOTE)
    perguntas = get_scenario_by_id(store.scenario_id)["perguntas_interrogatorio"]
    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    botoes = [b for b in at.button if b.label[:2] in ("1.", "2.", "3.", "4.")]
    assert len(botoes) == 4
    botoes[2].click().run()
    assert store.votes["interrogation"][p1.player_id] == perguntas[2]


def test_votacao_de_demissao_so_lista_agentes_vivos_e_nunca_a_diretoria():
    store, p1, _ = _partida_em_andamento()
    store.set_phase(GamePhase.VOTE_1)
    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    demitir = [b.label for b in at.button if b.label.startswith("Demitir ")]
    assert len(demitir) == 4
    assert not any("Diretoria" in r for r in demitir)

    alvo = next(b for b in at.button if b.label == "Demitir Gerente de RH")
    alvo.click().run()
    assert store.votes["vote_1"][p1.player_id] == "rh"

    # na votação final, demitido some da lista e aparece o alerta do empate
    store.close_dismissal_vote(1)
    if store.phase == GamePhase.AUDIT:
        pytest.skip("o único voto acertou o sabotador; o cenário da votação final não se aplica")
    store.set_phase(GamePhase.VOTE_2)
    p2 = store.register_player("Hugo")
    at = _abrir("tela_5_plateia", pid_na_sessao=p2.player_id)
    assert any("empate na rodada final = Sabotador escapa" in w.value for w in at.warning)
    demitir = [b.label for b in at.button if b.label.startswith("Demitir ")]
    assert "Demitir Gerente de RH" not in demitir and len(demitir) == 3


# ----------------------------- Tela 5: demais fases -----------------------------

def test_fases_de_falas_mandam_olhar_para_o_telao():
    store, p1, _ = _partida_em_andamento()
    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    assert not at.exception
    assert "Olhe para o telão!" in _texto(at)
    assert not at.button  # nada para clicar


def test_resultado_da_primeira_votacao():
    store, p1, _ = _partida_em_andamento()
    store.set_phase(GamePhase.VOTE_1)  # ninguém vota: empate
    store.close_dismissal_vote(1)
    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    assert "EMPATE" in _texto(at) and "Prepare-se para a crise" in _texto(at)


@pytest.mark.parametrize("vencedor, esperado", [("TURMA", "VITÓRIA DA TURMA"), ("SABOTADOR", "SISTEMA SABOTADO")])
def test_auditoria_mostra_placar_e_controle_violado(vencedor, esperado):
    store, p1, _ = _partida_em_andamento()
    store.winner = vencedor
    store.set_phase(GamePhase.AUDIT)
    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    assert not at.exception
    mensagens = " ".join(x.value for x in list(at.success) + list(at.error))
    assert esperado in mensagens
    sabotagem = get_scenario_by_id(store.scenario_id)["sabotagens"][store.impostor_role.value]
    assert "Controle violado" in _texto(at)
    assert sabotagem["controle_violado"][:40] in _texto(at)


# ----------------------------- segurança -----------------------------

@pytest.mark.parametrize(
    "fase",
    [
        GamePhase.LOBBY,
        GamePhase.PHASE1_R1,
        GamePhase.PHASE1_R2,
        GamePhase.INTERROGATION_VOTE,
        GamePhase.INTERROGATION_ANSWERS,
        GamePhase.VOTE_1,
        GamePhase.VOTE_1_RESULT,
        GamePhase.PHASE2_CRISIS,
        GamePhase.VOTE_2,
    ],
)
def test_celular_nao_vaza_sabotador_nem_sabotagens_antes_da_auditoria(fase):
    store, p1, _ = _partida_em_andamento()
    store.set_phase(fase)
    cenario = get_scenario_by_id(store.scenario_id)
    segredos = []
    for sab in cenario["sabotagens"].values():
        segredos += [sab["sabotagem_oculta"][:30], sab["desculpa_plausivel"][:30], sab["consequencia_post_mortem"][:30]]
    segredos.append(cenario["briefing_completo"][:40])

    at = _abrir("tela_5_plateia", pid_na_sessao=p1.player_id)
    assert not at.exception
    tela = _texto(at) + " " + " ".join(_rotulos(at)) + " " + " ".join(c.value for c in at.caption)
    for segredo in segredos:
        assert segredo not in tela
    assert "Era o sabotador" not in tela


def test_plateia_nao_importa_orquestrador_nem_cliente_de_llm():
    for arquivo in ("views/tela_3_cadastro.py", "views/tela_5_plateia.py", "ui/audience.py"):
        codigo = (RAIZ / arquivo).read_text(encoding="utf-8")
        assert "orchestrator" not in codigo and "llm_client" not in codigo and "LLMClient" not in codigo
