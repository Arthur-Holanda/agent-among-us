"""Tela 2 (rota /Lobby): QR Code para /Cadastro, inscritos ao vivo e votação de cenário."""

import io

import qrcode
import streamlit as st

from core.llm_client import LLMUnavailableError
from core.models import SUSPECT_ROLES, GamePhase
from core.orchestrator import generate_round
from core.prompts import load_scenarios
from core.store import get_store
from ui.host import (
    VIEW_JOGO,
    VIEW_LOBBY,
    cadastro_url_padrao,
    get_llm_client,
    host_pin_is_weak,
    host_view_for_store,
    require_host_auth,
)
from ui.audio import controles_de_som, tocar
from ui.styles import player_badges_html, role_profile_card_html, scenario_card_html
from ui.timers import (
    get_reading_timer_seconds,
    get_voting_timer_seconds,
    remaining_seconds,
    timer_banner_html,
)

require_host_auth()

store = get_store()

# Se a partida já passou do Lobby (ex.: o Host recarregou a página), vai para a tela certa.
destino = host_view_for_store(store)
if destino != VIEW_LOBBY:
    st.switch_page(destino)


@st.cache_data(show_spinner=False)
def _cenarios() -> list[dict]:
    return load_scenarios()


@st.cache_data(show_spinner=False)
def _qr_png(url: str) -> bytes:
    qr = qrcode.QRCode(box_size=12, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    buffer = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buffer, format="PNG")
    return buffer.getvalue()


@st.fragment(run_every="2s")
def _painel_inscritos() -> None:
    """Contagem e apelidos dos alunos conectados (atualiza sozinho a cada 2s)."""
    with store.lock:
        nomes = [p.username for p in store.players.values()]
    st.metric("Alunos Conectados", len(nomes))
    st.markdown(player_badges_html(nomes), unsafe_allow_html=True)


@st.fragment(run_every="1s")
def _contador_votos() -> None:
    """Total de votos recebidos (parciais ocultas) + temporizador regressivo da votação."""
    votos = store.get_vote_count("scenario")
    with store.lock:
        total = len(store.players)
        fase_atual = store.phase
        inicio = store.phase_started_at
    st.markdown(f"### {votos} / {total} votos recebidos")

    limite = get_voting_timer_seconds()
    pausado = bool(st.session_state.get("pausar_timers", False))
    restante = remaining_seconds(inicio, limite)
    if restante is not None:
        st.markdown(
            timer_banner_html("Votação de cenário encerra em", restante, limite, paused=pausado),
            unsafe_allow_html=True,
        )
        if restante == 0 and not pausado and fase_atual == GamePhase.VOTING_SCENARIO:
            store.close_scenario_voting([c["id"] for c in _cenarios()])
            _gerar_rodada_1(scope="app")


def _gerar_rodada_1(scope: str = "app") -> None:
    """Gera a Rodada 1 (ao vivo ou replay) e vai para o Telão. Em falha, mantém o Host no Lobby."""
    st.session_state.pop("erro_geracao", None)
    try:
        with st.spinner("Diretoria preparando propostas..."):
            generate_round(store, get_llm_client(), GamePhase.PHASE1_R1)
    except LLMUnavailableError:
        st.session_state["erro_geracao"] = "Nenhuma API de LLM respondeu (Groq e Gemini falharam)."
    except Exception as exc:  # noqa: BLE001 - mostra só o tipo do erro, nunca o texto bruto
        st.session_state["erro_geracao"] = f"Falha ao gerar a Rodada 1 ({type(exc).__name__})."
    else:
        st.switch_page(VIEW_JOGO)
    st.rerun(scope=scope)


with st.sidebar:
    st.header("Controles do Host")
    controles_de_som()
    st.divider()
    st.checkbox("⏸️ Pausar temporizadores", key="pausar_timers")
    st.caption(
        f"⏱️ Leitura: {get_reading_timer_seconds()}s · Votação: {get_voting_timer_seconds()}s"
    )

st.title("Lobby")
if host_pin_is_weak():
    st.warning(
        "🔐 O PIN do Host é o padrão ou é curto demais. Antes de abrir a URL pública, defina um "
        "`HOST_PIN` com 6 ou mais caracteres (no `.env` ou em Secrets). Quem descobrir o PIN controla a sala."
    )
if store.replay_mode:
    st.warning("📼 Modo Replay Offline ativo: as falas vêm de uma partida pré-gravada.")

coluna_qr, coluna_jogo = st.columns(2, gap="large")

with coluna_qr:
    st.subheader("Entre pelo celular")
    try:
        cabecalhos = dict(st.context.headers)
    except Exception:  # noqa: BLE001 - fora de uma requisição web (testes)
        cabecalhos = {}
    url = st.text_input(
        "Endereço do cadastro (ajuste se usar túnel ou outro domínio)",
        value=cadastro_url_padrao(cabecalhos),
        key="url_cadastro",
    ).strip()
    if url:
        st.image(_qr_png(url), width=380)
        st.code(url, language=None)

with coluna_jogo:
    fase = store.phase
    _painel_inscritos()

    if fase == GamePhase.LOBBY:
        if st.button("🗳️ Abrir Votação de Cenário", type="primary"):
            store.open_scenario_voting()
            st.rerun()

    elif fase == GamePhase.VOTING_SCENARIO:
        st.subheader("Votação de Cenário")
        for cenario in _cenarios():
            st.markdown(scenario_card_html(cenario["titulo"], cenario["resumo_curto"]), unsafe_allow_html=True)
        _contador_votos()
        if st.button("🚀 Encerrar Votação, Sortear Equipe e Começar!", type="primary"):
            store.close_scenario_voting([c["id"] for c in _cenarios()])
            _gerar_rodada_1()

    elif fase == GamePhase.PHASE1_R1:
        # Votação já encerrada, mas a Rodada 1 não foi gerada: oferece tentar de novo ou usar o replay.
        st.warning("A Rodada 1 ainda não foi gerada.")
        if erro := st.session_state.get("erro_geracao"):
            st.error(erro)
        tentar, replay = st.columns(2)
        if tentar.button("🔁 Tentar de novo (ao vivo)"):
            _gerar_rodada_1()
        if replay.button("📼 Usar Modo Replay Offline"):
            store.set_replay_mode(True)
            _gerar_rodada_1()

st.divider()
st.subheader("🃏 Dossiê dos Agentes (Papéis da Diretoria)")
col_p1, col_p2 = st.columns(2, gap="medium")
for idx, role in enumerate(SUSPECT_ROLES):
    with col_p1 if idx % 2 == 0 else col_p2:
        st.markdown(role_profile_card_html(role), unsafe_allow_html=True)

# Som do Lobby e da votação de cenário (a Rodada 1 é tocada pelo Telão).
tocar(store.phase, visiveis=store.visible_messages_count)
