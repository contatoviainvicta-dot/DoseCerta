"""Administração da plataforma (arquivo database/32_plataforma.sql).

Aparece só para quem está na tabela administradores_plataforma (gravada pelo SQL Editor do Supabase).
O banco confere de novo em cada função: esta tela só mostra o que a pessoa já pode fazer.
Não mostra pacientes nem dados de saúde, só nomes e quantidades.
"""
from __future__ import annotations

import streamlit as st

from data import obter_repositorio
from services import organizacoes as org
from services import plataforma
from services.autenticacao import ErroConta
from ui.componentes import chip, e, html, secao, titulo_tela
from ui.sessao import trocar_conta, usuario_atual


def _eu() -> str:
    return (usuario_atual() or {}).get("id", "")


def _fazer(acao, ok: str) -> None:
    try:
        acao()
    except ErroConta as erro:
        st.session_state["_aviso_erro"] = str(erro)
        return
    st.session_state["_aviso"] = ok


def _abrir() -> None:
    trocar_conta(_eu())
    st.session_state["aba"] = "plataforma"
    st.query_params["aba"] = "plataforma"


def _voltar() -> None:
    st.session_state["aba"] = "rede"
    st.query_params["aba"] = "rede"


def cartao() -> None:
    """Na tela Rede (conta própria): botão para a administração da plataforma, só para quem é."""
    if not plataforma.eh_admin(obter_repositorio(), _eu()):
        return
    with st.container(key="card_plataforma"):
        st.subheader("Administração do Dose Certa")
        st.caption("Autorize quem pode criar instituições e confira as instituições cadastradas.")
        st.button("Abrir administração", type="primary", width="stretch", icon=":material/admin_panel_settings:",
                  key="abrir_plataforma", on_click=_abrir)


def _conceder() -> None:
    email = st.session_state.get("plat_email", "")
    novo = {}

    def acao():
        novo.update(plataforma.conceder(obter_repositorio(), _eu(), email))
    _fazer(acao, "Pronto: a pessoa já pode criar instituições.")


def _autorizados(base, eu: str) -> None:
    secao("Quem pode criar instituições")
    lista = plataforma.autorizados(base, eu)
    if not lista:
        st.caption("Ninguém além de você, por enquanto.")
    for p in lista:
        uid = str(p["usuario_id"])
        with st.container(key=f"plat_aut_{uid[:8]}"):
            html(f'<div class="dc dc-row"><div><b>{e(p.get("nome") or p.get("email"))}</b><br>'
                 f'<span class="dc-mu" style="font-size:.9rem">{e(p.get("email"))}</span></div></div>')
            with st.popover("Retirar autorização", width="stretch", icon=":material/block:"):
                st.write("A pessoa deixa de poder criar instituições novas. As que ela já administra continuam.")
                st.button("Confirmar", type="primary", width="stretch", key=f"plat_rev_{uid[:8]}",
                          on_click=lambda u=uid: _fazer(lambda: plataforma.revogar(obter_repositorio(), _eu(), u),
                                                        "Autorização retirada."))
    with st.form("form_plat_conceder", border=False, clear_on_submit=True):
        st.text_input("E-mail da conta", key="plat_email", max_chars=200, placeholder="nome@exemplo.com")
        st.caption("A pessoa precisa já ter criado a conta no Dose Certa.")
        st.form_submit_button("Autorizar a criar instituições", type="primary", width="stretch", on_click=_conceder)


def _instituicao(o: dict) -> None:
    oid, nome = str(o["id"]), o["nome"]
    marcas = [chip(org.TIPOS.get(o.get("tipo"), "Outro"))]
    marcas.append(chip("Ativa", "ok") if o.get("ativa") else chip("Desativada", "bad"))
    if o.get("sem_autorizacao") and not o.get("revisada"):
        marcas.append(chip("Criada sem autorização", "wa"))
    admins = ", ".join(o.get("administradores") or []) or "nenhum"
    with st.container(key=f"plat_org_{oid[:8]}"):
        html(f'<div class="dc"><b>{e(nome)}</b><p class="dc" style="margin:.3rem 0">{" ".join(marcas)}</p>'
             f'<span class="dc-mu" style="font-size:.9rem">Criada por {e(o.get("criado_por") or "conta apagada")} · '
             f'Administração: {e(admins)} · {int(o.get("membros") or 0)} membro(s) · '
             f'{int(o.get("pacientes") or 0)} paciente(s) vinculado(s)</span></div>')
        with st.container(horizontal=True):
            if o.get("sem_autorizacao") and not o.get("revisada"):
                st.button("Marcar como conferida", width="stretch", key=f"plat_ok_{oid[:8]}",
                          icon=":material/task_alt:",
                          on_click=lambda: _fazer(lambda: plataforma.revisar(obter_repositorio(), _eu(), oid),
                                                  f"{nome} marcada como conferida."))
            if o.get("ativa"):
                with st.popover("Desativar", width="stretch", icon=":material/pause_circle:"):
                    st.write(f"A equipe da **{nome}** perde na hora o acesso aos pacientes, o painel e os "
                             "códigos param de funcionar. Nada é apagado e dá para reativar depois.")
                    st.button("Confirmar", type="primary", width="stretch", key=f"plat_des_{oid[:8]}",
                              on_click=lambda: _fazer(lambda: plataforma.ativar(obter_repositorio(), _eu(), oid, False),
                                                      f"{nome} desativada."))
            else:
                st.button("Reativar", width="stretch", key=f"plat_ati_{oid[:8]}", icon=":material/play_circle:",
                          on_click=lambda: _fazer(lambda: plataforma.ativar(obter_repositorio(), _eu(), oid, True),
                                                  f"{nome} reativada."))


def render() -> None:
    base, eu = obter_repositorio(), _eu()
    st.button("Voltar", type="tertiary", icon=":material/arrow_back:", key="plat_voltar", on_click=_voltar)
    titulo_tela("Administração do Dose Certa", "Autorizações e instituições. Sem dados de saúde.")
    if not plataforma.eh_admin(base, eu):
        st.info("Esta área é só da administração do Dose Certa.")
        return
    try:
        _autorizados(base, eu)
        lista = plataforma.instituicoes(base, eu)
    except ErroConta as erro:
        st.error(str(erro))
        return
    pendentes = sum(1 for o in lista if o.get("sem_autorizacao") and not o.get("revisada"))
    secao("Instituições", f"{len(lista)} no total" + (f" · {pendentes} para conferir" if pendentes else ""))
    if not lista:
        st.caption("Nenhuma instituição cadastrada.")
    for o in sorted(lista, key=lambda o: not (o.get("sem_autorizacao") and not o.get("revisada"))):  # conferir 1º
        _instituicao(o)
