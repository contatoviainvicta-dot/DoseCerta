"""Quem está logado nesta aba do navegador."""
import streamlit as st

_CHAVE = "_usuario"
_MANTER = {"_dosecerta_memoria"}  # no modo demonstração, as contas ficam na memória da aba


def usuario_atual() -> dict | None:
    return st.session_state.get(_CHAVE)


def iniciar_sessao(usuario: dict) -> None:
    st.session_state[_CHAVE] = usuario


def sair() -> None:
    """Esquece a conta e tudo que a tela guardou dela."""
    for chave in list(st.session_state.keys()):
        if chave not in _MANTER:
            del st.session_state[chave]
    st.query_params.clear()
