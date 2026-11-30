"""Helpers compartilhados das telas do Host (apresentador).

- `require_host_auth()` deve ser chamado no topo das Telas 2, 4 e 6.
- `get_llm_client()` entrega um único `LLMClient` para todas as sessões (só o Host o usa).
- `host_view_for_store()` diz para qual tela o Host deve ir conforme a fase da partida.
"""

from __future__ import annotations

import hmac
import ipaddress
from typing import Mapping, Optional

import streamlit as st

from core.llm_client import DEFAULT_HOST_PIN, LLMClient, get_host_pin
from core.models import GamePhase
from core.store import GameStore

AUTH_KEY = "is_host_authenticated"

VIEW_INICIO = "views/tela_1_inicio.py"
VIEW_LOBBY = "views/tela_2_lobby.py"
VIEW_JOGO = "views/tela_4_jogo.py"
VIEW_AUDITORIA = "views/tela_6_auditoria.py"


@st.cache_resource
def get_llm_client() -> LLMClient:
    """Instância única do encapsulador de LLM (pool de chaves e round-robin compartilhados)."""
    return LLMClient()


def is_host_authenticated() -> bool:
    return bool(st.session_state.get(AUTH_KEY, False))


def check_host_pin(pin: Optional[str]) -> bool:
    """Compara o PIN digitado com `HOST_PIN` em tempo constante."""
    return hmac.compare_digest((pin or "").encode("utf-8"), get_host_pin().encode("utf-8"))


def host_pin_is_weak() -> bool:
    """True se o PIN do Host é o padrão do projeto ou tem menos de 6 caracteres (fácil de adivinhar)."""
    pin = get_host_pin()
    return pin == DEFAULT_HOST_PIN or len(pin) < 6


def require_host_auth() -> None:
    """Redireciona para /INICIO quem não validou o PIN nesta sessão (ex.: digitou /Jogo na URL)."""
    if not is_host_authenticated():
        st.switch_page(VIEW_INICIO)
        st.stop()


def host_view_for_store(store: GameStore) -> str:
    """Tela do Host que corresponde ao estado atual da partida (usada ao reconectar)."""
    with store.lock:
        fase = store.phase
        sem_falas = not store.messages
    if fase == GamePhase.START:
        return VIEW_INICIO
    if fase in (GamePhase.LOBBY, GamePhase.VOTING_SCENARIO):
        return VIEW_LOBBY
    if fase == GamePhase.PHASE1_R1 and sem_falas:
        return VIEW_LOBBY  # a Rodada 1 ainda não foi gerada: o Lobby oferece tentar de novo
    if fase == GamePhase.AUDIT:
        return VIEW_AUDITORIA
    return VIEW_JOGO


def _is_local_host(host: str) -> bool:
    nome = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    nome = nome.strip("[]").lower()
    if nome in ("localhost", "127.0.0.1", "::1") or nome.endswith((".local", ".localhost")):
        return True
    try:
        return ipaddress.ip_address(nome).is_private
    except ValueError:
        return False


def cadastro_url_padrao(headers: Optional[Mapping[str, str]] = None) -> str:
    """Monta a URL pública de /Cadastro a partir do cabeçalho Host da requisição do telão."""
    headers = headers or {}
    host = (headers.get("Host") or "localhost:8501").strip()
    proto = (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    if proto not in ("http", "https"):
        proto = "http" if _is_local_host(host) else "https"
    return f"{proto}://{host}/Cadastro"
