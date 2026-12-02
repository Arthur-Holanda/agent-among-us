"""Tela 4 (rota /Jogo): Telão com rodadas, Quadro de Decisões e votações.

Só o Host usa esta tela. Nada aqui usa `time.sleep`: o ritmo das falas é controlado pelo
botão "Próxima Fala" (ou pelo auto-avanço opcional via `@st.fragment(run_every="6s")`).
"""

import time

import streamlit as st

from core.llm_client import LLMUnavailableError
from core.models import SUSPECT_ROLES, GamePhase, RoleId
from core.orchestrator import generate_round
from core.prompts import get_scenario_by_id
from core.store import get_store
from ui.audio import controles_de_som, tocar
from ui.host import VIEW_INICIO, VIEW_JOGO, get_llm_client, host_view_for_store, require_host_auth
from ui.styles import (
    ROLE_META,
    agent_card_html,
    chief_banner_html,
    etapa_da_fase,
    phase_stepper_html,
    result_card_html,
    role_profile_card_html,
    scenario_card_html,
    scenario_pill_html,
    speech_bubble_html,
)
from ui.timers import (
    get_reading_timer_seconds,
    get_voting_timer_seconds,
    remaining_seconds,
    timer_banner_html,
)

require_host_auth()

store = get_store()

# Fora do Telão (ex.: Host recarregou no Lobby) ou fim de jogo -> vai para a tela certa.
destino = host_view_for_store(store)
if destino != VIEW_JOGO:
    st.switch_page(destino)

with store.lock:
    fase = store.phase
    mensagens = list(store.messages)
    visiveis = store.visible_messages_count
    vivos = list(store.alive_roles)
    demitidos = list(store.fired_roles)
    cobertura = dict(store.covering_map)
    quadro = dict(store.decision_board)
    pergunta_vencedora = store.selected_question
    resultado_1 = store.vote_1_outcome
    modo_replay = store.replay_mode
    scenario_id = store.scenario_id
    inicio_fase = store.phase_started_at
    inicio_leitura = store.reading_started_at

cenario = get_scenario_by_id(scenario_id)
tempo_leitura = get_reading_timer_seconds()
tempo_votacao = get_voting_timer_seconds()

FASES_DE_FALAS = (
    GamePhase.PHASE1_R1,
    GamePhase.PHASE1_R2,
    GamePhase.INTERROGATION_ANSWERS,
    GamePhase.PHASE2_CRISIS,
)


# ----------------------------- ações do Host -----------------------------

def _gerar(alvo: GamePhase, texto_spinner: str, *, scope: str = "app") -> None:
    """Gera uma rodada (ao vivo ou replay). Em falha, guarda o aviso e mantém o Host na tela."""
    st.session_state.pop("erro_geracao", None)
    try:
        with st.spinner(texto_spinner):
            generate_round(store, get_llm_client(), alvo)
    except LLMUnavailableError:
        st.session_state["erro_geracao"] = "Nenhuma API de LLM respondeu (Groq e Gemini falharam)."
    except Exception as exc:  # noqa: BLE001 - mostra só o tipo do erro, nunca o texto bruto
        st.session_state["erro_geracao"] = f"Falha ao gerar a rodada ({type(exc).__name__})."
    st.rerun(scope=scope)


def _avancar_apos_leitura(fase_atual: GamePhase, *, scope: str = "app") -> None:
    """Executa a transição padrão ao fim do tempo de leitura de uma rodada de falas."""
    if fase_atual == GamePhase.PHASE1_R1:
        _gerar(GamePhase.PHASE1_R2, "Os agentes estão debatendo...", scope=scope)
    elif fase_atual == GamePhase.PHASE1_R2:
        store.set_phase(GamePhase.INTERROGATION_VOTE)
        st.rerun(scope=scope)
    elif fase_atual == GamePhase.INTERROGATION_ANSWERS:
        store.set_phase(GamePhase.VOTE_1)
        st.rerun(scope=scope)
    elif fase_atual == GamePhase.PHASE2_CRISIS:
        store.set_phase(GamePhase.VOTE_2)
        st.rerun(scope=scope)


def _marcar_avanco() -> None:
    st.session_state["auto_ultimo"] = time.time()


@st.fragment(run_every="1s")
def _timer_leitura(fase_atual: GamePhase) -> None:
    """Contagem regressiva de leitura após todas as falas da rodada serem reveladas."""
    with store.lock:
        if store.phase != fase_atual or store.visible_messages_count < len(store.messages):
            return
        inicio = store.reading_started_at
    limite = get_reading_timer_seconds()
    pausado = bool(st.session_state.get("pausar_timers", False))
    restante = remaining_seconds(inicio, limite)
    if restante is None:
        return
    st.markdown(
        timer_banner_html("Tempo de leitura das mensagens", restante, limite, paused=pausado),
        unsafe_allow_html=True,
    )
    if restante == 0 and not pausado:
        _avancar_apos_leitura(fase_atual, scope="app")


