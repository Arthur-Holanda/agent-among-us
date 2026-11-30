"""Testes offline do som do Telão (ui/audio.py): lógica pura, integração com as telas do Host e silêncio no celular."""

import json
import re
from pathlib import Path

import pytest

from core.models import GamePhase
from core.orchestrator import generate_round
from core.prompts import load_scenarios
from core.store import get_store
from ui import audio

testing = pytest.importorskip("streamlit.testing.v1")

RAIZ = Path(__file__).resolve().parent.parent
LIGAR = "🔊 Som (efeitos e música)"
MUSICA = "🎵 Música de fundo"


@pytest.fixture(autouse=True)
def sala_limpa(monkeypatch):
    monkeypatch.setenv("HOST_PIN", "pin-de-teste-123")
    get_store().reset_game()
    yield
    get_store().reset_game()


# ----------------------------- lógica pura -----------------------------

def test_faixas_disponiveis(tmp_path):
    assert audio.faixas_disponiveis(tmp_path / "nao_existe") == {}
    (tmp_path / "lobby.mp3").write_bytes(b"x")
    (tmp_path / "jogo.wav").write_bytes(b"x")
    (tmp_path / "outra_coisa.mp3").write_bytes(b"x")  # nome fora da lista: ignorado
    assert audio.faixas_disponiveis(tmp_path) == {"lobby": "lobby.mp3", "jogo": "jogo.wav"}


def test_musica_da_fase_com_alternativas():
    todas = {f: f"{f}.mp3" for f in audio.FAIXAS}
    assert audio.musica_da_fase(GamePhase.LOBBY, disponiveis=todas) == "lobby.mp3"
    assert audio.musica_da_fase(GamePhase.VOTE_1, disponiveis=todas) == "votacao.mp3"
    assert audio.musica_da_fase(GamePhase.PHASE2_CRISIS, disponiveis=todas) == "crise.mp3"
    assert audio.musica_da_fase(GamePhase.AUDIT, "TURMA", todas) == "vitoria.mp3"
    assert audio.musica_da_fase(GamePhase.AUDIT, "SABOTADOR", todas) == "derrota.mp3"

    so_jogo = {"jogo": "jogo.wav"}
    assert audio.musica_da_fase(GamePhase.LOBBY, disponiveis=so_jogo) == "jogo.wav"
    assert audio.musica_da_fase(GamePhase.PHASE2_CRISIS, disponiveis=so_jogo) == "jogo.wav"
    assert audio.musica_da_fase(GamePhase.AUDIT, "TURMA", so_jogo) is None  # sem faixa de fim: silêncio

    assert audio.musica_da_fase(GamePhase.START, disponiveis=todas) is None
    assert audio.musica_da_fase(GamePhase.PHASE1_R1, disponiveis={}) is None


