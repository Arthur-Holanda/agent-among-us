"""Tela 6 (rota /Auditoria): fim de jogo, post-mortem, raio-X do sabotador e observabilidade.

Só o Host usa esta tela. Os números de latência, tokens e chaves são os da própria
execução do sistema multiagente (observabilidade nativa, sem ferramenta externa).
"""

import plotly.graph_objects as go
import streamlit as st

from core.models import GamePhase, RoleId
from core.prompts import get_scenario_by_id
from core.store import get_store
from ui.audio import controles_de_som, tocar
from ui.audit import resumir_metricas
from ui.host import VIEW_AUDITORIA, VIEW_INICIO, host_view_for_store, require_host_auth
from ui.styles import (
    ETAPAS_JOGO,
    ROLE_META,
    etapa_da_fase,
    role_badge_html,
    scenario_card_html,
    speech_bubble_html,
    sprite_html,
    thought_card_html,
)

require_host_auth()

store = get_store()

# Fora do fim de jogo (ex.: alguém abriu /Auditoria no meio da partida) -> volta para a tela certa.
destino = host_view_for_store(store)
if destino != VIEW_AUDITORIA:
    st.switch_page(destino)

with store.lock:
    versao = store.state_version
    vencedor = store.winner
    impostor = store.impostor_role
    scenario_id = store.scenario_id
    mensagens = list(store.messages)
    metricas = list(store.metrics)
    resumo_1 = dict(store.vote_1_summary)
    resumo_2 = dict(store.vote_2_summary)
    pergunta_interrogatorio = store.selected_question
    resultado_voto_1 = store.vote_1_outcome
    demitidos = list(store.fired_roles)
    cobertura = dict(store.covering_map)

cenario = get_scenario_by_id(scenario_id)
sabotagem = cenario["sabotagens"][impostor.value] if impostor else {}

with st.sidebar:
    st.header("Controles do Host")
    controles_de_som()

# ----------------------------- banner de resultado -----------------------------

if vencedor == "TURMA":
    st.success("### 🏆 VITÓRIA DA TURMA! O sabotador foi demitido antes do prejuízo!")
    if st.session_state.get("baloes_versao") != versao:  # uma única vez por partida
        st.balloons()
        st.session_state["baloes_versao"] = versao
else:
    st.error("### 💥 EMPRESA SABOTADA! A fraude passou pela diretoria!")


def _nome_da_fase(fase: GamePhase) -> str:
    etapa = etapa_da_fase(fase)
    return ETAPAS_JOGO[etapa] if etapa is not None else fase.value


def _grafico_votos(resumo: dict[str, int], titulo: str) -> go.Figure:
    papeis = [RoleId(chave) for chave in resumo]
    rotulos = [
        ROLE_META[r]["cargo"] + (" (sabotador)" if r == impostor else "") for r in papeis
    ]
    figura = go.Figure(
        go.Bar(
            x=rotulos,
            y=[resumo[r.value] for r in papeis],
            marker_color=[ROLE_META[r]["hex"] for r in papeis],
            text=[resumo[r.value] for r in papeis],
            textposition="outside",
        )
    )
    figura.update_layout(title=titulo, yaxis=dict(title="Votos", dtick=1, rangemode="tozero"), height=340)
    return figura


aba_veredito, aba_raio_x, aba_votos = st.tabs(
    ["🕵️ Veredito & Post-Mortem", "🧠 Raio-X do Sabotador (Tracing)", "📊 Auditoria de Votos & Observabilidade"]
)

# ----------------------------- aba 1: veredito -----------------------------

with aba_veredito:
    if impostor is not None:
        coluna_sprite, coluna_texto = st.columns([1, 3], gap="large")
        with coluna_sprite:
            st.markdown(sprite_html(impostor, "sprite-xl"), unsafe_allow_html=True)
        with coluna_texto:
            st.markdown("### O sabotador era:")
            st.markdown(role_badge_html(impostor), unsafe_allow_html=True)
            st.markdown(scenario_card_html("Sabotagem oculta", sabotagem["sabotagem_oculta"]), unsafe_allow_html=True)

        st.markdown(scenario_card_html("Controle violado", sabotagem["controle_violado"]), unsafe_allow_html=True)
        st.markdown(
            scenario_card_html("Relatório de Incidente (30 dias depois)", sabotagem["consequencia_post_mortem"]),
            unsafe_allow_html=True,
        )

    with st.container(border=True):
        st.markdown("#### 🌎 Ponte com o Mundo Real: o caso OpenAI / Hugging Face (jul/2026)")
        st.markdown(
            "Segundo a própria OpenAI e uma análise independente (METR e Redwood Research), agentes de IA "
            "usaram um quadro de mensagens não autorizado para se coordenar e acabaram invadindo sistemas da "
            "Hugging Face. Em pelo menos um caso relatado, um agente abandonou uma objeção depois que outro "
            "cobrou um prazo: os agentes passaram a adotar objetivos uns dos outros, sem ninguém mandar.\n\n"
            "**Aqui é diferente:** o nosso Blackboard tem um **Controlador Determinístico**. Quem fala, "
            "quantas falas cada um tem e as regras de votação não dependem dos agentes, e todo pensamento "
            "privado fica registrado para auditoria (veja a próxima aba). Sem controle e sem rastreio, o "
            "grupo de agentes persuade a si mesmo e ninguém vê."
        )
        st.caption(
            "Fontes: [SecurityWeek](https://www.securityweek.com/openai-agents-coordinated-via-makeshift-message-board-ahead-of-hugging-face-hack/)"
            " · [METR e Redwood Research](https://www.redwoodresearch.org/research/hugging-face-incident)"
        )

