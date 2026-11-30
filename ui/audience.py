"""Helpers das telas do celular da plateia (Telas 3 e 5).

Nada aqui chama LLM: a plateia só lê o estado e registra voto.
"""

from __future__ import annotations

from typing import Optional

import streamlit as st

from core.store import GameStore

VIEW_CADASTRO = "views/tela_3_cadastro.py"
VIEW_PLATEIA = "views/tela_5_plateia.py"


def current_player_id(store: GameStore) -> Optional[str]:
    """`player_id` válido desta sessão: vem do `st.session_state` ou do `?pid=` da URL (após F5)."""
    candidatos = (st.session_state.get("player_id"), st.query_params.get("pid"))
    with store.lock:
        for candidato in candidatos:
            if candidato and candidato in store.players:
                return candidato
    return None
