"""Quem está logado nesta aba do navegador e o "continuar conectado" (cookie)."""
from __future__ import annotations

import json

import streamlit as st

from data import obter_repositorio
from services import autenticacao

_CHAVE = "_usuario"
_TOKEN = "_token"
_MANTER = {"_dosecerta_memoria"}  # no modo demonstração, as contas ficam na memória da aba
COOKIE = "dosecerta_sessao"


def usuario_atual() -> dict | None:
    return st.session_state.get(_CHAVE)


def token_atual() -> str | None:
    return st.session_state.get(_TOKEN)


def iniciar_sessao(usuario: dict, lembrar: bool = False) -> None:
    st.session_state[_CHAVE] = usuario
    st.session_state.pop("_saiu", None)
    if not lembrar:
        return
    try:
        token = autenticacao.lembrar(obter_repositorio(), usuario["id"])
    except Exception:  # arquivo database/08_sessoes.sql ainda não rodado: entra sem lembrar
        return
    st.session_state[_TOKEN] = token
    st.session_state["_cookie_gravar"] = token


def restaurar_sessao() -> dict | None:
    """Ao abrir o app: se o aparelho tem uma lembrança de login válida, já entra."""
    if st.session_state.get("_saiu") or st.session_state.get("_restauro_tentado"):
        return None
    st.session_state["_restauro_tentado"] = True
    token = st.context.cookies.get(COOKIE)
    if not token:
        return None
    try:
        usuario = autenticacao.restaurar(obter_repositorio(), token)
    except Exception:
        return None
    if usuario:
        st.session_state[_CHAVE] = usuario
        st.session_state[_TOKEN] = token
    else:
        st.session_state["_cookie_apagar"] = True
    return usuario


def sair() -> None:
    """Esquece a conta, a lembrança deste aparelho e tudo que a tela guardou."""
    try:
        autenticacao.esquecer(obter_repositorio(), token_atual())
    except Exception:
        pass
    for chave in list(st.session_state.keys()):
        if chave not in _MANTER:
            del st.session_state[chave]
    st.query_params.clear()
    st.session_state["_saiu"] = True
    st.session_state["_cookie_apagar"] = True


def aplicar_cookie() -> None:
    """Grava ou apaga o cookie no navegador (precisa rodar depois do login/saída)."""
    if token := st.session_state.pop("_cookie_gravar", None):
        valor = f"{COOKIE}={token}; Max-Age={autenticacao.SESSAO_DIAS * 86400}"
    elif st.session_state.pop("_cookie_apagar", None):
        valor = f"{COOKIE}=; Max-Age=0"
    else:
        return
    st.html(f"<script>document.cookie = {json.dumps(valor + '; Path=/; SameSite=Lax')} + "
            f"(location.protocol === 'https:' ? '; Secure' : '');</script>", unsafe_allow_javascript=True)
