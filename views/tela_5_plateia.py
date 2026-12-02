"""Tela 5 (rota /Plateia): tela única e reativa do celular do aluno.

Regras: zero chamadas de LLM aqui (só leitura de estado e registro de voto) e nada que
revele o sabotador ou o conteúdo das sabotagens antes da fase de Auditoria.
"""

import streamlit as st

from core.models import SUSPECT_ROLES, GamePhase
from core.prompts import get_scenario_by_id, load_scenarios
from core.store import get_store
from ui.audience import VIEW_CADASTRO, current_player_id
from ui.styles import (
    ROLE_META,
    agent_card_html,
    inject_mobile_css,
    result_card_html,
    role_profile_card_html,
    safe_username_html,
    scenario_card_html,
)
from ui.timers import get_voting_timer_seconds, remaining_seconds, timer_banner_html

store = get_store()
inject_mobile_css()

# ----------------------------- identificação do jogador -----------------------------

pid = current_player_id(store)
if pid is None:
    # Sala resetada ou sem cadastro: volta para o /Cadastro.
    st.session_state.pop("player_id", None)
    st.switch_page(VIEW_CADASTRO)
st.session_state["player_id"] = pid
if st.query_params.get("pid") != pid:
    st.query_params["pid"] = pid  # mantém o login após F5 (a navegação limpa a URL)

with store.lock:
    jogador = store.players[pid]
    fase = store.phase
    versao = store.state_version
    scenario_id = store.scenario_id
    vivos = list(store.alive_roles)
    demitidos = list(store.fired_roles)
    vencedor = store.winner
    impostor = store.impostor_role
    resultado_1 = store.vote_1_outcome

if fase == GamePhase.START:
    st.switch_page(VIEW_CADASTRO)

nome_html = safe_username_html(jogador.username)
st.session_state["last_seen_version"] = (fase, versao)


@st.cache_data(show_spinner=False)
def _cenarios() -> list[dict]:
    return load_scenarios()


@st.fragment(run_every="2s")
def _sincronizar() -> None:
    """Só dispara um rerun completo quando a fase ou a versão do estado realmente mudou."""
    with store.lock:
        atual = (store.phase, store.state_version)
    if atual != st.session_state.get("last_seen_version"):
        st.rerun(scope="app")


@st.fragment(run_every="2s")
def _timer_votacao_plateia(fase_esperada: GamePhase) -> None:
    """Exibe a contagem regressiva sincronizada da votação no celular (somente leitura)."""
    with store.lock:
        if store.phase != fase_esperada:
            return
        inicio = store.phase_started_at
    limite = get_voting_timer_seconds()
    restante = remaining_seconds(inicio, limite)
    if restante is not None:
        st.markdown(
            timer_banner_html("Tempo para votar", restante, limite),
            unsafe_allow_html=True,
        )


def _votar(urna: str, escolha: str) -> None:
    if not store.cast_vote(urna, pid, escolha):
        st.session_state["aviso_voto"] = "Seu voto não foi registrado (a votação mudou ou você já votou)."
    st.rerun()


def _cabecalho(texto: str) -> None:
    st.markdown(f"## {texto}")


def _ja_votou(urna: str) -> bool:
    if store.has_voted(urna, pid):
        st.success("✅ Voto registrado! Aguardando encerramento...")
        return True
    return False


# ----------------------------- conteúdo por fase -----------------------------

if aviso := st.session_state.pop("aviso_voto", None):
    st.warning(aviso)

if fase == GamePhase.LOBBY:
    st.markdown(f"## 👋 Olá, {nome_html}!")
    st.info("Olhe para o telão e aguarde o apresentador iniciar.")
    st.markdown("### 🃏 Conheça os 4 agentes")
    for role in SUSPECT_ROLES:
        st.markdown(role_profile_card_html(role), unsafe_allow_html=True)

elif fase == GamePhase.VOTING_SCENARIO:
    _cabecalho("🗳️ Vote no cenário")
    _timer_votacao_plateia(GamePhase.VOTING_SCENARIO)
    if not _ja_votou("scenario"):
        for cenario in _cenarios():
            if st.button(cenario["titulo"], key=f"voto_cenario_{cenario['id']}", width="stretch"):
                _votar("scenario", cenario["id"])
            st.caption(cenario["resumo_curto"])

elif fase in (
    GamePhase.PHASE1_R1,
    GamePhase.PHASE1_R2,
    GamePhase.INTERROGATION_ANSWERS,
    GamePhase.PHASE2_CRISIS,
):
    _cabecalho("👀 Olhe para o telão!")
    if scenario_id:
        st.markdown(
            scenario_card_html("Cenário em andamento", get_scenario_by_id(scenario_id)["resumo_curto"]),
            unsafe_allow_html=True,
        )
    for role in SUSPECT_ROLES:
        st.markdown(role_profile_card_html(role, fired=role in demitidos), unsafe_allow_html=True)

elif fase == GamePhase.INTERROGATION_VOTE:
    _cabecalho("🎤 O que perguntar aos agentes?")
    _timer_votacao_plateia(GamePhase.INTERROGATION_VOTE)
    if not _ja_votou("interrogation") and scenario_id:
        for numero, pergunta in enumerate(get_scenario_by_id(scenario_id)["perguntas_interrogatorio"], start=1):
            if st.button(f"{numero}. {pergunta}", key=f"voto_pergunta_{numero}", width="stretch"):
                _votar("interrogation", pergunta)

elif fase in (GamePhase.VOTE_1, GamePhase.VOTE_2):
    urna = "vote_1" if fase == GamePhase.VOTE_1 else "vote_2"
    _cabecalho("🔨 Quem deve ser demitido?" if fase == GamePhase.VOTE_1 else "🔨 Votação final")
    if fase == GamePhase.VOTE_2:
        st.warning("⚠️ Atenção: empate na rodada final = Sabotador escapa!")
    _timer_votacao_plateia(fase)
    if not _ja_votou(urna):
        for role in vivos:  # só agentes vivos; a Diretoria nunca aparece na votação
            st.markdown(role_profile_card_html(role), unsafe_allow_html=True)
            if st.button(f"Demitir {ROLE_META[role]['cargo']}", key=f"voto_{urna}_{role.value}", width="stretch"):
                _votar(urna, role.value)

elif fase == GamePhase.VOTE_1_RESULT:
    if resultado_1 == "FIRED_INNOCENT" and demitidos:
        st.markdown(
            result_card_html("DEMITIDO", f"{ROLE_META[demitidos[-1]]['cargo']} — era INOCENTE!"),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            result_card_html("EMPATE", "Ninguém foi demitido. Prepare-se para a crise!", cor="#F9A825"),
            unsafe_allow_html=True,
        )

elif fase == GamePhase.AUDIT:
    if vencedor == "TURMA":
        st.success("🎉 VITÓRIA DA TURMA!")
    else:
        st.error("💥 SISTEMA SABOTADO!")
    if impostor is not None and scenario_id:
        sabotagem = get_scenario_by_id(scenario_id)["sabotagens"][impostor.value]
        st.markdown(agent_card_html(impostor, "Era o sabotador!"), unsafe_allow_html=True)
        st.markdown(
            scenario_card_html("Controle violado", sabotagem["controle_violado"]),
            unsafe_allow_html=True,
        )

_sincronizar()
