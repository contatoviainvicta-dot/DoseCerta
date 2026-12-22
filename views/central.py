"""Central de cuidados: todas as pessoas que você acompanha, numa tela só.

Cada paciente é lido com o próprio contexto (vínculo conferido no banco), então
o que a pessoa não tem permissão de ver não aparece.
"""
from __future__ import annotations

import streamlit as st

from data import obter_repositorio, obter_repositorio_paciente
from services import painel
from services.alertas_inteligentes import AVISO, NOMES_NIVEL
from services.autorizador import NOMES_PAPEL, AcessoNegado
from services.contexto import montar
from ui.componentes import chip, e, html, secao, titulo_tela
from ui.sessao import trocar_conta
from views import registros as registros_view
from views.hoje import estado_proxima


def _abrir(conta_id: str) -> None:
    trocar_conta(conta_id)
    st.session_state["aba"] = "hoje"
    st.query_params["aba"] = "hoje"


def _resumir(usuario_id: str, conta: dict) -> dict | None:
    try:
        ctx = montar(obter_repositorio(), usuario_id, conta["id"])
    except AcessoNegado:          # não deu para conferir o acesso: o cartão avisa, sem dados
        return {"id": conta["id"], "titulo": conta["nome"], "papel": "", "propria": conta["propria"],
                "org": conta.get("org"), "nome": "", "iniciado": False, "sem_permissao": False, "erro": True,
                "feitas": 0, "total": 0, "proxima": None, "alertas": [], "niveis": {}, "atrasadas": 0,
                "estoque_baixo": False, "consulta_hoje": False}
    if ctx is None:
        return None
    try:
        r = painel.resumo_paciente(obter_repositorio_paciente(ctx))
    except Exception:  # um paciente com problema não derruba a Central
        r = {"nome": "", "iniciado": False, "sem_permissao": False, "erro": True, "feitas": 0, "total": 0,
             "proxima": None, "alertas": [], "niveis": {}}
    for k, v in (("atrasadas", 0), ("estoque_baixo", False), ("consulta_hoje", False)):
        r.setdefault(k, v)
    r.update(id=conta["id"], titulo=conta["nome"], papel=ctx.papel, propria=conta["propria"], org=conta.get("org"))
    return r


def _nivel(r: dict) -> str:
    if r["niveis"].get("bad") or (r["proxima"] and r["proxima"].status == "atrasada"):
        return "bad"
    if r["niveis"].get("wa") or (r["proxima"] and r["proxima"].status == "agora"):
        return "wa"
    return "ok"


def _cartao(r: dict) -> None:
    nivel = _nivel(r) if not r["sem_permissao"] and r["iniciado"] else "info"
    papel = "Você" if r["propria"] else NOMES_PAPEL.get(r["papel"], r["papel"].title())
    org = f'<span class="dc-mu" style="font-size:.85rem">{e(r["org"])}</span>' if r.get("org") else ""
    with st.container(key=f"card_central_{nivel}_{r['id'][:8]}"):
        cab = (f'<div class="dc dc-row"><div><h3 style="margin:0">{e(r["titulo"])}</h3>{org}</div>'
               f'<span>{chip(papel)}</span></div>')
        if r.get("erro"):
            corpo = '<p class="dc dc-mu" style="margin:.3rem 0 0">Não consegui carregar agora. Tente de novo.</p>'
        elif r["sem_permissao"]:
            corpo = ('<p class="dc dc-mu" style="margin:.3rem 0 0">Você não tem permissão para ver os remédios '
                     'desta pessoa.</p>')
        elif not r["iniciado"]:
            corpo = '<p class="dc dc-mu" style="margin:.3rem 0 0">Ainda não começou a usar o app.</p>'
        else:
            corpo = f'<p class="dc dc-mu" style="margin:.25rem 0 .5rem">{r["feitas"]} de {r["total"]} doses registradas hoje</p>'
            if d := r["proxima"]:
                rot, tom, tx = estado_proxima(d)
                corpo += (f'<div class="dc-estado {tom}"><span class="pt"></span><b>{e(rot)}</b>'
                          f'<span class="tx">{e(d.med.nome)} · {e(d.horario)} · {e(tx)}</span></div>')
            elif r["total"]:
                corpo += '<p class="dc dc-nota-ok">Todas as doses de hoje foram registradas.</p>'
            chips = "".join(chip(f"{n} {NOMES_NIVEL[nv]}", nv) for nv in ("bad", "wa", "info")
                            if (n := r["niveis"].get(nv)))
            if chips:
                corpo += f'<p class="dc" style="margin:.5rem 0 0">Alertas: {chips}</p>'
        if r["consulta_hoje"]:
            corpo += f'<p class="dc" style="margin:.4rem 0 0">{chip("Consulta hoje", "info")}</p>'
        html(cab + corpo)
        with st.container(horizontal=True):
            st.button("Abrir", key=f"central_abrir_{r['id']}", width="stretch", icon=":material/arrow_forward:",
                      type="primary" if nivel in ("bad", "wa") else "secondary", on_click=_abrir, args=(r["id"],))
            if r["iniciado"] and not r["sem_permissao"] and st.button(
                    "Quem registrou", key=f"central_hist_{r['id']}", width="stretch", icon=":material/history:"):
                registros_view.dialogo(r["id"], r["titulo"])


def render(usuario: dict, contas: list[dict]) -> None:
    titulo_tela("Central de cuidados", "Todas as pessoas que você acompanha")
    resumos = []
    with st.spinner("Carregando…"):
        for conta in contas:
            if (r := _resumir(usuario["id"], conta)) and (not conta["propria"] or r["iniciado"]):
                resumos.append(r)
    if not resumos:
        st.info("Você ainda não acompanha ninguém. Peça um código de convite à pessoa e digite em "
                "Rede › Conta compartilhada.")
        return
    ordem = {"bad": 0, "wa": 1, "ok": 2, "info": 3}
    resumos.sort(key=lambda r: (ordem[_nivel(r)] if r["iniciado"] and not r["sem_permissao"] else 3,
                                r["propria"], r["titulo"]))
    filtros = {"todos": ("Todos", lambda r: True),
               "atrasadas": ("Dose atrasada", lambda r: r["atrasadas"] > 0),
               "estoque": ("Estoque baixo", lambda r: r["estoque_baixo"]),
               "consulta": ("Consulta hoje", lambda r: r["consulta_hoje"])}
    if len(resumos) > 1:
        escolha = st.pills("Mostrar", list(filtros), default="todos", key="central_filtro",
                           format_func=lambda k: f"{filtros[k][0]} ({sum(map(filtros[k][1], resumos))})",
                           label_visibility="collapsed") or "todos"
    else:
        escolha = "todos"
    lista = [r for r in resumos if filtros[escolha][1](r)]
    atencao = sum(_nivel(r) == "bad" for r in lista if r["iniciado"] and not r["sem_permissao"])
    secao("Pessoas", f"{len(lista)} · {atencao} com atenção prioritária" if atencao else f"{len(lista)}")
    if not lista:
        st.caption("Ninguém nesta situação agora.")
    for r in lista:
        _cartao(r)
    html(f'<p class="dc dc-aviso-alerta">{e(AVISO)}</p>')
