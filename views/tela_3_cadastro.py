"""Tela 3 (rota /Cadastro): o aluno entra na sala pelo celular, só com um apelido."""

import streamlit as st

from core.models import GamePhase
from core.store import get_store
from ui.audience import VIEW_PLATEIA, current_player_id
from ui.styles import inject_mobile_css

store = get_store()
inject_mobile_css()

# Já cadastrado nesta sessão ou voltando com ?pid= na URL (F5): segue direto para a Plateia.
pid = current_player_id(store)
if pid:
    st.session_state["player_id"] = pid
    st.switch_page(VIEW_PLATEIA)

st.title("Among Us dos Agentes")

if store.phase == GamePhase.START:
    st.info("⏳ A sala ainda está sendo preparada pelo apresentador. Aguarde alguns segundos...")

    @st.fragment(run_every="3s")
    def _esperar_sala() -> None:
        if store.phase != GamePhase.START:
            st.rerun()

    _esperar_sala()
    st.stop()

with st.form("form_cadastro"):
    apelido = st.text_input("Seu Nome / Apelido:", max_chars=20)
    enviado = st.form_submit_button("Entrar na Sala", type="primary", use_container_width=True)

if enviado:
    jogador = store.register_player(apelido)
    st.session_state["player_id"] = jogador.player_id
    st.query_params["pid"] = jogador.player_id
    st.switch_page(VIEW_PLATEIA)
