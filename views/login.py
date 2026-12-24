"""Tela de entrada: criar conta (primeira vez) ou entrar com e-mail e senha."""
from __future__ import annotations

import time

import streamlit as st

from core.modelos import Perfil
from data import modo_demonstracao, obter_repositorio
from services import onboarding
from services.autenticacao import (CODIGO_VALIDADE_MIN, SENHA_MINIMA, ErroConta, cadastrar, entrar,
                                   enviar_codigo, redefinir_com_codigo)
from ui.componentes import e, grade, html, largura_ampla, painel_marca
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
        manter = st.checkbox("Continuar conectado neste aparelho", value=True, key="manter_entrar",
                             help="Não pede a senha de novo por 30 dias. Desmarque em computador de outra pessoa.")
        if st.form_submit_button("Entrar", type="primary", width="stretch", icon=":material/login:"):
            _esperar_apos_erros()
            try:
                iniciar_sessao(entrar(repo, email, senha), lembrar=manter)
            except ErroConta as erro:
                st.session_state["_erros_login"] = st.session_state.get("_erros_login", 0) + 1
                st.error(str(erro))
            else:
                st.session_state.pop("_erros_login", None)
                st.rerun()
    st.caption("Primeira vez aqui? Toque em **Criar conta**, lá em cima.")
    st.button("Esqueci minha senha", type="tertiary", width="stretch", key="esqueci",
              on_click=st.session_state.__setitem__, args=("_recuperar", "pedir"))


def _recuperar(repo) -> None:
    etapa = st.session_state.get("_recuperar", "pedir")
    st.subheader("Criar uma senha nova")
    if etapa == "pedir":
        st.write("Vamos mandar um código de 6 números para o **Telegram** conectado à sua conta.")
        with st.form("form_pedir_codigo", border=False):
            email = st.text_input("E-mail da conta", autocomplete="email", placeholder="nome@gmail.com")
            if st.form_submit_button("Enviar código pelo Telegram", type="primary", width="stretch",
                                     icon=":material/send:"):
                _esperar_apos_erros()
                enviar_codigo(repo, email)
                st.session_state.update(_recuperar="codigo", _rec_email=email.strip(),
                                        _erros_login=st.session_state.get("_erros_login", 0) + 1)
                st.rerun()
        st.button("Já tenho um código", width="stretch", key="rec_tenho",
                  on_click=st.session_state.__setitem__, args=("_recuperar", "codigo"))
        st.caption("Não tem Telegram conectado? Peça ao responsável pelo app um código de recuperação.")
    else:
        if st.session_state.get("_rec_email"):
            st.info(f"Se este e-mail tiver Telegram conectado, o código chega lá em instantes. "
                    f"Ele vale {CODIGO_VALIDADE_MIN} minutos.")
        with st.form("form_nova_senha", border=False):
            email = st.text_input("E-mail da conta", value=st.session_state.get("_rec_email", ""), autocomplete="email")
            codigo = st.text_input("Código de 6 números", max_chars=6, placeholder="000000")
            nova = st.text_input(f"Senha nova (mínimo {SENHA_MINIMA} caracteres)", type="password",
                                 autocomplete="new-password")
            confirmacao = st.text_input("Repita a senha nova", type="password", autocomplete="new-password")
            if st.form_submit_button("Salvar senha nova", type="primary", width="stretch", icon=":material/key:"):
                _esperar_apos_erros()
                try:
                    usuario = redefinir_com_codigo(repo, email, codigo, nova, confirmacao)
                except ErroConta as erro:
                    st.session_state["_erros_login"] = st.session_state.get("_erros_login", 0) + 1
                    st.error(str(erro))
                else:
                    for k in ("_recuperar", "_rec_email", "_erros_login"):
                        st.session_state.pop(k, None)
                    iniciar_sessao(usuario, lembrar=True)
                    st.session_state["_aviso"] = "Senha nova salva. Você já entrou no app."
                    st.rerun()
    st.button("Voltar para Entrar", type="tertiary", width="stretch", key="rec_voltar",
              on_click=lambda: [st.session_state.pop(k, None) for k in ("_recuperar", "_rec_email")])