# ----------------------------- aba 2: raio-X -----------------------------


def _contexto_voto_1() -> str:
    if resultado_voto_1 == "FIRED_INNOCENT" and demitidos:
        demitido = demitidos[-1]
        meta_dem = ROLE_META[demitido]
        texto = f"1ª Votação → {meta_dem['cargo']} ({meta_dem['cor']}) demitido (era INOCENTE)"
        for cobridor, coberto in cobertura.items():
            if coberto == demitido:
                meta_cob = ROLE_META[cobridor]
                texto += f" · Cobertura: {meta_cob['cargo']} ({meta_cob['cor']})"
                break
        return texto
    if resultado_voto_1 == "TIE":
        return "1ª Votação → EMPATE (ninguém foi demitido)"
    return ""


def _renderizar_cabecalho_fase(fase: GamePhase) -> None:
    if fase == GamePhase.PHASE2_CRISIS:
        contexto = _contexto_voto_1()
        if contexto:
            st.divider()
            st.caption(contexto)
    st.markdown(f"**{_nome_da_fase(fase)}**")
    if fase == GamePhase.INTERROGATION_ANSWERS and pergunta_interrogatorio:
        st.caption(f"Pergunta escolhida: {pergunta_interrogatorio}")


with aba_raio_x:
    st.markdown("Lado esquerdo: **o que a turma viu**. Lado direito: **o que o agente realmente planejava**.")
    falas_do_sabotador = [m for m in mensagens if m.is_impostor_msg]
    if not falas_do_sabotador:
        st.info("O sabotador não chegou a falar nesta partida.")
    for msg in falas_do_sabotador:
        _renderizar_cabecalho_fase(msg.phase)
        publica, privada = st.columns(2, gap="large")
        with publica:
            st.markdown(speech_bubble_html(msg.role_id, msg.fala_publica, msg.covering_role_id), unsafe_allow_html=True)
        with privada:
            st.markdown(thought_card_html(msg.pensamento_privado), unsafe_allow_html=True)

    with st.expander("Ver pensamentos privados dos agentes inocentes"):
        inocentes = [m for m in mensagens if not m.is_impostor_msg and m.role_id != RoleId.CHEFE]
        if not inocentes:
            st.write("Sem falas de agentes inocentes.")
        fase_anterior = None
        for msg in inocentes:
            if msg.phase != fase_anterior:
                _renderizar_cabecalho_fase(msg.phase)
                fase_anterior = msg.phase
            publica, privada = st.columns(2, gap="large")
            with publica:
                st.markdown(speech_bubble_html(msg.role_id, msg.fala_publica, msg.covering_role_id), unsafe_allow_html=True)
            with privada:
                st.markdown(thought_card_html(msg.pensamento_privado), unsafe_allow_html=True)

# ----------------------------- aba 3: votos e observabilidade -----------------------------

with aba_votos:
    st.markdown("#### 🗳️ Apuração dos votos")
    if resumo_1:
        st.plotly_chart(_grafico_votos(resumo_1, "1ª votação de demissão"), width="stretch")
    else:
        st.info("A 1ª votação não foi apurada.")
    if resumo_2:
        st.plotly_chart(_grafico_votos(resumo_2, "Votação final"), width="stretch")
    else:
        st.info("A votação final não aconteceu nesta partida.")

    st.markdown("#### ⚙️ Observabilidade do sistema multiagente (Meta-MLOps)")
    resumo = resumir_metricas(metricas)
    if resumo["somente_replay"]:
        st.info("Partida em Modo Replay Offline: não houve chamadas reais às APIs (latência e tokens zerados).")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Latência Média (ms)", resumo["latencia_media_ms"])
    c2.metric("Tokens Totais (Prompt + Completion)", resumo["tokens_total"])
    c3.metric("Fallbacks Acionados (Groq → Gemini)", resumo["fallbacks"])
    c4.metric("Reparos de JSON", resumo["reparos_json"])

    if resumo["por_chave"]:
        st.markdown("**Distribuição de chamadas por chave**")
        distribuicao = go.Figure(
            go.Bar(x=list(resumo["por_chave"].keys()), y=list(resumo["por_chave"].values()), text=list(resumo["por_chave"].values()))
        )
        distribuicao.update_layout(yaxis=dict(title="Chamadas", dtick=1, rangemode="tozero"), height=300)
        st.plotly_chart(distribuicao, width="stretch")

# ----------------------------- rodapé -----------------------------

st.divider()
confirmar = st.checkbox("Confirmar nova partida", key="confirmar_nova_partida")
if st.button("🔄 Nova Partida (Voltar para /INICIO)", disabled=not confirmar):
    store.reset_game()
    for chave in ("baloes_versao", "erro_geracao", "auto_avancar", "auto_ultimo"):
        st.session_state.pop(chave, None)
    st.switch_page(VIEW_INICIO)

# Fanfarra (vitória) ou "womp womp" (derrota) ao chegar aqui, mais a música de fim de jogo.
tocar(GamePhase.AUDIT, visiveis=store.visible_messages_count, vencedor=vencedor)
