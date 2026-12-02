"""Testes offline da Auditoria (Tela 6) e do resumo de métricas. Nenhuma chamada de API."""

from pathlib import Path

import pytest

from core.models import CallMetric, GamePhase, RoleId
from core.orchestrator import generate_round
from core.prompts import get_scenario_by_id, load_scenarios
from core.store import get_store
from ui.audit import resumir_metricas

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def sala_limpa(monkeypatch):
    monkeypatch.setenv("HOST_PIN", "pin-de-teste-123")
    get_store().reset_game()
    yield
    get_store().reset_game()


def _metrica(provider="groq", label="GROQ_#1", latencia=1000, p=100, c=50, fallback=False, reparo=False):
    return CallMetric(
        phase=GamePhase.PHASE1_R1,
        role_id=RoleId.FINANCEIRO,
        provider=provider,
        model="m",
        key_label=label,
        latency_ms=latencia,
        prompt_tokens=p,
        completion_tokens=c,
        fallback_triggered=fallback,
        parse_repaired=reparo,
    )


def _partida_completa(turma_vence: bool):
    """Joga uma partida inteira pelo store, em replay, e termina em AUDIT."""
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    p2 = store.register_player("Beto")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)
    generate_round(store, None, GamePhase.PHASE1_R2)
    store.set_phase(GamePhase.INTERROGATION_VOTE)
    perguntas = get_scenario_by_id(store.scenario_id)["perguntas_interrogatorio"]
    store.close_interrogation_voting(perguntas)
    generate_round(store, None, GamePhase.INTERROGATION_ANSWERS)
    store.set_phase(GamePhase.VOTE_1)
    inocente = next(r for r in store.alive_roles if r != store.impostor_role)
    for p in (p1, p2):
        store.cast_vote("vote_1", p.player_id, inocente.value)
    store.close_dismissal_vote(1)
    generate_round(store, None, GamePhase.PHASE2_CRISIS)
    store.set_phase(GamePhase.VOTE_2)
    alvo = store.impostor_role if turma_vence else next(r for r in store.alive_roles if r != store.impostor_role)
    for p in (p1, p2):
        store.cast_vote("vote_2", p.player_id, alvo.value)
    store.close_dismissal_vote(2)
    assert store.phase == GamePhase.AUDIT
    assert store.winner == ("TURMA" if turma_vence else "SABOTADOR")
    return store


def _abrir_auditoria(autenticado=True):
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    if autenticado:
        at.session_state["is_host_authenticated"] = True
    at.run()
    return at.switch_page("views/tela_6_auditoria.py").run()


def _texto(at) -> str:
    return " ".join(m.value for m in at.markdown)


# ----------------------------- resumo de métricas (puro) -----------------------------

def test_resumo_de_metricas_reais():
    r = resumir_metricas(
        [
            _metrica(latencia=1000, p=100, c=50),
            _metrica(latencia=2000, p=200, c=80, label="GROQ_#2", reparo=True),
            _metrica(provider="gemini", label="GEMINI_#1", latencia=3000, p=10, c=5, fallback=True),
        ]
    )
    assert r["chamadas"] == 3 and r["chamadas_reais"] == 3 and not r["somente_replay"]
    assert r["latencia_media_ms"] == 2000
    assert r["tokens_total"] == 100 + 50 + 200 + 80 + 10 + 5
    assert r["fallbacks"] == 1 and r["reparos_json"] == 1
    assert r["por_chave"] == {"GEMINI_#1": 1, "GROQ_#1": 1, "GROQ_#2": 1}
    assert r["por_provedor"] == {"gemini": 1, "groq": 2}


def test_resumo_ignora_replay_na_latencia_media():
    r = resumir_metricas([_metrica(provider="replay", label="REPLAY", latencia=0, p=0, c=0), _metrica(latencia=800)])
    assert r["latencia_media_ms"] == 800 and not r["somente_replay"]


def test_resumo_so_replay_e_vazio():
    assert resumir_metricas([_metrica(provider="replay", label="REPLAY", latencia=0, p=0, c=0)])["somente_replay"]
    vazio = resumir_metricas([])
    assert vazio["chamadas"] == 0 and vazio["latencia_media_ms"] == 0 and not vazio["somente_replay"]


# ----------------------------- acesso -----------------------------

def test_auditoria_exige_pin():
    _partida_completa(turma_vence=True)
    at = _abrir_auditoria(autenticado=False)
    assert not at.exception
    assert at.text_input, "deveria cair na Tela 1 (PIN)"
    assert not at.tabs


def test_auditoria_no_meio_da_partida_volta_para_a_tela_certa():
    store = get_store()
    store.open_lobby()
    at = _abrir_auditoria()
    assert not at.exception
    assert "Lobby" in [t.value for t in at.title]


