"""Tela 1 (rota /INICIO): o Host valida o PIN e abre a sala."""

import streamlit as st

from core.models import GamePhase
from core.store import get_store
from ui.host import AUTH_KEY, check_host_pin, host_view_for_store, is_host_authenticated
from ui.styles import hero_html

store = get_store()

st.markdown(hero_html(), unsafe_allow_html=True)
st.markdown(
    "<h1 style='text-align:center;margin-bottom:0'>Among Us dos Agentes</h1>"
    "<p style='text-align:center;font-size:1.2rem;margin-top:4px'>"
    "Seminário de MLOps — Sistemas Multiagente</p>",
    unsafe_allow_html=True,
)


def _entrar() -> None:
    """Marca a sessão como Host, abre o Lobby se a sala ainda não abriu e vai para a tela certa."""
    st.session_state[AUTH_KEY] = True
    with store.lock:
        if store.phase == GamePhase.START:
            store.open_lobby()
    st.switch_page(host_view_for_store(store))


em_andamento = store.phase != GamePhase.START
rotulo = "↩️ Continuar a partida em andamento" if em_andamento else "▶️ Iniciar Sala e Abrir Lobby"

_, centro, _ = st.columns([1, 2, 1])
with centro:
    if em_andamento:
        st.info(f"Já existe uma partida em andamento (fase: {store.phase.value}).")
    if is_host_authenticated():
        if st.button(rotulo, type="primary", use_container_width=True):
            _entrar()
    else:
        with st.form("form_pin"):
            pin = st.text_input("PIN do Apresentador", type="password")
            enviado = st.form_submit_button(rotulo, type="primary", use_container_width=True)
        if enviado:
            if check_host_pin(pin):
                _entrar()
            else:
                st.error("PIN incorreto.")
