"""Linha do tempo "Quem registrou": quem fez cada registro do paciente e quando."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core.config import FUSO
from core.tempo import hoje
from data import obter_repositorio, obter_repositorio_paciente
from services import registros
from services.autorizador import AcessoNegado
from services.contexto import montar
from ui.componentes import e, html
from ui.sessao import usuario_atual

DIAS = 7


def _dia(d) -> str:
    h = hoje()
    return "Hoje" if d == h else "Ontem" if d == h - timedelta(days=1) else f"{d:%d/%m}"


def mostrar(repo, dias: int = DIAS) -> None:
    eventos, faltou = registros.linha_do_tempo(repo, dias, eu=(usuario_atual() or {}).get("id"))
    if not eventos:
        st.caption(f"Nenhum registro nos últimos {dias} dias.")
    atual = None
    partes = []
    for ev in eventos:
        quando = ev.quando.astimezone(FUSO)
        if quando.date() != atual:
            atual = quando.date()
            partes.append(f'<p class="dc dc-mu" style="margin:.8rem 0 .2rem;font-weight:700">{e(_dia(atual))}</p>')
        partes.append(f'<p class="dc" style="margin:.25rem 0"><b>{quando:%H:%M}</b> · {e(ev.titulo)}'
                      f'<br><span class="dc-mu" style="font-size:.9rem">{e(ev.detalhe)} · por '
                      f'<b>{e(ev.autor)}</b></span></p>')
    if partes:
        html("".join(partes))
    if faltou:
        st.caption("Sem permissão para ver: " + ", ".join(faltou) + ".")
    st.caption("Mostra quem fez cada registro e quando, sem os valores medidos.")


@st.dialog("Quem registrou")
def dialogo(conta_id: str, nome: str) -> None:
    """Aberto pela Central. O id vem da tela, então o vínculo é conferido de novo no banco."""
    usuario = usuario_atual() or {}
    try:
        ctx = montar(obter_repositorio(), usuario.get("id"), conta_id)
    except AcessoNegado as erro:
        st.error(str(erro))
        return
    if ctx is None:
        st.error("Você não acompanha mais esta pessoa.")
        return
    html(f'<p class="dc" style="margin:0"><b>{e(nome)}</b> · últimos {DIAS} dias</p>')
    mostrar(obter_repositorio_paciente(ctx))
