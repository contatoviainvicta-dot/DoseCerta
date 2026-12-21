"""Cartão "Conta compartilhada" (tela Rede) e o formulário do código de convite."""
from __future__ import annotations

import streamlit as st

from data import obter_repositorio
from services.autenticacao import ErroConta
from services.compartilhar import (CONVITE_HORAS, ERRO_PROPRIO, aceitar, consultar, gerar_convite, link_convite,
                                   mensagem_whatsapp, nome_exibicao)
from ui.componentes import e, html
from ui.sessao import sair, trocar_conta, usuario_atual


def aceitar_codigo(codigo: str) -> bool:
    """Aceita o convite para a conta logada; mostra o resultado no próximo carregamento."""
    usuario = usuario_atual() or {}
    repo = obter_repositorio()
    try:
        paciente = aceitar(repo, codigo, usuario.get("id", ""))
    except ErroConta as erro:
        st.session_state["_erro_convite"] = str(erro)
        return False
    except Exception:
        st.session_state["_erro_convite"] = ("Não consegui falar com o banco de dados. Confira se o arquivo "
                                             "database/10_compartilhar.sql foi executado no Supabase.")
        return False
    nome = next((nome_exibicao(p) for p in repo.listar_pacientes(usuario["id"]) if str(p["id"]) == paciente), "")
    trocar_conta(paciente)
    st.session_state["aba"] = "hoje"
    st.session_state["_aviso"] = f"Pronto! Agora você acompanha {nome or 'esta pessoa'}."
    return True


def _esquecer_convite() -> None:
    st.session_state.pop("_convite", None)
    st.query_params.pop("convite", None)


def _aceitar_do_cartao(codigo: str) -> None:
    _esquecer_convite()
    if not aceitar_codigo(codigo):
        st.session_state["_aviso_erro"] = st.session_state.pop("_erro_convite", "")


def _outra_conta(codigo: str) -> None:
    sair()
    st.session_state["_convite"] = codigo
    st.query_params["convite"] = codigo


def cartao_convite(codigo: str) -> None:
    """Quem já estava conectado abriu um link de convite: pergunta antes de aceitar."""
    usuario = usuario_atual() or {}
    try:
        info = consultar(obter_repositorio(), codigo)
        acompanha = {str(p["id"]) for p in obter_repositorio().listar_pacientes(usuario.get("id", ""))}
    except Exception:
        info, acompanha = None, set()
    with st.container(key="card_convite"):
        st.subheader("Convite recebido")
        if info and info["paciente_id"] == usuario.get("id"):
            st.write(ERRO_PROPRIO)
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        if info and info["paciente_id"] in acompanha:
            st.write(f"Você já acompanha {info['nome'] or 'esta pessoa'}. Escolha o nome no topo da tela.")
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        if not info or not info["valido"]:
            st.write("Este convite venceu ou já foi usado. Peça um código novo para a pessoa.")
            st.button("Entendi", type="primary", width="stretch", key="conv_ok", on_click=_esquecer_convite)
            return
        quem = info["nome"] or "Uma pessoa"
        st.write(f"**{quem}** convidou você para acompanhar os remédios no DoseCerta.")
        html(f'<p class="dc dc-mu">Você está conectado como <b style="color:var(--ink)">{e(usuario.get("email", ""))}</b>.</p>')
        st.button("Aceitar com esta conta", type="primary", width="stretch", icon=":material/group_add:",
                  key="conv_aceitar", on_click=_aceitar_do_cartao, args=(codigo,))
        st.button("Entrar com outra conta", width="stretch", icon=":material/switch_account:", key="conv_outra",
                  on_click=_outra_conta, args=(codigo,))
        st.button("Agora não", type="tertiary", width="stretch", key="conv_nao", on_click=_esquecer_convite)


def form_codigo(chave: str) -> None:
    if erro := st.session_state.pop("_erro_convite", None):
        st.error(erro)
    with st.form(f"form_codigo_{chave}", border=False, clear_on_submit=True):
        codigo = st.text_input("Código de convite", max_chars=9, placeholder="K7QM-3XPA")
        if st.form_submit_button("Começar a acompanhar", width="stretch", icon=":material/group_add:"):
            aceitar_codigo(codigo)
            st.rerun()


def _pessoa(conta: dict) -> None:
    nome = nome_exibicao(conta)
    extra = f'<br><span class="dc-mu" style="font-size:.9rem">{e(conta["email"])}</span>' if nome != conta["email"] else ""
    html(f'<p class="dc" style="margin:.4rem 0 0"><b>{e(nome)}</b>{extra}</p>')


