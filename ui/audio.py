"""Som do Telão: efeitos sintéticos (Web Audio API) e músicas opcionais de `static/audio/`.

- Só as telas do Host usam este módulo (Lobby, Telão e Auditoria). Os celulares da plateia ficam mudos.
- Os EFEITOS são gerados pelo próprio navegador (osciladores): não há arquivo nem direito autoral.
- As MÚSICAS são arquivos que você coloca em `static/audio/` (lobby, jogo, votacao, crise, vitoria,
  derrota; mp3, ogg, wav ou m4a). Faixa que não existir é só pulada.
- O player fica fixo na página (`window.__aus`): a música não reinicia quando o Streamlit redesenha a tela.
- O navegador só libera som depois de um clique na página; o botão "Som" do Host já é esse clique.

O JavaScript recebe apenas constantes deste módulo (evento, volume, nome de arquivo), nunca texto
de jogador ou de agente.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping, Optional

import streamlit as st

from core.models import GamePhase

RAIZ = Path(__file__).resolve().parent.parent
PASTA_AUDIO = RAIZ / "static" / "audio"
URL_AUDIO = "/app/static/audio/"  # `enableStaticServing = true` em .streamlit/config.toml
EXTENSOES = (".mp3", ".ogg", ".wav", ".m4a")
FAIXAS = ("lobby", "jogo", "votacao", "crise", "vitoria", "derrota")

# Chaves de session_state (persistem entre as telas do Host)
SOM_LIGADO = "som_ligado"
SOM_VOLUME = "som_volume"
_PREV = "_audio_prev"
_TOKEN = "_audio_token"

# Efeito tocado quando a partida ENTRA numa fase
_EVENTO_DE_ENTRADA: dict[GamePhase, str] = {
    GamePhase.VOTING_SCENARIO: "abrir_votacao",
    GamePhase.PHASE1_R1: "inicio_rodada",
    GamePhase.PHASE1_R2: "inicio_rodada",
    GamePhase.INTERROGATION_VOTE: "abrir_votacao",
    GamePhase.INTERROGATION_ANSWERS: "inicio_rodada",
    GamePhase.VOTE_1: "abrir_votacao",
    GamePhase.PHASE2_CRISIS: "crise",
    GamePhase.VOTE_2: "abrir_votacao",
}

# Música de cada fase e as alternativas (na ordem) caso a faixa principal não exista
_FAIXA_DA_FASE: dict[GamePhase, str] = {
    GamePhase.LOBBY: "lobby",
    GamePhase.VOTING_SCENARIO: "lobby",
    GamePhase.PHASE1_R1: "jogo",
    GamePhase.PHASE1_R2: "jogo",
    GamePhase.INTERROGATION_ANSWERS: "jogo",
    GamePhase.VOTE_1_RESULT: "jogo",
    GamePhase.INTERROGATION_VOTE: "votacao",
    GamePhase.VOTE_1: "votacao",
    GamePhase.VOTE_2: "votacao",
    GamePhase.PHASE2_CRISIS: "crise",
}
_ALTERNATIVAS: dict[str, tuple[str, ...]] = {
    "lobby": ("lobby", "jogo"),
    "jogo": ("jogo",),
    "votacao": ("votacao", "jogo"),
    "crise": ("crise", "votacao", "jogo"),
    "vitoria": ("vitoria",),
    "derrota": ("derrota",),
}


# ----------------------------- lógica pura (testável sem Streamlit) -----------------------------

def faixas_disponiveis(pasta: Path = PASTA_AUDIO) -> dict[str, str]:
    """Mapeia cada faixa que existe na pasta para o nome do arquivo (ex.: {'jogo': 'jogo.mp3'})."""
    achadas: dict[str, str] = {}
    if not pasta.is_dir():
        return achadas
    for faixa in FAIXAS:
        for extensao in EXTENSOES:
            if (pasta / f"{faixa}{extensao}").is_file():
                achadas[faixa] = f"{faixa}{extensao}"
                break
    return achadas


def musica_da_fase(
    fase: GamePhase,
    vencedor: Optional[str] = None,
    disponiveis: Optional[Mapping[str, str]] = None,
) -> Optional[str]:
    """Nome do arquivo de música da fase (ou None se não houver faixa para ela)."""
    disponiveis = faixas_disponiveis() if disponiveis is None else disponiveis
    if fase == GamePhase.AUDIT:
        faixa = "vitoria" if vencedor == "TURMA" else "derrota"
    else:
        faixa = _FAIXA_DA_FASE.get(fase)
    if faixa is None:
        return None
    for candidata in _ALTERNATIVAS[faixa]:
        if candidata in disponiveis:
            return disponiveis[candidata]
    return None


def decidir_evento(
    anterior: Optional[tuple[GamePhase, int]],
    atual: tuple[GamePhase, int],
    *,
    vencedor: Optional[str] = None,
    resultado_1: Optional[str] = None,
) -> Optional[str]:
    """Qual efeito tocar entre duas execuções da tela (None = nenhum).

    `anterior` é None na primeira execução da sessão (ex.: F5): nunca toca nada ao abrir a página.
    """
    if anterior is None:
        return None
    fase_ant, visiveis_ant = anterior
    fase, visiveis = atual
    if fase != fase_ant:
        if fase == GamePhase.VOTE_1_RESULT:
            return "demitido" if resultado_1 == "FIRED_INNOCENT" else "empate"
        if fase == GamePhase.AUDIT:
            return "vitoria" if vencedor == "TURMA" else "derrota"
        return _EVENTO_DE_ENTRADA.get(fase)
    if visiveis > visiveis_ant:
        return "fala"
    return None


def montar_config(
    *, ligado: bool, volume_pct: int, musica: Optional[str], evento: Optional[str], token: int
) -> dict:
    """Configuração que vai para o JavaScript (só constantes e números)."""
    return {
        "ligado": bool(ligado),
        "volume": max(0, min(100, int(volume_pct))) / 100,
        "musica": (URL_AUDIO + musica) if musica else None,
        "evento": evento,
        "token": int(token),
    }


# ----------------------------- JavaScript do player fixo -----------------------------

_JS = """
(function () {
  var A = window.__aus;
  if (!A) {
    A = window.__aus = {
      ctx: null, bgm: null, musicaAtual: null, ultimoToken: -1, vol: 0.6, log: [],
      contexto: function () {
        if (!this.ctx) {
          var C = window.AudioContext || window.webkitAudioContext;
          if (!C) { return null; }
          this.ctx = new C();
        }
        if (this.ctx.state === "suspended") { this.ctx.resume().catch(function () {}); }
        return this.ctx;
      },
      tom: function (f, t0, dur, tipo, ganho, f2) {
        var c = this.contexto();
        if (!c) { return; }
        var o = c.createOscillator(), g = c.createGain(), t = c.currentTime + t0;
        o.type = tipo || "sine";
        o.frequency.setValueAtTime(f, t);
        if (f2) { o.frequency.linearRampToValueAtTime(f2, t + dur); }
        var pico = Math.max(0.0002, (ganho || 0.2) * this.vol);
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(pico, t + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        o.connect(g); g.connect(c.destination);
        o.start(t); o.stop(t + dur + 0.05);
      },
      efeito: function (nome) {
        this.log.push(nome);
        var i;
        switch (nome) {
          case "fala":
            this.tom(740, 0, 0.09, "sine", 0.25); this.tom(988, 0.07, 0.11, "sine", 0.2); break;
          case "inicio_rodada":
            this.tom(523, 0, 0.18, "triangle", 0.3); this.tom(784, 0.16, 0.3, "triangle", 0.3); break;
          case "abrir_votacao":
            this.tom(659, 0, 0.12, "square", 0.12); this.tom(784, 0.14, 0.12, "square", 0.12);
            this.tom(988, 0.28, 0.3, "square", 0.14); break;
          case "demitido":
            this.tom(110, 0, 0.55, "sawtooth", 0.35); this.tom(82, 0.05, 0.5, "square", 0.22); break;
          case "empate":
            this.tom(392, 0, 0.25, "triangle", 0.3); this.tom(330, 0.25, 0.25, "triangle", 0.3);
            this.tom(262, 0.5, 0.5, "triangle", 0.3); break;
          case "crise":
            for (i = 0; i < 4; i++) { this.tom(i % 2 ? 880 : 620, i * 0.3, 0.3, "sawtooth", 0.16); } break;
          case "vitoria":
            this.tom(523, 0, 0.15, "triangle", 0.3); this.tom(659, 0.15, 0.15, "triangle", 0.3);
            this.tom(784, 0.3, 0.15, "triangle", 0.3); this.tom(1047, 0.45, 0.7, "triangle", 0.34); break;
          case "derrota":
            this.tom(247, 0, 0.4, "sawtooth", 0.24, 196); this.tom(196, 0.45, 0.4, "sawtooth", 0.24, 147);
            this.tom(147, 0.9, 0.8, "sawtooth", 0.24, 110); break;
        }
      },
      musica: function (url) {
        var vol = this.vol * 0.5;
        if (!url) {
          if (this.bgm) { this.bgm.pause(); this.bgm = null; }
          this.musicaAtual = null; return;
        }
        if (this.bgm && this.musicaAtual === url) { this.bgm.volume = vol; return; }
        if (this.bgm) { this.bgm.pause(); }
        this.bgm = new Audio(url);
        this.bgm.loop = true;
        this.bgm.volume = vol;
        this.musicaAtual = url;
        var p = this.bgm.play();
        if (p && p.catch) { p.catch(function () {}); }
      },
      sync: function (cfg) {
        this.vol = cfg.volume;
        if (!cfg.ligado) { this.musica(null); this.ultimoToken = cfg.token; return; }
        this.musica(cfg.musica);
        if (cfg.evento && cfg.token !== this.ultimoToken) {
          this.ultimoToken = cfg.token;
          this.efeito(cfg.evento);
        }
      }
    };
  }
  A.sync(__CONFIG__);
})();
""".strip()


def _html_do_player(config: dict) -> str:
    return "<script>" + _JS.replace("__CONFIG__", json.dumps(config)) + "</script>"


# ----------------------------- integração com as telas do Host -----------------------------

def _sincronizar_som() -> None:
    st.session_state[SOM_LIGADO] = st.session_state["_w_som"]


def _sincronizar_volume() -> None:
    st.session_state[SOM_VOLUME] = st.session_state["_w_volume"]


def controles_de_som() -> None:
    """Botão Som e volume (chame dentro de `with st.sidebar:`). O estado vale para todas as telas do Host."""
    st.toggle(
        "🔊 Som (efeitos e música)",
        value=st.session_state.get(SOM_LIGADO, False),
        key="_w_som",
        on_change=_sincronizar_som,
    )
    st.slider(
        "Volume",
        0,
        100,
        value=st.session_state.get(SOM_VOLUME, 60),
        key="_w_volume",
        on_change=_sincronizar_volume,
    )
    achadas = faixas_disponiveis()
    faltam = [f for f in FAIXAS if f not in achadas]
    if faltam:
        st.caption("Músicas que faltam em `static/audio/`: " + ", ".join(faltam) + ". Os efeitos funcionam sem elas.")


def tocar(
    fase: GamePhase,
    *,
    visiveis: int = 0,
    vencedor: Optional[str] = None,
    resultado_1: Optional[str] = None,
) -> None:
    """Sincroniza o som com o estado da partida. Chame uma vez por execução, no fim da tela do Host."""
    anterior = st.session_state.get(_PREV)
    atual = (fase, int(visiveis))
    evento = decidir_evento(anterior, atual, vencedor=vencedor, resultado_1=resultado_1)
    st.session_state[_PREV] = atual
    token = st.session_state.get(_TOKEN, 0)
    if evento:
        token += 1
        st.session_state[_TOKEN] = token
    config = montar_config(
        ligado=st.session_state.get(SOM_LIGADO, False),
        volume_pct=st.session_state.get(SOM_VOLUME, 60),
        musica=musica_da_fase(fase, vencedor),
        evento=evento,
        token=token,
    )
    st.html(_html_do_player(config), unsafe_allow_javascript=True)
