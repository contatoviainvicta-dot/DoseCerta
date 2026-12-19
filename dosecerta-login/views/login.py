"""Tela de entrada: criar conta (primeira vez) ou entrar com e-mail e senha."""
from __future__ import annotations

import time

import streamlit as st

from core.modelos import Perfil
from data import modo_demonstracao, obter_repositorio
from services.autenticacao import SENHA_MINIMA, ErroConta, cadastrar, entrar
from ui.componentes import html, svg
from ui.estilo import aplicar_estilo
from ui.sessao import iniciar_sessao

_MODOS = {"entrar": "Entrar", "criar": "Criar conta"}


def _esperar_apos_erros() -> None:
    """Cada erro seguido deixa a próxima tentativa um pouco mais lenta (contra chutes de senha)."""
    erros = st.session_state.get("_erros_login", 0)
    if erros:
        time.sleep(min(erros, 5))


def _form_entrar(repo) -> None:
    with st.form("form_entrar", border=False):
        email = st.text_input("E-mail", autocomplete="email", placeholder="nome@gmail.com")
        senha = st.text_input("Senha", type="password", autocomplete="current-password")
        if st.form_submit_button("Entrar", type="primary", width="stretch", icon=":material/login:"):
            _esperar_apos_erros()
            try:
                iniciar_sessao(entrar(repo, email, senha))
            except ErroConta as erro:
                st.session_state["_erros_login"] = st.session_state.get("_erros_login", 0) + 1
                st.error(str(erro))
            else:
                st.session_state.pop("_erros_login", None)
                st.rerun()
    st.caption("Primeira vez aqui? Toque em **Criar conta**, lá em cima.")


def _form_criar(repo) -> None:
    with st.form("form_criar", border=False):
        email = st.text_input("E-mail", autocomplete="email", placeholder="nome@gmail.com")
        senha = st.text_input(f"Crie uma senha (mínimo {SENHA_MINIMA} caracteres)", type="password",
                              autocomplete="new-password")
        confirmacao = st.text_input("Repita a senha", type="password", autocomplete="new-password")
        if st.form_submit_button("Criar conta", type="primary", width="stretch", icon=":material/person_add:"):
            try:
                iniciar_sessao(cadastrar(repo, email, senha, confirmacao))
            except ErroConta as erro:
                st.error(str(erro))
            else:
                st.session_state["_aviso"] = "Conta criada! Guarde seu e-mail e senha para entrar da próxima vez."
                st.rerun()
    st.caption("Anote sua senha em um lugar seguro: você vai usá-la sempre que entrar.")


def render() -> None:
    aplicar_estilo(Perfil())
    html(f'<div class="dc dc-login"><div class="dc-logo" aria-hidden="true">{svg("pilula", 44, 2.4)}</div>'
         f'<h1>DoseCerta</h1><p>Seus remédios na hora certa</p></div>')

    try:
        repo = obter_repositorio()
    except Exception:
        st.error("Não consegui acessar o banco de dados. Confira os Secrets do app.")
        st.stop()

    with st.container(key="card_login"):
        modo = st.segmented_control("O que você quer fazer?", list(_MODOS), format_func=_MODOS.get,
                                    default="entrar", key="modo_login", width="stretch",
                                    label_visibility="collapsed") or "entrar"
        try:
            (_form_entrar if modo == "entrar" else _form_criar)(repo)
        except Exception as erro:  # tabela de contas ainda não criada, banco fora do ar...
            st.error("Não consegui falar com o banco de dados. Confira se o arquivo database/04_contas.sql "
                     "foi executado no Supabase.")
            st.caption(type(erro).__name__)

    if modo_demonstracao():
        st.warning("Modo demonstração: as contas e os dados somem ao fechar a página.")