def _tirar_acesso(paciente_id: str, cuidador_id: str, aviso: str) -> None:
    quem = (usuario_atual() or {}).get("id")
    if not quem or quem not in (paciente_id, cuidador_id):   # só o paciente ou o próprio cuidador
        st.session_state["_aviso_erro"] = "Operação não permitida."
        return
    repo = obter_repositorio()
    try:
        repo.revogar_vinculo(paciente_id, cuidador_id, quem)   # guarda quem tirou (histórico)
    except Exception:  # arquivo database/21_central.sql ainda não rodado
        pass
    repo.remover_acesso(paciente_id, cuidador_id)
    st.session_state["_aviso"] = aviso


def render(ativa: dict) -> None:
    usuario = usuario_atual() or {}
    repo = obter_repositorio()
    with st.container(key="card_compartilhar"):
        st.subheader("Conta compartilhada")
        try:
            if ativa.get("propria"):
                _meus_cuidadores(repo, usuario)
                st.divider()
            _quem_acompanho(repo, usuario)
        except Exception as erro:  # tabelas novas ainda não criadas
            st.caption("Ainda não configurado: rode o arquivo database/10_compartilhar.sql no Supabase.")
            st.caption(type(erro).__name__)


def _meus_cuidadores(repo, usuario: dict) -> None:
    cuidadores = repo.listar_cuidadores(usuario["id"])
    if cuidadores:
        st.markdown("**Quem acompanha você**")
        for c in cuidadores:
            _pessoa(c)
            with st.popover("Tirar acesso", width="stretch", icon=":material/person_remove:"):
                st.write(f"{nome_exibicao(c)} não vai mais ver nem marcar os seus remédios.")
                st.button("Confirmar", type="primary", width="stretch", key=f"tirar_{c['id']}",
                          on_click=_tirar_acesso,
                          args=(usuario["id"], str(c["id"]), f"{nome_exibicao(c)} não acompanha mais você"))
    else:
        st.write("Um familiar pode ver e marcar seus remédios **pelo celular dele, com o login dele**, "
                 "de qualquer lugar.")

    codigo = st.session_state.get("_convite_gerado")
    if st.button("Gerar código de convite" if not codigo else "Gerar outro código", width="stretch",
                 type="secondary" if codigo else "primary", icon=":material/key:", key="gerar_convite"):
        st.session_state["_convite_gerado"] = codigo = gerar_convite(repo, usuario["id"])
    if codigo:
        html(f'<div class="dc" style="text-align:center;margin:.6rem 0"><p class="dc-mu" style="margin:0">Código de convite</p>'
             f'<p style="font-size:2rem;font-weight:800;letter-spacing:.12em;margin:0">{e(codigo)}</p>'
             f'<p class="dc-mu" style="margin:0;font-size:.9rem">Vale {CONVITE_HORAS} horas e só uma vez</p></div>')
        link = link_convite(st.context.url, codigo)
        perfil_nome = obter_repositorio(usuario["id"]).obter_perfil().get("nome") or ""
        st.link_button("Enviar convite pelo WhatsApp", width="stretch", type="primary", icon=":material/share:",
                       url=f"https://wa.me/?text={mensagem_whatsapp(perfil_nome, codigo, link)}")
        st.caption("A pessoa abre o link, entra (ou cria a conta dela) e pronto. Se preferir, passe só o código: "
                   "ela digita em **Rede › Conta compartilhada**.")


def _quem_acompanho(repo, usuario: dict) -> None:
    pacientes = repo.listar_pacientes(usuario["id"])
    if pacientes:
        st.markdown("**Pessoas que você acompanha**")
        for p in pacientes:
            nome = nome_exibicao(p)
            _pessoa(p)
            with st.popover("Deixar de acompanhar", width="stretch", icon=":material/person_remove:"):
                st.write(f"Você não vai mais ver os remédios de {nome}. Para voltar, peça um código novo.")
                st.button("Confirmar", type="primary", width="stretch", key=f"deixar_{p['id']}",
                          on_click=_tirar_acesso, args=(str(p["id"]), usuario["id"], f"Você deixou de acompanhar {nome}"))
    else:
        st.markdown("**Vai acompanhar outra pessoa?**")
        st.caption("Peça a ela um código de convite (ela gera em Rede › Conta compartilhada) e digite aqui.")
    form_codigo("rede")
