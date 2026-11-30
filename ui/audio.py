"""Som do Telão: efeitos sintéticos (Web Audio API) e músicas opcionais de `static/audio/`.

- Só as telas do Host usam este módulo (Lobby, Telão e Auditoria). Os celulares da plateia ficam mudos.
- Os EFEITOS são gerados pelo próprio navegador (osciladores): não há arquivo nem direito autoral.
- As MÚSICAS são arquivos que você coloca em `static/audio/` (lobby, jogo, votacao, crise, vitoria,
  derrota; mp3, ogg, wav ou m4a). Faixa que não existir é só pulada.
- Sem arquivo, toca uma MÚSICA DE FUNDO SINTÉTICA (4 temas: lobby, jogo, votacao, crise), também gerada
  pelo navegador. O arquivo, quando existe, tem prioridade. O botão "Música de fundo" liga/desliga os dois.
- O player fica fixo na página (`window.__aus`): a música não reinicia quando o Streamlit redesenha a tela.
- O som começa LIGADO (`SOM_PADRAO`). O navegador só libera áudio depois de um clique na página: o Host já
  clica no PIN e em "Iniciar Sala", e o primeiro clique ou tecla destrava o que ainda estiver bloqueado.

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
TEMAS = ("lobby", "jogo", "votacao", "crise")  # músicas sintéticas implementadas no JavaScript

# Chaves de session_state (persistem entre as telas do Host)
SOM_LIGADO = "som_ligado"
SOM_VOLUME = "som_volume"
SOM_MUSICA = "som_musica"
SOM_PADRAO = True  # som e música começam ligados; o Host desliga na barra lateral se não quiser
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


def tema_da_fase(fase: GamePhase) -> Optional[str]:
    """Tema da música de fundo sintética da fase (None = sem música, ex.: Auditoria)."""
    tema = _FAIXA_DA_FASE.get(fase)
    return tema if tema in TEMAS else None


def montar_config(
    *,
    ligado: bool,
    volume_pct: int,
    musica: Optional[str],
    evento: Optional[str],
    token: int,
    tema: Optional[str] = None,
) -> dict:
    """Configuração que vai para o JavaScript (só constantes e números).

    `musica` (arquivo de static/audio) tem prioridade; `tema` é a música sintética usada quando não há arquivo.
    """
    return {
        "ligado": bool(ligado),
        "volume": max(0, min(100, int(volume_pct))) / 100,
        "musica": (URL_AUDIO + musica) if musica else None,
        "tema": tema if tema in TEMAS else None,
        "evento": evento,
        "token": int(token),
    }


# ----------------------------- JavaScript do player fixo -----------------------------

_JS = """
(function () {
  // Músicas de fundo sintéticas (composições simples e originais, geradas por osciladores).
  // raiz = nota base (Hz); prog = [deslocamento em semitons, "m" menor | "M" maior] por compasso;
  // baixo, arp, bumbo = padrões de 8 passos (colcheias) por compasso; chiado = chimbal nos contratempos.
  var TEMAS = {
    lobby: {
      bpm: 88, raiz: 220, prog: [[0, "m"], [-4, "M"], [3, "M"], [-2, "M"]],
      baixo: [0, null, null, null, 7, null, null, null], arp: [0, 1, 2, 1, 3, 2, 1, 2],
      onda: "sine", bumbo: null, chiado: false
    },
    jogo: {
      bpm: 100, raiz: 220, prog: [[0, "m"], [0, "m"], [-4, "M"], [-5, "M"]],
      baixo: [0, null, 0, null, 0, null, 0, null], arp: [null, null, 2, null, null, null, 1, null],
      onda: "triangle", bumbo: null, chiado: false
    },
    votacao: {
      bpm: 116, raiz: 146.83, prog: [[0, "m"], [-4, "M"], [5, "m"], [7, "M"]],
      baixo: [0, 0, null, 0, 0, null, 0, null], arp: [null, 2, null, 1, null, 2, null, 1],
      onda: "triangle", bumbo: [1, 0, 0, 0, 1, 0, 0, 0], chiado: true
    },
    crise: {
      bpm: 138, raiz: 164.81, prog: [[0, "m"], [1, "M"], [0, "m"], [1, "M"]],
      baixo: [0, 0, 0, 0, 0, 0, 0, 0], arp: [0, 2, 1, 2, 0, 2, 1, 2],
      onda: "sawtooth", bumbo: [1, 0, 1, 0, 1, 0, 1, 0], chiado: true
    }
  };
  var ACORDE = { m: [0, 3, 7], M: [0, 4, 7] };
  var FATOR_MUSICA = 1.0;

  var A = window.__aus;
  if (!A || A.versao !== 2) {
    if (A && A.bgm) { A.bgm.pause(); }
    if (A && A.pararSintese) { A.pararSintese(); }
    var ctxAntigo = A ? A.ctx : null;
    A = window.__aus = {
      versao: 2, ctx: ctxAntigo, bgm: null, musicaAtual: null, ultimoToken: -1, vol: 0.6, log: [],
      mus: null, temaAtual: null, timer: null, passo: 0, proximo: 0, temas: [],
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
        var c0 = this.contexto();
        if (!c0 || c0.state !== "running") { return; }  // navegador ainda sem clique: não acumula efeitos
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
        if (this.bgm && this.musicaAtual === url) {
          this.bgm.volume = vol;
          if (this.bgm.paused) { var q = this.bgm.play(); if (q && q.catch) { q.catch(function () {}); } }
          return;
        }
        if (this.bgm) { this.bgm.pause(); }
        this.bgm = new Audio(url);
        this.bgm.loop = true;
        this.bgm.volume = vol;
        this.musicaAtual = url;
        var p = this.bgm.play();
        if (p && p.catch) { p.catch(function () {}); }
      },
      nota: function (c, destino, f, t, dur, tipo, ganho, ataque) {
        var o = c.createOscillator(), g = c.createGain(), a = ataque || 0.02;
        o.type = tipo;
        o.frequency.setValueAtTime(f, t);
        g.gain.setValueAtTime(0.0001, t);
        g.gain.linearRampToValueAtTime(ganho, t + a);
        g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        o.connect(g); g.connect(destino);
        o.start(t); o.stop(t + dur + 0.05);
      },
      agendar: function (c, destino, tema, passo, t) {
        // Agenda uma colcheia (passo) da música `tema` no instante `t` de qualquer AudioContext.
        var def = TEMAS[tema];
        if (!def) { return; }
        var dt = 60 / def.bpm / 2, s = passo % 8;
        var comp = def.prog[Math.floor(passo / 8) % def.prog.length];
        var desloc = comp[0], acorde = ACORDE[comp[1]];
        var f = function (semitons) { return def.raiz * Math.pow(2, semitons / 12); };
        var i, b, g, r, d, n;
        if (s === 0) {
          for (i = 0; i < 3; i++) { this.nota(c, destino, f(desloc + acorde[i]), t, dt * 8, "triangle", 0.05, 0.5); }
        }
        if (def.baixo[s] !== null) {
          this.nota(c, destino, f(desloc + def.baixo[s]) / 2, t, dt * 0.95, def.onda === "sawtooth" ? "sawtooth" : "triangle", def.onda === "sawtooth" ? 0.12 : 0.22);
        }
        if (def.arp[s] !== null) {
          n = def.arp[s];
          this.nota(c, destino, f(desloc + acorde[n % 3] + 12 * (1 + Math.floor(n / 3))), t, dt * 1.6, def.onda === "sawtooth" ? "square" : def.onda, 0.07);
        }
        if (def.bumbo && def.bumbo[s]) {
          b = c.createOscillator(); g = c.createGain();
          b.type = "sine";
          b.frequency.setValueAtTime(120, t);
          b.frequency.exponentialRampToValueAtTime(45, t + 0.14);
          g.gain.setValueAtTime(0.4, t);
          g.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
          b.connect(g); g.connect(destino);
          b.start(t); b.stop(t + 0.2);
        }
        if (def.chiado && s % 2 === 1) {
          r = c.__ruido;
          if (!r) {
            r = c.__ruido = c.createBuffer(1, Math.floor(c.sampleRate * 0.1), c.sampleRate);
            d = r.getChannelData(0);
            for (i = 0; i < d.length; i++) { d[i] = Math.random() * 2 - 1; }
          }
          var src = c.createBufferSource(), filtro = c.createBiquadFilter(), gh = c.createGain();
          src.buffer = r;
          filtro.type = "highpass"; filtro.frequency.value = 7000;
          gh.gain.setValueAtTime(0.07, t);
          gh.gain.exponentialRampToValueAtTime(0.0001, t + 0.05);
          src.connect(filtro); filtro.connect(gh); gh.connect(destino);
          src.start(t); src.stop(t + 0.06);
        }
      },
      avancar: function () {
        var c = this.ctx, def = TEMAS[this.temaAtual];
        if (!c || !def || !this.mus) { return; }
        var dt = 60 / def.bpm / 2;
        while (this.proximo < c.currentTime + 1.0) {
          this.agendar(c, this.mus, this.temaAtual, this.passo, this.proximo);
          this.proximo += dt;
          this.passo += 1;
        }
      },
      pararSintese: function () {
        if (this.timer) { clearInterval(this.timer); this.timer = null; }
        if (this.mus && this.ctx) {
          var g = this.mus, c = this.ctx;
          try {
            g.gain.cancelScheduledValues(c.currentTime);
            g.gain.setValueAtTime(Math.max(g.gain.value, 0.0001), c.currentTime);
            g.gain.linearRampToValueAtTime(0.0001, c.currentTime + 0.4);
          } catch (e) {}
          setTimeout(function () { try { g.disconnect(); } catch (e) {} }, 700);
        }
        this.mus = null;
        this.temaAtual = null;
      },
      sintese: function (tema) {
        if (!tema || !TEMAS[tema]) { this.pararSintese(); return; }
        var c = this.contexto();
        if (!c) { return; }
        if (tema === this.temaAtual && this.mus) {
          this.mus.gain.setTargetAtTime(this.vol * FATOR_MUSICA, c.currentTime, 0.05);
          return;
        }
        this.pararSintese();
        var g = c.createGain();
        g.gain.setValueAtTime(0.0001, c.currentTime);
        g.gain.linearRampToValueAtTime(Math.max(this.vol * FATOR_MUSICA, 0.0001), c.currentTime + 0.8);
        g.connect(c.destination);
        this.mus = g;
        this.temaAtual = tema;
        this.temas.push(tema);
        this.passo = 0;
        this.proximo = c.currentTime + 0.1;
        var self = this;
        this.timer = setInterval(function () { self.avancar(); }, 100);
        this.avancar();
      },
      sync: function (cfg) {
        this.vol = cfg.volume;
        if (!cfg.ligado) { this.musica(null); this.sintese(null); this.ultimoToken = cfg.token; return; }
        this.musica(cfg.musica);
        this.sintese(cfg.musica ? null : cfg.tema);
        if (cfg.evento && cfg.token !== this.ultimoToken) {
          this.ultimoToken = cfg.token;
          this.efeito(cfg.evento);
        }
      }
    };
  }
  if (!window.__ausDestravar) {
    // O navegador só libera som depois de um clique ou tecla na página: o primeiro destrava o que estava bloqueado.
    window.__ausDestravar = true;
    var destravar = function () {
      var X = window.__aus;
      if (!X) { return; }
      if (X.ctx && X.ctx.state === "suspended") { X.ctx.resume().catch(function () {}); }
      if (X.bgm && X.bgm.paused) { var r = X.bgm.play(); if (r && r.catch) { r.catch(function () {}); } }
    };
    document.addEventListener("pointerdown", destravar, true);
    document.addEventListener("keydown", destravar, true);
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


def _sincronizar_musica() -> None:
    st.session_state[SOM_MUSICA] = st.session_state["_w_musica"]


def controles_de_som() -> None:
    """Botão Som e volume (chame dentro de `with st.sidebar:`). O estado vale para todas as telas do Host."""
    st.toggle(
        "🔊 Som (efeitos e música)",
        value=st.session_state.get(SOM_LIGADO, SOM_PADRAO),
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
    st.toggle(
        "🎵 Música de fundo",
        value=st.session_state.get(SOM_MUSICA, True),
        key="_w_musica",
        on_change=_sincronizar_musica,
    )
    achadas = faixas_disponiveis()
    faltam = [f for f in FAIXAS if f not in achadas]
    if faltam:
        st.caption(
            "Sem arquivo em `static/audio/`, toca uma música de fundo gerada pelo navegador. "
            "Faltam arquivos: " + ", ".join(faltam) + "."
        )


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
    com_musica = st.session_state.get(SOM_MUSICA, True)
    config = montar_config(
        ligado=st.session_state.get(SOM_LIGADO, SOM_PADRAO),
        volume_pct=st.session_state.get(SOM_VOLUME, 60),
        musica=musica_da_fase(fase, vencedor) if com_musica else None,
        tema=tema_da_fase(fase) if com_musica else None,
        evento=evento,
        token=token,
    )
    st.html(_html_do_player(config), unsafe_allow_javascript=True)
