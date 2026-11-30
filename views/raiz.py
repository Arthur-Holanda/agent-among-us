"""Página raiz (URL '/'): só redireciona para /INICIO.

O Streamlit reserva a página padrão para '/', então a Tela 1 não responderia em /INICIO
(apareceria "Page not found"). Com esta página como padrão, /INICIO funciona como as demais rotas.
"""

import streamlit as st

st.switch_page("views/tela_1_inicio.py")
