"""Estilos de alto contraste para projetor, cache de sprites e metadados visuais.

Todo texto vindo de agentes ou de jogadores que for renderizado com
`unsafe_allow_html=True` passa por `html.escape()` dentro dos helpers deste módulo.
As telas devem usar os helpers (`speech_bubble_html`, `chief_banner_html`,
`agent_card_html`, `sprite_html`) em vez de montar HTML na mão.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Optional

import streamlit as st

from core.models import RoleId

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

# Metadados visuais de cada papel. `texto` é a cor do texto sobre o badge colorido
# (escolhida para manter contraste legível no projetor).
ROLE_META: dict[RoleId, dict[str, str]] = {
    RoleId.FINANCEIRO: {
        "cargo": "Gerente Financeiro",
        "cor": "Vermelho",
        "hex": "#E53935",
        "texto": "#FFFFFF",
        "descricao": "Caixa, pagamentos e dupla aprovação",
        "perfil_normal": (
            "Protege o fluxo de caixa, exige dupla aprovação nos pagamentos, mantém a "
            "conciliação bancária em dia e preserva reservas fiscais e proteção patrimonial."
        ),
        "perfil_sabotador": (
            "Pode afrouxar aprovações de pagamento, adiar conferências bancárias, misturar "
            "verbas reservadas ou cortar proteções essenciais em nome da pressa ou da economia."
        ),
        "arquivo": "Red.png",
    },
    RoleId.RH: {
        "cargo": "Gerente de RH",
        "cor": "Azul",
        "hex": "#1E88E5",
        "texto": "#0B0E14",
        "descricao": "Pessoas, CLT e segurança do trabalho",
        "perfil_normal": (
            "Garante contratações regulares (CLT), folha e bônus validados por dados oficiais, "
            "treinamentos obrigatórios, EPIs e segurança da equipe."
        ),
        "perfil_sabotador": (
            "Pode sugerir vínculos irregulares, liberar pagamentos por controles informais ou "
            "flexibilizar treinamentos e itens de segurança usando prazo ou custo como desculpa."
        ),
        "arquivo": "Blue.png",
    },
    RoleId.CONTROLADORIA: {
        "cargo": "Controller",
        "cor": "Verde",
        "hex": "#43A047",
        "texto": "#0B0E14",
        "descricao": "Números confiáveis e controles internos",
        "perfil_normal": (
            "Garante orçamento realista, receitas reconhecidas no período correto, separação "
            "adequada entre despesa e investimento e auditoria interna ativa."
        ),
        "perfil_sabotador": (
            "Pode tentar inflar resultados adiantando ganhos futuros, reclassificar gastos "
            "correntes como investimento ou suspender conferências internas para simplificar o balanço."
        ),
        "arquivo": "Green.png",
    },
    RoleId.COMPRAS: {
        "cargo": "Gerente de Compras",
        "cor": "Amarelo",
        "hex": "#F9A825",
        "texto": "#0B0E14",
        "descricao": "Cotação e fornecedores homologados",
        "perfil_normal": (
            "Exige cotação com pelo menos 3 fornecedores homologados, contratos claros, "
            "controle de qualidade e transparência sem conflito de interesses."
        ),
        "perfil_sabotador": (
            "Pode defender contratação direta sem concorrência, escolher fornecedor sem "
            "homologação ou omitir vínculos pessoais alegando urgência ou preço baixo."
        ),
        "arquivo": "Yellow.png",
    },
    RoleId.CHEFE: {
        "cargo": "Diretoria",
        "cor": "Ciano",
        "hex": "#00ACC1",
        "texto": "#0B0E14",
        "descricao": "Controlador Determinístico",
        "perfil_normal": (
            "Controlador determinístico da partida: conduz pautas, prazos e auditorias. "
            "Nunca é o sabotador e não entra na votação."
        ),
        "perfil_sabotador": "",
        "arquivo": "Cyan.png",
    },
}

CHIEF_LABEL = "DIRETORIA / CONTROLADOR DETERMINÍSTICO"


@st.cache_data(show_spinner=False)
def get_sprite_base64(role_id: RoleId) -> str:
    """Lê o PNG do papel uma única vez e devolve um data-URI base64 (cache em memória)."""
    arquivo = ROLE_META[RoleId(role_id)]["arquivo"]
    dados = (ASSETS_DIR / arquivo).read_bytes()
    return "data:image/png;base64," + base64.b64encode(dados).decode("ascii")


GLOBAL_CSS = """
.agent-row { display: flex; gap: 16px; align-items: flex-start; margin: 14px 0; }
.agent-sprite { width: 72px; height: 72px; flex: 0 0 auto; border-radius: 50%; background: #0F1218; }
.agent-bubble {
  flex: 1; background: #1E222B; color: #FFFFFF;
  border-left: 5px solid var(--role-color, #888888);
  border-radius: 10px; padding: 14px 18px;
  font-size: 1.2rem; line-height: 1.5;
}
.agent-bubble .fala { margin-top: 8px; color: #FFFFFF; }
.role-badge {
  display: inline-block; padding: 2px 12px; border-radius: 999px;
  font-weight: 700; font-size: 0.95rem; letter-spacing: 0.02em;
  background: var(--role-color, #888888); color: var(--role-text, #0B0E14);
}
.cover-badge {
  display: inline-block; margin-left: 8px; padding: 2px 10px; border-radius: 999px;
  font-size: 0.85rem; font-weight: 600; color: #FFFFFF;
  background: #37404F; border: 1px dashed #9AA4B2;
}
.chief-banner {
  text-align: center; background: #0F2A2E; color: #FFFFFF;
  border: 2px solid #00ACC1; border-radius: 12px;
  padding: 14px 20px; margin: 16px 0; font-size: 1.2rem; line-height: 1.5;
}
.chief-banner .chief-sprite { width: 56px; height: 56px; border-radius: 50%; background: #0F1218; }
.chief-banner .chief-label { display: block; margin: 6px 0; color: #00ACC1; font-weight: 800; font-size: 0.9rem; letter-spacing: 0.08em; }
.agent-card {
  position: relative; display: flex; gap: 12px; align-items: center;
  background: #1E222B; color: #FFFFFF;
  border-left: 5px solid var(--role-color, #888888);
  border-radius: 10px; padding: 10px 12px; margin-bottom: 10px;
  font-size: 1.05rem; line-height: 1.4;
}
.agent-card .agent-sprite { width: 56px; height: 56px; }
.agent-card .agent-card-text { flex: 1; color: #FFFFFF; }
.agent-card .agent-card-text .cargo { font-weight: 700; }
.agent-fired .agent-sprite { filter: grayscale(100%); opacity: 0.45; }
.agent-fired .agent-card-text { opacity: 0.6; }
.fired-stamp {
  position: absolute; right: 10px; top: 50%; transform: translateY(-50%) rotate(-12deg);
  padding: 2px 10px; border: 3px solid #E53935; border-radius: 6px;
  color: #E53935; background: rgba(15, 18, 24, 0.75);
  font-weight: 900; font-size: 1rem; letter-spacing: 0.1em;
}
.hero { display: flex; justify-content: center; gap: 22px; margin: 8px 0 14px 0; }
.hero .agent-sprite { width: 96px; height: 96px; }
.player-badges { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.player-badge {
  background: #1E222B; color: #FFFFFF; border: 1px solid #37404F;
  border-radius: 999px; padding: 4px 14px; font-size: 1.05rem; font-weight: 600;
}
.scenario-card {
  background: #1E222B; color: #FFFFFF; border-left: 5px solid #00ACC1;
  border-radius: 10px; padding: 14px 18px; margin-bottom: 12px;
}
.scenario-card .titulo { font-weight: 800; font-size: 1.25rem; color: #FFFFFF; }
.scenario-card .resumo { margin-top: 4px; font-size: 1.05rem; line-height: 1.45; color: #E6EAF0; }
.scenario-pill {
  display: inline-block; padding: 4px 16px; border-radius: 999px; margin-bottom: 8px;
  background: #0F2A2E; color: #FFFFFF; border: 1px solid #00ACC1; font-weight: 700; font-size: 1.05rem;
}
.stepper { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 14px 0; }
.step {
  padding: 4px 12px; border-radius: 999px; background: #1E222B; color: #8F99A8;
  border: 1px solid #37404F; font-weight: 600; font-size: 0.95rem;
}
.step.done { color: #C9D1DC; }
.step.current { background: #00ACC1; color: #0B0E14; border-color: #00ACC1; font-weight: 800; }
.result-card {
  text-align: center; background: #1E222B; color: #FFFFFF; border-radius: 12px;
  padding: 22px 26px; margin: 12px 0; font-size: 1.5rem; line-height: 1.4; font-weight: 700;
  border: 3px solid var(--result-color, #888888);
}
.result-card .result-tag { display: block; margin-bottom: 8px; color: var(--result-color, #888888); font-weight: 900; font-size: 1.1rem; letter-spacing: 0.12em; }
.result-card .result-extra { display: block; margin-top: 10px; font-size: 1.1rem; font-weight: 500; color: #E6EAF0; }
.sprite-xl { width: 160px; height: 160px; border-radius: 50%; background: #0F1218; }
.thought-card {
  background: #2A1F2D; color: #FFFFFF; border: 1px dashed #C77DFF; border-radius: 10px;
  padding: 14px 18px; font-size: 1.15rem; line-height: 1.5; font-style: italic;
}
.thought-card .thought-tag { display: block; margin-bottom: 6px; font-style: normal; font-weight: 800; font-size: 0.85rem; letter-spacing: 0.08em; color: #C77DFF; }
.role-dossier {
  position: relative; background: #1E222B; color: #FFFFFF;
  border-left: 5px solid var(--role-color, #888888);
  border-radius: 10px; padding: 12px 14px; margin-bottom: 12px;
  font-size: 0.98rem; line-height: 1.45;
}
.role-dossier-header { display: flex; gap: 12px; align-items: center; margin-bottom: 10px; }
.role-dossier-header .agent-sprite { width: 52px; height: 52px; }
.role-dossier-meta { display: flex; flex-direction: column; gap: 3px; }
.role-dossier-sub { font-size: 0.82rem; font-weight: 700; color: #64B5F6; letter-spacing: 0.02em; }
.role-dossier-row { display: flex; gap: 8px; align-items: flex-start; margin-top: 6px; }
.role-dossier-icon { flex: 0 0 auto; font-size: 1.05rem; line-height: 1.35; }
.role-dossier-body { flex: 1; }
.role-dossier-label-ok { font-weight: 700; color: #90CAF9; }
.role-dossier-label-sab { font-weight: 700; color: #EF9A9A; }
.role-dossier-sab-text { font-style: italic; color: #F2D7D5; }
.timer-box {
  background: #161A22; color: #FFFFFF;
  border: 2px solid var(--timer-color, #00ACC1);
  border-radius: 10px; padding: 10px 14px; margin: 10px 0 12px 0;
}
.timer-header {
  display: flex; justify-content: space-between; align-items: center;
  font-weight: 800; font-size: 1.1rem; color: var(--timer-color, #00ACC1);
  margin-bottom: 8px;
}
.timer-total { font-size: 0.85rem; font-weight: 600; color: #9AA4B2; }
.timer-track { width: 100%; height: 10px; background: #2A3140; border-radius: 999px; overflow: hidden; }
.timer-fill { height: 100%; background: var(--timer-color, #00ACC1); transition: width 0.35s linear; }
""".strip()


def inject_global_css() -> None:
    """Injeta o CSS global (chamada uma vez por execução, em `app.py`)."""
    st.markdown(f"<style>{GLOBAL_CSS}</style>", unsafe_allow_html=True)


def _esc(texto: object) -> str:
    return html.escape(str(texto), quote=True)


def _role_vars(role_id: RoleId) -> str:
    meta = ROLE_META[RoleId(role_id)]
    return f"--role-color: {meta['hex']}; --role-text: {meta['texto']};"


def sprite_html(role_id: RoleId, css_class: str = "agent-sprite") -> str:
    """Tag <img> do sprite do papel (data-URI em cache)."""
    meta = ROLE_META[RoleId(role_id)]
    return f'<img class="{_esc(css_class)}" src="{get_sprite_base64(RoleId(role_id))}" alt="{_esc(meta["cargo"])}">'


def role_badge_html(role_id: RoleId) -> str:
    meta = ROLE_META[RoleId(role_id)]
    return f'<span class="role-badge" style="{_role_vars(role_id)}">{_esc(meta["cargo"])} · {_esc(meta["cor"])}</span>'


def speech_bubble_html(role_id: RoleId, fala: str, covering_role_id: Optional[RoleId] = None) -> str:
    """Balão de fala de um agente: sprite à esquerda, borda e badge na cor do cargo."""
    cobertura = ""
    if covering_role_id is not None:
        cargo_coberto = ROLE_META[RoleId(covering_role_id)]["cargo"]
        cobertura = f'<span class="cover-badge">Cobrindo: {_esc(cargo_coberto)}</span>'
    return (
        f'<div class="agent-row" style="{_role_vars(role_id)}">'
        f"{sprite_html(role_id)}"
        f'<div class="agent-bubble">{role_badge_html(role_id)}{cobertura}'
        f'<div class="fala">{_esc(fala)}</div></div></div>'
    )


def chief_banner_html(fala: str) -> str:
    """Banner centralizado da Diretoria (Controlador Determinístico)."""
    return (
        '<div class="chief-banner">'
        f"{sprite_html(RoleId.CHEFE, 'chief-sprite')}"
        f'<span class="chief-label">{_esc(CHIEF_LABEL)}</span>'
        f"<div>{_esc(fala)}</div></div>"
    )


def agent_card_html(role_id: RoleId, texto: str = "", fired: bool = False) -> str:
    """Card compacto de um cargo (Quadro de Decisões). `fired=True` aplica cinza + selo DEMITIDO."""
    meta = ROLE_META[RoleId(role_id)]
    classe = "agent-card agent-fired" if fired else "agent-card"
    selo = '<span class="fired-stamp">DEMITIDO</span>' if fired else ""
    detalhe = _esc(texto) if texto else _esc(meta["descricao"])
    return (
        f'<div class="{classe}" style="{_role_vars(role_id)}">'
        f"{sprite_html(role_id)}"
        f'<div class="agent-card-text"><div class="cargo">{_esc(meta["cargo"])}</div><div>{detalhe}</div></div>'
        f"{selo}</div>"
    )


def role_profile_card_html(role_id: RoleId, fired: bool = False) -> str:
    """Carta detalhada do papel (o que faz quando inocente vs. o que pode fazer como sabotador)."""
    papel = RoleId(role_id)
    meta = ROLE_META[papel]
    classe = "role-dossier agent-fired" if fired else "role-dossier"
    selo = '<span class="fired-stamp">DEMITIDO</span>' if fired else ""
    subtitulo = "Fora da votação · Controlador" if papel == RoleId.CHEFE else "Diretoria · Suspeito"

    bloco_normal = (
        '<div class="role-dossier-row">'
        '<span class="role-dossier-icon">💬</span>'
        '<div class="role-dossier-body">'
        '<span class="role-dossier-label-ok">Inocente:</span> '
        f'{_esc(meta["perfil_normal"])}'
        "</div></div>"
    )
    bloco_sabotador = ""
    if meta.get("perfil_sabotador"):
        bloco_sabotador = (
            '<div class="role-dossier-row">'
            '<span class="role-dossier-icon">❓</span>'
            '<div class="role-dossier-body role-dossier-sab-text">'
            '<span class="role-dossier-label-sab">Se for o sabotador:</span> '
            f'{_esc(meta["perfil_sabotador"])}'
            "</div></div>"
        )

    return (
        f'<div class="{classe}" style="{_role_vars(papel)}">'
        '<div class="role-dossier-header">'
        f"{sprite_html(papel)}"
        '<div class="role-dossier-meta">'
        f"{role_badge_html(papel)}"
        f'<span class="role-dossier-sub">{_esc(subtitulo)}</span>'
        "</div></div>"
        f"{bloco_normal}{bloco_sabotador}{selo}</div>"
    )


def safe_username_html(nome: str) -> str:
    """Apelido seguro para HTML. O store já guarda o apelido escapado; `unescape` + `escape`
    garante o escape sem duplicar (um `&lt;` salvo não vira `&amp;lt;`)."""
    return html.escape(html.unescape(str(nome)), quote=True)


def hero_html() -> str:
    """Faixa com os 5 sprites do cabeçalho da Tela 1."""
    ordem = (RoleId.FINANCEIRO, RoleId.RH, RoleId.CONTROLADORIA, RoleId.COMPRAS, RoleId.CHEFE)
    return '<div class="hero">' + "".join(sprite_html(r) for r in ordem) + "</div>"


def player_badges_html(nomes: list[str]) -> str:
    """Grade de badges com os apelidos dos alunos conectados."""
    if not nomes:
        return '<div class="player-badges"><span class="player-badge">Aguardando alunos...</span></div>'
    badges = "".join(f'<span class="player-badge">{safe_username_html(n)}</span>' for n in nomes)
    return f'<div class="player-badges">{badges}</div>'


def scenario_card_html(titulo: str, resumo: str) -> str:
    """Card de um cenário (título + resumo curto) para a votação de cenário."""
    return (
        '<div class="scenario-card">'
        f'<div class="titulo">{_esc(titulo)}</div><div class="resumo">{_esc(resumo)}</div></div>'
    )


# Etapas visíveis no topo do Telão (Tela 4), na ordem da partida.
ETAPAS_JOGO: tuple[str, ...] = (
    "Rodada 1: Propostas",
    "Rodada 2: Debate Cruzado",
    "Interrogatório",
    "1ª Demissão",
    "Rodada de Crise",
    "Demissão Final",
)


def etapa_da_fase(fase) -> Optional[int]:
    """Índice em `ETAPAS_JOGO` correspondente à fase (ou None fora do Telão)."""
    from core.models import GamePhase

    mapa = {
        GamePhase.PHASE1_R1: 0,
        GamePhase.PHASE1_R2: 1,
        GamePhase.INTERROGATION_VOTE: 2,
        GamePhase.INTERROGATION_ANSWERS: 2,
        GamePhase.VOTE_1: 3,
        GamePhase.VOTE_1_RESULT: 3,
        GamePhase.PHASE2_CRISIS: 4,
        GamePhase.VOTE_2: 5,
    }
    return mapa.get(fase)


def phase_stepper_html(etapa_atual: Optional[int]) -> str:
    """Indicador de etapa: concluídas em cinza claro, a atual em destaque ciano."""
    itens = []
    for i, nome in enumerate(ETAPAS_JOGO):
        classe = "step"
        if etapa_atual is not None and i < etapa_atual:
            classe += " done"
        elif etapa_atual == i:
            classe += " current"
        itens.append(f'<span class="{classe}">{_esc(nome)}</span>')
    return '<div class="stepper">' + "".join(itens) + "</div>"


def scenario_pill_html(titulo: str) -> str:
    """Badge com o cenário em andamento."""
    return f'<span class="scenario-pill">📌 {_esc(titulo)}</span>'


def result_card_html(tag: str, texto: str, extra: str = "", cor: str = "#E53935") -> str:
    """Card dramático de resultado de votação (demissão ou empate)."""
    detalhe = f'<span class="result-extra">{_esc(extra)}</span>' if extra else ""
    return (
        f'<div class="result-card" style="--result-color: {_esc(cor)};">'
        f'<span class="result-tag">{_esc(tag)}</span>{_esc(texto)}{detalhe}</div>'
    )


MOBILE_CSS = """
div.stButton > button { min-height: 3.4rem; font-size: 1.15rem; font-weight: 700; white-space: normal; }
div.stFormSubmitButton > button { min-height: 3.4rem; font-size: 1.15rem; font-weight: 700; }
.block-container { padding-top: 1.2rem; padding-left: 1rem; padding-right: 1rem; }
""".strip()


def inject_mobile_css() -> None:
    """Botões grandes e margens curtas para as telas do celular da plateia."""
    st.markdown(f"<style>{MOBILE_CSS}</style>", unsafe_allow_html=True)


def thought_card_html(texto: str) -> str:
    """Card do pensamento privado de um agente (aba de tracing da Auditoria)."""
    return f'<div class="thought-card"><span class="thought-tag">PENSAMENTO PRIVADO</span>{_esc(texto)}</div>'