@pytest.mark.parametrize(
    "anterior, atual, extra, esperado",
    [
        (None, (GamePhase.PHASE1_R1, 0), {}, None),  # F5 / primeira vez: nunca toca ao abrir a página
        ((GamePhase.PHASE1_R1, 0), (GamePhase.PHASE1_R1, 0), {}, None),
        ((GamePhase.PHASE1_R1, 0), (GamePhase.PHASE1_R1, 1), {}, "fala"),
        ((GamePhase.LOBBY, 0), (GamePhase.VOTING_SCENARIO, 0), {}, "abrir_votacao"),
        ((GamePhase.VOTING_SCENARIO, 0), (GamePhase.PHASE1_R1, 0), {}, "inicio_rodada"),
        ((GamePhase.PHASE1_R1, 5), (GamePhase.PHASE1_R2, 5), {}, "inicio_rodada"),
        ((GamePhase.PHASE1_R2, 9), (GamePhase.INTERROGATION_VOTE, 9), {}, "abrir_votacao"),
        ((GamePhase.INTERROGATION_VOTE, 9), (GamePhase.INTERROGATION_ANSWERS, 9), {}, "inicio_rodada"),
        ((GamePhase.INTERROGATION_ANSWERS, 13), (GamePhase.VOTE_1, 13), {}, "abrir_votacao"),
        ((GamePhase.VOTE_1, 13), (GamePhase.VOTE_1_RESULT, 13), {"resultado_1": "FIRED_INNOCENT"}, "demitido"),
        ((GamePhase.VOTE_1, 13), (GamePhase.VOTE_1_RESULT, 13), {"resultado_1": "TIE"}, "empate"),
        ((GamePhase.VOTE_1_RESULT, 13), (GamePhase.PHASE2_CRISIS, 13), {}, "crise"),
        ((GamePhase.PHASE2_CRISIS, 17), (GamePhase.VOTE_2, 17), {}, "abrir_votacao"),
        ((GamePhase.VOTE_2, 17), (GamePhase.AUDIT, 17), {"vencedor": "TURMA"}, "vitoria"),
        ((GamePhase.VOTE_2, 17), (GamePhase.AUDIT, 17), {"vencedor": "SABOTADOR"}, "derrota"),
        ((GamePhase.VOTE_1, 13), (GamePhase.AUDIT, 13), {"vencedor": "TURMA"}, "vitoria"),
        ((GamePhase.START, 0), (GamePhase.LOBBY, 0), {}, None),
    ],
)
def test_decidir_evento(anterior, atual, extra, esperado):
    assert audio.decidir_evento(anterior, atual, **extra) == esperado


def test_config_so_tem_constantes_e_limita_o_volume():
    cfg = audio.montar_config(ligado=True, volume_pct=250, musica="jogo.mp3", evento="fala", token=3)
    assert cfg == {
        "ligado": True,
        "volume": 1.0,
        "musica": "/app/static/audio/jogo.mp3",
        "tema": None,
        "evento": "fala",
        "token": 3,
    }
    assert audio.montar_config(ligado=False, volume_pct=-5, musica=None, evento=None, token=0)["volume"] == 0.0
    json.dumps(cfg)


def test_html_do_player_tem_um_unico_script_e_a_config():
    cfg = audio.montar_config(ligado=True, volume_pct=60, musica=None, evento="crise", token=1)
    html = audio._html_do_player(cfg)
    assert html.startswith("<script>") and html.endswith("</script>")
    assert html.count("<script") == 1 and html.count("</script>") == 1
    assert "window.__aus" in html and '"evento": "crise"' in html
    assert "__CONFIG__" not in html
    for efeito in audio._EVENTO_DE_ENTRADA.values():
        assert f'case "{efeito}"' in html, f"o JavaScript não implementa o efeito {efeito}"
    for efeito in ("fala", "demitido", "empate", "vitoria", "derrota"):
        assert f'case "{efeito}"' in html


def test_tema_sintetico_da_fase():
    assert audio.tema_da_fase(GamePhase.LOBBY) == "lobby"
    assert audio.tema_da_fase(GamePhase.VOTING_SCENARIO) == "lobby"
    assert audio.tema_da_fase(GamePhase.PHASE1_R1) == "jogo"
    assert audio.tema_da_fase(GamePhase.VOTE_1_RESULT) == "jogo"
    assert audio.tema_da_fase(GamePhase.VOTE_1) == "votacao"
    assert audio.tema_da_fase(GamePhase.PHASE2_CRISIS) == "crise"
    assert audio.tema_da_fase(GamePhase.AUDIT) is None  # a Auditoria só tem o efeito de vitória/derrota
    assert audio.tema_da_fase(GamePhase.START) is None
    for fase in GamePhase:
        assert audio.tema_da_fase(fase) in (None, *audio.TEMAS)


