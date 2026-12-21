"""Consultas e exames: cartão na tela Relatórios e aviso na tela Hoje."""
from __future__ import annotations
from services import autorizador as az

from datetime import timedelta

import streamlit as st

from core.modelos import Consulta
from core.tempo import hoje
from ui.componentes import chip, e, html, svg
from ui.dialogos import editar_consulta, nova_consulta

DIAS_AVISO_HOJE = 2          # a tela Hoje avisa compromissos de hoje até depois de amanhã
DIAS_ANTERIORES = 60


def _carregar(repo, desde) -> list[Consulta] | None:
    try:
        return [Consulta.de_dict(c) for c in repo.listar_consultas(desde)]
    except Exception:  # arquivo database/11_consultas.sql ainda não rodado
        return None


def _ir_para_relatorios() -> None:
    st.session_state["aba"] = "relatorios"
    st.query_params["aba"] = "relatorios"


def aviso_hoje(repo) -> None:
    if not az.pode(repo, az.VISUALIZAR_CONSULTAS):
        return
    dia = hoje()
    proximas = [c for c in (_carregar(repo, dia) or []) if c.dias_ate(dia) <= DIAS_AVISO_HOJE]
    if not proximas:
        return
    with st.container(key="card_consulta_hoje"):
        for c in proximas:
            extra = f" · {e(c.local)}" if c.local else ""
            html(f'<div class="dc" style="display:flex;gap:.8rem;align-items:flex-start;margin-bottom:.4rem">'
                 f'{svg("calendario", 28)}<div><p style="margin:0"><b>{e(c.quando(dia))}: {e(c.nome_tipo.lower())}</b></p>'
                 f'<p style="margin:0">{e(c.titulo)}{extra}</p>'
                 + (f'<p class="dc-mu" style="margin:0;font-size:.9rem">{e(c.observacao)}</p>' if c.observacao else "")
                 + '</div></div>')
        if any(c.tipo in ("consulta", "retorno") for c in proximas):
            st.button("Relatório para o médico", width="stretch", icon=":material/picture_as_pdf:",
                      key="consulta_relatorio", on_click=_ir_para_relatorios)


def cartao(repo) -> None:
    if not az.pode(repo, az.VISUALIZAR_CONSULTAS):
        return
    dia = hoje()
    with st.container(key="card_consultas"):
        st.subheader("Consultas, exames e vacinas")
        todas = _carregar(repo, dia - timedelta(days=DIAS_ANTERIORES))
        if todas is None:
            st.caption("Ainda não configurado: rode o arquivo database/11_consultas.sql no Supabase.")
            return
        proximas = [c for c in todas if c.data >= dia]
        anteriores = sorted((c for c in todas if c.data < dia), key=lambda c: c.data, reverse=True)
        if not proximas:
            st.caption("Nenhum compromisso marcado. Cadastre consultas, exames e vacinas para receber aviso na véspera.")
        for c in proximas:
            _item(repo, c, dia)
        if az.pode(repo, az.GERENCIAR_CONSULTAS) and st.button("Nova consulta, exame ou vacina", type="primary", width="stretch", icon=":material/event:",
                     key="consulta_nova"):
            nova_consulta(repo)
        if anteriores:
            with st.expander(f"Anteriores ({len(anteriores)})"):
                for c in anteriores:
                    html(f'<p class="dc" style="margin:.2rem 0"><b>{c.data:%d/%m}</b> · {e(c.nome_tipo)} · {e(c.titulo)}</p>')


def _item(repo, c: Consulta, dia) -> None:
    perto = c.dias_ate(dia) <= 1
    detalhes = " · ".join(x for x in (c.local, c.observacao) if x)
    html(f'<div class="dc" style="margin-top:.6rem"><div style="display:flex;gap:.5rem;align-items:center;flex-wrap:wrap">'
         f'{chip(c.nome_tipo, "ok" if c.tipo == "exame" else "")}{chip(c.quando(dia), "bad" if perto else "")}</div>'
         f'<p style="margin:.3rem 0 0"><b>{e(c.titulo)}</b></p>'
         + (f'<p class="dc-mu" style="margin:0;font-size:.9rem">{e(detalhes)}</p>' if detalhes else "")
         + '</div>')
    if az.pode(repo, az.GERENCIAR_CONSULTAS) and st.button("Editar", icon=":material/edit:", width="stretch",
                                                            key=f"consulta_ed_{c.id}"):
        editar_consulta(repo, c)