@st.fragment(run_every="1s")
def _contador_votos(urna: str, fase_atual: GamePhase) -> None:
    """Total de votos recebidos (parciais ocultas) + temporizador regressivo de encerramento."""
    votos = store.get_vote_count(urna)
    with store.lock:
        total = len(store.players)
        fase_store = store.phase
        inicio = store.phase_started_at
    st.markdown(f"### {votos} / {total} votos recebidos")

    limite = get_voting_timer_seconds()
    pausado = bool(st.session_state.get("pausar_timers", False))
    restante = remaining_seconds(inicio, limite)
    if restante is None:
        return
    st.markdown(
        timer_banner_html("Votação encerra em", restante, limite, paused=pausado),
        unsafe_allow_html=True,
    )
    if restante == 0 and not pausado and fase_store == fase_atual:
        if fase_atual == GamePhase.INTERROGATION_VOTE:
            perguntas = cenario["perguntas_interrogatorio"]
            store.close_interrogation_voting(perguntas)
            _gerar(GamePhase.INTERROGATION_ANSWERS, "Os agentes estão respondendo...", scope="app")
        elif fase_atual == GamePhase.VOTE_1:
            store.close_dismissal_vote(1)
            st.rerun(scope="app")
        elif fase_atual == GamePhase.VOTE_2:
            store.close_dismissal_vote(2)
            st.rerun(scope="app")


@st.fragment(run_every="6s")
def _auto_avanco() -> None:
    """Revela a próxima fala a cada ~6s quando o auto-avanço está ligado."""
    if time.time() - st.session_state.get("auto_ultimo", 0.0) < 5.0:
        return  # evita revelar duas falas seguidas logo após uma recarga da página
    _marcar_avanco()
    if store.reveal_next_message():
        st.rerun(scope="app")


def _render_mensagem(msg) -> None:
    if msg.role_id == RoleId.CHEFE:
        st.markdown(chief_banner_html(msg.fala_publica), unsafe_allow_html=True)
    else:
        st.markdown(
            speech_bubble_html(msg.role_id, msg.fala_publica, msg.covering_role_id),
            unsafe_allow_html=True,
        )


# ----------------------------- barra lateral (emergência) -----------------------------

with st.sidebar:
    st.header("Controles do Host")
    controles_de_som()
    st.divider()
    if modo_replay:
        st.success("📼 Modo Replay Offline ativo")
    elif st.button("📼 Ativar Modo Replay Offline"):
        store.set_replay_mode(True)
        st.rerun()
    st.divider()
    confirmar_reset = st.checkbox("Confirmar reset")
    if st.button("🔄 Resetar Sala / Nova Partida", disabled=not confirmar_reset):
        store.reset_game()
        for chave in ("erro_geracao", "auto_avancar", "auto_ultimo", "pausar_timers"):
            st.session_state.pop(chave, None)
        st.switch_page(VIEW_INICIO)
    st.divider()
    st.checkbox("⏸️ Pausar temporizadores", key="pausar_timers")
    st.caption(f"⏱️ Leitura: {tempo_leitura}s · Votação: {tempo_votacao}s")

# ----------------------------- topo: cenário e etapa -----------------------------

st.markdown(scenario_pill_html(cenario["titulo"]), unsafe_allow_html=True)
st.markdown(phase_stepper_html(etapa_da_fase(fase)), unsafe_allow_html=True)

coluna_principal, coluna_quadro = st.columns([65, 35], gap="large")

# ----------------------------- coluna direita: Quadro de Decisões -----------------------------

with coluna_quadro:
    st.subheader("📋 Quadro de Decisões")
    for role in SUSPECT_ROLES:
        texto = quadro.get(role, "")
        if role in cobertura:
            texto = f"[Cobrindo {ROLE_META[cobertura[role]]['cargo']}] {texto}"
        st.markdown(agent_card_html(role, texto, fired=role in demitidos), unsafe_allow_html=True)
    with st.expander("🃏 Dossiê dos Papéis (Inocente vs. Sabotador)"):
        for role in SUSPECT_ROLES:
            st.markdown(role_profile_card_html(role, fired=role in demitidos), unsafe_allow_html=True)

# ----------------------------- coluna esquerda: feed e votações -----------------------------