def test_config_aceita_so_temas_conhecidos():
    assert audio.montar_config(ligado=True, volume_pct=60, musica=None, evento=None, token=0, tema="crise")["tema"] == "crise"
    assert audio.montar_config(ligado=True, volume_pct=60, musica=None, evento=None, token=0, tema="x'); alert(1)//")["tema"] is None


def test_javascript_implementa_todos_os_temas_de_fundo():
    html = audio._html_do_player(audio.montar_config(ligado=False, volume_pct=60, musica=None, evento=None, token=0))
    for tema in audio.TEMAS:
        assert re.search(rf"[ ]{tema}: \{{\s*bpm:", html), f"o JavaScript não define o tema de fundo {tema}"
    assert "versao: 2" in html and "agendar: function" in html


def test_player_destrava_o_audio_no_primeiro_clique_e_nao_acumula_efeitos():
    html = audio._html_do_player(audio.montar_config(ligado=True, volume_pct=60, musica=None, evento=None, token=0))
    assert "__ausDestravar" in html and '"pointerdown"' in html and '"keydown"' in html
    assert 'c0.state !== "running"' in html  # efeito antes do clique é descartado em vez de tocar tudo junto depois
    assert "this.bgm.paused" in html  # música de arquivo bloqueada na 1ª vez é tentada de novo


