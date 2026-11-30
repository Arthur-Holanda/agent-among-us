"""Ponto de entrada e roteador do Among Us dos Agentes (6 telas, menu lateral oculto)."""

import streamlit as st

from ui.styles import inject_global_css

st.set_page_config(
    page_title="Among Us dos Agentes",
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_global_css()

paginas = [
    st.Page("views/raiz.py", title="Raiz", default=True),  # '/' redireciona para /INICIO
    st.Page("views/tela_1_inicio.py", title="Início", url_path="INICIO"),
    st.Page("views/tela_2_lobby.py", title="Lobby", url_path="Lobby"),
    st.Page("views/tela_3_cadastro.py", title="Cadastro", url_path="Cadastro"),
    st.Page("views/tela_4_jogo.py", title="Jogo", url_path="Jogo"),
    st.Page("views/tela_5_plateia.py", title="Plateia", url_path="Plateia"),
    st.Page("views/tela_6_auditoria.py", title="Auditoria", url_path="Auditoria"),
]

st.navigation(paginas, position="hidden").run()