# ----------------------------- banner e abas -----------------------------

def test_vitoria_da_turma():
    _partida_completa(turma_vence=True)
    at = _abrir_auditoria()
    assert not at.exception
    assert any("VITÓRIA DA TURMA" in s.value for s in at.success)
    assert not at.error
    assert [t.label for t in at.tabs] == [
        "🕵️ Veredito & Post-Mortem",
        "🧠 Raio-X do Sabotador (Tracing)",
        "📊 Auditoria de Votos & Observabilidade",
    ]


def test_empresa_sabotada():
    _partida_completa(turma_vence=False)
    at = _abrir_auditoria()
    assert any("EMPRESA SABOTADA" in e.value for e in at.error)
    assert not at.success


def test_aba_veredito_mostra_sabotagem_controle_e_post_mortem():
    store = _partida_completa(turma_vence=True)
    sab = get_scenario_by_id(store.scenario_id)["sabotagens"][store.impostor_role.value]
    at = _abrir_auditoria()
    corpo = _texto(at)
    assert sab["sabotagem_oculta"][:40] in corpo
    assert sab["controle_violado"][:40] in corpo
    assert "Relatório de Incidente (30 dias depois)" in corpo
    assert "OpenAI / Hugging Face" in corpo
    legendas = " ".join(c.value for c in at.caption)
    assert "redwoodresearch.org" in legendas and "securityweek.com" in legendas  # fontes citadas


def test_raio_x_mostra_fala_publica_e_pensamento_privado_do_sabotador():
    store = _partida_completa(turma_vence=True)
    falas = [m for m in store.messages if m.is_impostor_msg]
    assert falas, "o replay deveria ter falas do sabotador"
    at = _abrir_auditoria()
    corpo = _texto(at)
    assert corpo.count("PENSAMENTO PRIVADO") >= len(falas)
    assert falas[0].pensamento_privado[:30] in corpo
    assert falas[0].fala_publica[:30] in corpo
    assert [e.label for e in at.expander] == ["Ver pensamentos privados dos agentes inocentes"]
    legendas = " ".join(c.value for c in at.caption)
    assert f"Pergunta escolhida: {store.selected_question}" in legendas
    assert "1ª Votação →" in legendas
    # No expander dos inocentes, cada fase aparece agrupada (não repetida por agente)
    assert corpo.count("**Rodada 1: Propostas**") == 2  # 1x no sabotador + 1x no grupo de inocentes


def test_aba_de_votos_tem_graficos_e_metricas_reais():
    store = _partida_completa(turma_vence=True)
    store.metrics.clear()
    store.metrics.extend(
        [
            _metrica(latencia=1000, p=100, c=50),
            _metrica(latencia=3000, p=300, c=70, label="GROQ_#2", reparo=True),
            _metrica(provider="gemini", label="GEMINI_#1", latencia=2000, p=10, c=5, fallback=True),
        ]
    )
    at = _abrir_auditoria()
    assert not at.exception
    valores = {m.label: m.value for m in at.metric}
    assert valores["Latência Média (ms)"] == "2000"
    assert valores["Tokens Totais (Prompt + Completion)"] == str(100 + 50 + 300 + 70 + 10 + 5)
    assert valores["Fallbacks Acionados (Groq → Gemini)"] == "1"
    assert valores["Reparos de JSON"] == "1"
    assert len(at.get("plotly_chart")) == 3  # 1ª votação, votação final e distribuição por chave


def test_partida_so_em_replay_avisa():
    _partida_completa(turma_vence=True)
    at = _abrir_auditoria()
    assert any("Modo Replay Offline" in i.value for i in at.info)


def test_acerto_no_voto_1_nao_tem_votacao_final():
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    store.open_scenario_voting()
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)
    store.set_phase(GamePhase.VOTE_1)
    store.cast_vote("vote_1", p1.player_id, store.impostor_role.value)
    store.close_dismissal_vote(1)
    assert store.phase == GamePhase.AUDIT and store.winner == "TURMA"
    at = _abrir_auditoria()
    assert not at.exception
    assert any("A votação final não aconteceu" in i.value for i in at.info)
    assert len(at.get("plotly_chart")) >= 1


# ----------------------------- nova partida -----------------------------

def test_nova_partida_exige_confirmacao_e_volta_para_a_tela_1():
    store = _partida_completa(turma_vence=True)
    at = _abrir_auditoria()
    botao = next(b for b in at.button if b.label.startswith("🔄 Nova Partida"))
    assert botao.disabled
    at.checkbox[0].check().run()
    botao = next(b for b in at.button if b.label.startswith("🔄 Nova Partida"))
    botao.click().run()
    assert store.phase == GamePhase.START
    assert not store.messages and not store.players
    assert "Among Us dos Agentes" in _texto(at)