def _form_criar(repo) -> None:
    with st.form("form_criar", border=False):
        email = st.text_input("E-mail", autocomplete="email", placeholder="nome@gmail.com")
        senha = st.text_input(f"Crie uma senha (mínimo {SENHA_MINIMA} caracteres)", type="password",
                              autocomplete="new-password")
        confirmacao = st.text_input("Repita a senha", type="password", autocomplete="new-password")
        manter = st.checkbox("Continuar conectado neste aparelho", value=True, key="manter_criar",
                             help="Não pede a senha de novo por 30 dias. Desmarque em computador de outra pessoa.")
        if st.form_submit_button("Criar conta", type="primary", width="stretch", icon=":material/person_add:"):
            try:
                nova = cadastrar(repo, email, senha, confirmacao)
                onboarding.iniciar(repo, str(nova["id"]))     # a configuração guiada começa junto com a conta
                iniciar_sessao(nova, lembrar=manter)
            except ErroConta as erro:
                st.error(str(erro))
            else:
                st.session_state["_aviso"] = "Conta criada! Guarde seu e-mail e senha para entrar da próxima vez."
                st.rerun()
    st.caption("Anote sua senha em um lugar seguro: você vai usá-la sempre que entrar.")


_BENEFICIOS = [("sino", "Lembra a hora de cada remédio, no app e no Telegram."),
               ("capsula", "Conta as caixas e avisa antes de acabar."),
               ("coracao", "Família e cuidadores acompanham pelo celular deles, com a sua permissão.")]


def render() -> None:
    aplicar_estilo(Perfil())
    largura_ampla()
    with grade("login"):
        painel, area = st.columns([1, 1], gap="large", vertical_alignment="center")
    with painel:
        painel_marca("Seus remédios na hora certa", "Organize doses, caixas e quem cuida junto com você.",
                     _BENEFICIOS, "Só vê seus dados quem você convidar. Você pode tirar o acesso quando quiser.")
    with area:
        _area_entrada()


def _area_entrada() -> None:
    try:
        repo = obter_repositorio()
    except Exception:
        st.error("Não consegui acessar o banco de dados. Confira os Secrets do app.")
        st.stop()

    if st.session_state.get("_convite"):
        st.info("Você recebeu um convite para acompanhar os remédios de alguém. "
                "Entre ou crie a sua conta para aceitar.", icon=":material/group_add:")

    if st.session_state.get("_recuperar"):
        with st.container(key="card_login"):
            try:
                _recuperar(repo)
            except Exception as erro:  # colunas novas ainda não criadas no banco
                st.error("Não consegui falar com o banco de dados. Confira se o arquivo database/07_senha.sql "
                         "foi executado no Supabase.")
                st.caption(type(erro).__name__)
        return

    with st.container(key="card_login"):
        modo = st.segmented_control("O que você quer fazer?", list(_MODOS), format_func=_MODOS.get,
                                    default="entrar", key="modo_login", width="stretch",
                                    label_visibility="collapsed") or "entrar"
        titulo, texto = (("Entrar na sua conta", "Use o e-mail e a senha que você cadastrou.") if modo == "entrar"
                         else ("Criar sua conta", "São só e-mail e senha. Depois, a gente configura o app com você."))
        html(f'<div class="dc dc-login-tt"><h2>{e(titulo)}</h2><p>{e(texto)}</p></div>')
        try:
            (_form_entrar if modo == "entrar" else _form_criar)(repo)
        except Exception as erro:  # tabela de contas ainda não criada, banco fora do ar...
            st.error("Não consegui falar com o banco de dados. Confira se o arquivo database/04_contas.sql "
                     "foi executado no Supabase.")
            st.caption(type(erro).__name__)

    if modo_demonstracao():
        st.warning("Modo demonstração: as contas e os dados somem ao fechar a página.")