with coluna_principal:
    if erro := st.session_state.get("erro_geracao"):
        st.error(f"{erro} Tente de novo ou ative o Modo Replay Offline na barra lateral.")

    if fase in FASES_DE_FALAS:
        da_fase = [m for m in mensagens if m.phase == fase]
        if not da_fase:
            # A rodada não foi gerada (falha anterior): oferece gerar de novo.
            st.warning("As falas desta fase ainda não foram geradas.")
            if st.button("🔁 Gerar agora", type="primary"):
                _gerar(fase, "Gerando as falas...")
        else:
            if fase == GamePhase.INTERROGATION_ANSWERS and pergunta_vencedora:
                st.markdown(
                    scenario_card_html("Pergunta da turma", pergunta_vencedora),
                    unsafe_allow_html=True,
                )

            reveladas = mensagens[:visiveis]
            atuais = [m for m in reveladas if m.phase == fase]
            anteriores = [m for m in reveladas if m.phase != fase]

            if anteriores:
                with st.expander(f"Falas das rodadas anteriores ({len(anteriores)})"):
                    for msg in anteriores:
                        _render_mensagem(msg)

            for msg in atuais:
                _render_mensagem(msg)

            restantes = visiveis < len(mensagens)
            if restantes:
                if not atuais:
                    st.info("Clique em **Próxima Fala** para começar.")
                col_proxima, col_auto = st.columns(2)
                if col_proxima.button("➡️ Próxima Fala", type="primary", width="stretch"):
                    _marcar_avanco()
                    store.reveal_next_message()
                    st.rerun()
                auto = col_auto.toggle("Auto-avançar (6s)", key="auto_avancar", on_change=_marcar_avanco)
                if auto:
                    _auto_avanco()
            elif fase == GamePhase.PHASE1_R1:
                _timer_leitura(fase)
                if st.button("▶️ Gerar Rodada 2 (Debate Cruzado)", type="primary"):
                    _gerar(GamePhase.PHASE1_R2, "Os agentes estão debatendo...")
            elif fase == GamePhase.PHASE1_R2:
                _timer_leitura(fase)
                if st.button("🎤 Abrir Votação de Interrogatório", type="primary"):
                    store.set_phase(GamePhase.INTERROGATION_VOTE)
                    st.rerun()
            elif fase == GamePhase.INTERROGATION_ANSWERS:
                _timer_leitura(fase)
                if st.button("🗳️ Abrir 1ª Votação de Demissão", type="primary"):
                    store.set_phase(GamePhase.VOTE_1)
                    st.rerun()
            elif fase == GamePhase.PHASE2_CRISIS:
                _timer_leitura(fase)
                if st.button("🗳️ Abrir Votação Final", type="primary"):
                    store.set_phase(GamePhase.VOTE_2)
                    st.rerun()

    elif fase == GamePhase.INTERROGATION_VOTE:
        perguntas = cenario["perguntas_interrogatorio"]
        st.subheader("🎤 Interrogatório: o que a turma quer perguntar?")
        for numero, pergunta in enumerate(perguntas, start=1):
            st.markdown(scenario_card_html(f"Pergunta {numero}", pergunta), unsafe_allow_html=True)
        _contador_votos("interrogation", GamePhase.INTERROGATION_VOTE)
        if st.button("✅ Encerrar e Perguntar aos Agentes", type="primary"):
            store.close_interrogation_voting(perguntas)
            _gerar(GamePhase.INTERROGATION_ANSWERS, "Os agentes estão respondendo...")

    elif fase in (GamePhase.VOTE_1, GamePhase.VOTE_2):
        numero_voto = 1 if fase == GamePhase.VOTE_1 else 2
        st.subheader("🗳️ 1ª votação de demissão" if numero_voto == 1 else "🗳️ Votação final")
        st.warning("Empate na 1ª = ninguém sai | Empate na final = sabotador vence")
        colunas = st.columns(2)
        for i, role in enumerate(vivos):
            with colunas[i % 2]:
                st.markdown(agent_card_html(role, quadro.get(role, "")), unsafe_allow_html=True)
        _contador_votos(f"vote_{numero_voto}", fase)
        if st.button("🔨 Encerrar Votação e Revelar Resultado", type="primary"):
            store.close_dismissal_vote(numero_voto)
            st.rerun()

    elif fase == GamePhase.VOTE_1_RESULT:
        if resultado_1 == "FIRED_INNOCENT" and demitidos:
            demitido = demitidos[-1]
            cargo = ROLE_META[demitido]["cargo"]
            extra = ""
            for quem_cobre, coberto in cobertura.items():
                if coberto == demitido:
                    extra = f"{ROLE_META[quem_cobre]['cargo']} cobrirá a área temporariamente."
            st.markdown(agent_card_html(demitido, "Era INOCENTE.", fired=True), unsafe_allow_html=True)
            st.markdown(
                result_card_html("DEMITIDO", f"{cargo} — era INOCENTE!", extra),
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                result_card_html(
                    "EMPATE",
                    "Ninguém foi demitido. Prepare-se para a crise!",
                    cor="#F9A825",
                ),
                unsafe_allow_html=True,
            )
        if st.button("🚨 Iniciar Rodada de Crise (Fase 2)", type="primary"):
            _gerar(GamePhase.PHASE2_CRISIS, "A Diretoria convocou a rodada de crise...")

# Som (efeitos nas trocas de fase e a cada fala revelada; música da fase). Fica por último para
# só tocar depois de a tela ter sido montada sem redirecionar.
tocar(fase, visiveis=visiveis, resultado_1=resultado_1)
