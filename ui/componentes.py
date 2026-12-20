"""Pedaços de tela em HTML (cabeçalhos, selos, barras). Todo texto do usuário é escapado."""
from __future__ import annotations

from html import escape

import streamlit as st

ICONES = {
    "manha": "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
    "tarde": "M12 3v3M5.6 6.6l1.4 1.4M18.4 6.6 17 8M3 14h2M19 14h2M7 14a5 5 0 0 1 10 0M2 18h20M6 21h12",
    "noite": "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z",
    "check": "M5 12.5l4.5 4.5L19 7.5",
    "alerta": "M12 3 2 20h20zM12 10v4M12 17h.01",
    "sino": "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
    "pilula": "M10.5 20.5 3.5 13.5a5 5 0 0 1 7-7l7 7a5 5 0 0 1-7 7zM8.5 8.5l7 7",
    "estrela": "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z",
    "gota": "M12 3s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z",
    "calendario": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2M8 17h2",
    "coracao": "M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.4 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10zM3 12h4l2-3 3 6 2-3h7",
    "relogio": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
    "capsula": "M8.5 20.5a5 5 0 0 1-5-5 5 5 0 0 1 1.5-3.5l7-7a5 5 0 0 1 7 7l-7 7a5 5 0 0 1-3.5 1.5zM8.5 8.5l7 7",
    "comprimido": "M4 10a8 4.5 0 1 0 16 0a8 4.5 0 1 0-16 0zM4 10v3.5a8 4.5 0 0 0 16 0V10M9 10h6",
    "seringa": "M18 2l4 4M17 7l-3-3M19 5l-8.5 8.5M15 9l-6 6-4 1 1-4 6-6M5 19l-3 3M9.5 10.5l1 1M7.5 12.5l1 1",
    "ok_circulo": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12.5l2.5 2.5L16 9.5",
    "adiantado": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l-3 2M16 3.5l2 2",
    "bloqueio": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM5.6 5.6l12.8 12.8",
    "pendente": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12h.01M12 12h.01M16 12h.01",
}


def svg(nome: str, tam: int = 24, traco: float = 2) -> str:
    return (f'<svg width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="{traco}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'<path d="{ICONES[nome]}"/></svg>')


def html(conteudo: str) -> None:
    st.markdown(conteudo, unsafe_allow_html=True)


def e(texto) -> str:
    return escape(str(texto or ""))


def marca(legenda: str = "") -> None:
    """Barra com o logotipo no topo das telas: a "moldura" do app."""
    tg = f'<span class="tg">{e(legenda)}</span>' if legenda else ""
    html(f'<div class="dc dc-marca"><span class="lg">{svg("pilula", 20, 2.4)}</span>'
         f'<div><div class="nm">Dose<span>Certa</span></div>{tg}</div></div>')


def secao(titulo: str, extra: str = "") -> None:
    """Título de seção dentro de uma tela, com texto auxiliar à direita."""
    html(f'<div class="dc dc-secao"><h2>{e(titulo)}</h2><span>{e(extra)}</span></div>')


def titulo_tela(titulo: str, subtitulo: str = "", extra: str = "") -> None:
    html(f'<div class="dc dc-row dc-titulo"><div><h1>{e(titulo)}</h1>'
         f'<p class="dc-mu">{e(subtitulo)}</p></div>{extra}</div>')


def chip(texto: str, tipo: str = "") -> str:
    return f'<span class="dc-chip {tipo}">{e(texto)}</span>'


def barra(percentual: int, cor: str = "var(--ok)", fina: bool = False, rotulo: str = "") -> str:
    p = max(0, min(100, int(percentual)))
    return (f'<div class="dc-bar{" fina" if fina else ""}" role="progressbar" aria-valuemin="0" aria-valuemax="100" '
            f'aria-valuenow="{p}" aria-label="{e(rotulo)}"><i style="width:{p}%;background:{cor}"></i></div>')


def aviso(texto: str, tipo: str = "", icone: str = "alerta") -> None:
    html(f'<div class="dc dc-aviso {tipo}">{svg(icone, 26, 2.2)}<p>{e(texto)}</p></div>')


def selo(texto: str, nivel: str) -> str:
    return f'<div class="dc-badge {nivel}">{svg("check" if nivel == "ok" else "alerta", 22, 2.4)}<span>{e(texto)}</span></div>'
