"""Água: cartão "Água hoje" na tela Hoje (contador de copos e meta do dia)."""
from __future__ import annotations

import streamlit as st

from core.modelos import Perfil
from core.tempo import hoje
from ui.componentes import chip, html, svg

METAS = list(range(4, 16))


def _somar(repo, delta: int) -> None:
    total = repo.somar_agua(hoje(), delta)
    if delta > 0:
        st.toast(f"Copo registrado · {total} hoje", icon=":material/water_drop:")


def _salvar_meta(repo) -> None:
    repo.salvar_perfil(agua_meta=int(st.session_state["agua_meta_sel"]))


def _gotas(copos: int, meta: int) -> str:
    cheia = ('<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path fill="var(--p)" '
             'd="M12 3s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z"/></svg>')
    vazia = ('<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="var(--line)" '
             'stroke-width="2" d="M12 3s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z"/></svg>')
    extra = f'<span class="dc-mu" style="font-weight:700;margin-left:.2rem">+{copos - meta}</span>' if copos > meta else ""
    return (f'<div style="display:flex;flex-wrap:wrap;gap:.15rem;align-items:center;margin:.5rem 0 .2rem">'
            f'{cheia * min(copos, meta)}{vazia * max(meta - copos, 0)}{extra}</div>')


def cartao(repo, perfil: Perfil) -> None:
    if not perfil.lembrete_agua:
        return
    try:
        copos = repo.agua_do_dia(hoje())
    except Exception:  # arquivo database/12_agua.sql ainda não rodado
        return
    meta = perfil.agua_meta or 8
    feito = copos >= meta
    falta = meta - copos
    msg = ("Meta do dia alcançada. Muito bem!" if feito
           else "Comece o dia com um copo de água." if not copos
           else "Falta 1 copo para a meta." if falta == 1 else f"Faltam {falta} copos para a meta.")
    with st.container(key="card_agua"):
        html(f'<div class="dc"><div class="dc-row"><span style="display:flex;gap:.5rem;align-items:center">'
             f'<span style="color:var(--p);display:flex">{svg("gota", 26)}</span><b style="font-size:1.15rem">Água hoje</b></span>'
             f'{chip(f"{copos} de {meta} copos", "ok" if feito else "")}</div>'
             f'{_gotas(copos, meta)}<p class="dc-mu" style="margin:0">{msg}</p></div>')
        st.button("Bebi um copo", type="primary", width="stretch", icon=":material/water_drop:",
                  key="agua_mais", on_click=_somar, args=(repo, 1))
        c1, c2 = st.columns(2)
        c1.button("Desfazer", width="stretch", icon=":material/undo:", key="agua_menos",
                  help="Tirar um copo (marquei a mais)", disabled=not copos, on_click=_somar, args=(repo, -1))
        with c2.popover(f"Meta: {meta}", width="stretch", icon=":material/tune:"):
            st.selectbox("Quantos copos por dia?", METAS, index=METAS.index(meta) if meta in METAS else 4,
                         key="agua_meta_sel", on_change=_salvar_meta, args=(repo,),
                         format_func=lambda n: f"{n} copos (cerca de {n * 250 / 1000:.1f} litros)".replace(".", ","))
            st.caption("Um copo = 250 ml. Se o médico pediu para controlar a quantidade de líquidos, "
                       "siga a orientação dele.")