def test_servir_static_e_pasta_das_musicas_existem():
    config = (RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert re.search(r"^enableStaticServing\s*=\s*true", config, re.MULTILINE)
    assert (RAIZ / "static" / "audio" / "LEIAME.md").is_file()


# ----------------------------- telas do Host -----------------------------

def _config_do_html(at) -> dict:
    corpos = [e.proto.body for e in at.get("html") if "window.__aus" in e.proto.body]
    assert len(corpos) == 1, f"deveria haver um único player, havia {len(corpos)}"
    achou = re.search(r"A\.sync\((\{.*?\})\);\n?\}\)\(\);", corpos[0], re.DOTALL)
    assert achou, "configuração do player não encontrada"
    return json.loads(achou.group(1))


def _app(autenticado=True):
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    if autenticado:
        at.session_state["is_host_authenticated"] = True
    return at.run()


def _partida_em_replay():
    store = get_store()
    store.open_lobby()
    store.set_replay_mode(True)
    p1 = store.register_player("Ana")
    store.open_scenario_voting()
    store.cast_vote("scenario", p1.player_id, "fechamento_trimestre")
    store.close_scenario_voting([c["id"] for c in load_scenarios()])
    generate_round(store, None, GamePhase.PHASE1_R1)
    return store


def test_telao_tem_controles_de_som_ligado_por_padrao():
    _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    assert not at.exception
    assert [t.label for t in at.sidebar.toggle] == [LIGAR, MUSICA]
    assert [s.label for s in at.sidebar.slider] == ["Volume"]
    cfg = _config_do_html(at)
    assert cfg["ligado"] is True and cfg["volume"] == 0.6 and cfg["evento"] is None
    assert [t.value for t in at.sidebar.toggle] == [True, True]  # som e música começam ligados


def test_desligar_o_som_e_ajustar_o_volume_chega_ao_player():
    _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    at.sidebar.toggle[0].set_value(False).run()
    assert _config_do_html(at)["ligado"] is False
    at.sidebar.toggle[0].set_value(True).run()
    at.sidebar.slider[0].set_value(30).run()
    cfg = _config_do_html(at)
    assert cfg["ligado"] is True and cfg["volume"] == 0.3


def test_proxima_fala_dispara_o_efeito_de_fala_uma_vez():
    store = _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    assert _config_do_html(at)["evento"] is None  # abrir a tela não toca nada
    proxima = next(b for b in at.button if b.label == "➡️ Próxima Fala")
    proxima.click().run()
    cfg = _config_do_html(at)
    assert store.visible_messages_count == 1
    assert cfg["evento"] == "fala" and cfg["token"] == 1
    at.sidebar.slider[0].set_value(40).run()  # mexer em outro controle não repete o efeito
    cfg = _config_do_html(at)
    assert cfg["evento"] is None and cfg["token"] == 1


def test_troca_de_fase_dispara_o_efeito_da_fase():
    store = _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    store.visible_messages_count = len(store.messages)  # tudo revelado
    at.run()
    botao = next(b for b in at.button if b.label == "▶️ Gerar Rodada 2 (Debate Cruzado)")
    botao.click().run()
    cfg = _config_do_html(at)
    assert store.phase == GamePhase.PHASE1_R2
    assert cfg["evento"] == "inicio_rodada"


def test_auditoria_toca_vitoria_ou_derrota_e_a_musica_de_fim(monkeypatch):
    monkeypatch.setattr(audio, "faixas_disponiveis", lambda pasta=None: {"vitoria": "vitoria.mp3"})
    store = _partida_em_replay()
    store.set_phase(GamePhase.VOTE_2)
    at = _app()
    at.session_state["_audio_prev"] = (GamePhase.VOTE_2, store.visible_messages_count)
    store.winner = "TURMA"
    store.set_phase(GamePhase.AUDIT)
    at = at.switch_page("views/tela_6_auditoria.py").run()
    assert not at.exception
    cfg = _config_do_html(at)
    assert cfg["evento"] == "vitoria"
    assert cfg["musica"] == "/app/static/audio/vitoria.mp3"
    assert [t.label for t in at.sidebar.toggle] == [LIGAR, MUSICA]


def test_telao_toca_a_musica_sintetica_quando_nao_ha_arquivo(monkeypatch):
    monkeypatch.setattr(audio, "faixas_disponiveis", lambda pasta=None: {})
    _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    cfg = _config_do_html(at)
    assert cfg["musica"] is None and cfg["tema"] == "jogo"


def test_arquivo_de_musica_tem_prioridade_e_o_botao_desliga_o_fundo(monkeypatch):
    monkeypatch.setattr(audio, "faixas_disponiveis", lambda pasta=None: {"jogo": "jogo.mp3"})
    _partida_em_replay()
    at = _app().switch_page("views/tela_4_jogo.py").run()
    cfg = _config_do_html(at)
    assert cfg["musica"] == "/app/static/audio/jogo.mp3"  # o arquivo existe: toca o arquivo (o JS ignora o tema)
    at.sidebar.toggle[1].set_value(False).run()  # 🎵 Música de fundo desligada: sem arquivo e sem tema
    cfg = _config_do_html(at)
    assert cfg["musica"] is None and cfg["tema"] is None
    assert at.sidebar.toggle[0].value is True and _config_do_html(at)["ligado"] is True  # os efeitos continuam ligados
    at.sidebar.toggle[1].set_value(True).run()
    assert _config_do_html(at)["musica"] == "/app/static/audio/jogo.mp3"


def test_lobby_tem_controles_de_som():
    get_store().open_lobby()
    at = _app().switch_page("views/tela_2_lobby.py").run()
    assert not at.exception
    assert [t.label for t in at.sidebar.toggle] == [LIGAR, MUSICA]
    assert _config_do_html(at)["evento"] is None


# ----------------------------- o celular fica mudo -----------------------------

@pytest.mark.parametrize("pagina", ["tela_3_cadastro", "tela_5_plateia"])
def test_telas_do_celular_nao_tem_player_nem_controles(pagina):
    store = _partida_em_replay()
    jogador = next(iter(store.players))
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    at.session_state["player_id"] = jogador
    at.run()
    at = at.switch_page(f"views/{pagina}.py").run()
    assert not at.exception
    assert not at.get("html"), "nenhum st.html (nem player de som) pode existir no celular"
    assert not at.sidebar.toggle
    for arquivo in ("views/tela_3_cadastro.py", "views/tela_5_plateia.py", "ui/audience.py"):
        assert "audio" not in (RAIZ / arquivo).read_text(encoding="utf-8").lower()
