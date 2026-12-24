"""Central de cuidados: todas as pessoas que você acompanha, numa tela só.

Cada paciente é lido com o próprio contexto (vínculo conferido no banco), então
o que a pessoa não tem permissão de ver não aparece. Os dados de todos vêm numa
consulta só (arquivo database/29); a busca, os filtros e as páginas são feitos aqui.
"""
from __future__ import annotations

import unicodedata
from datetime import timedelta

import streamlit as st

from core.tempo import hoje, para_datetime
from services import painel
from services.alertas_inteligentes import AVISO, NOMES_NIVEL
from services.autorizador import NOMES_PAPEL
from services.compartilhar import mascarar_email
from services.contexto import VerificacaoIndisponivel
from ui.componentes import (e, empty_state, grade, html, largura_ampla, metric_card, metric_grid, patient_card,
                            secao, status_badge, svg, titulo_tela)
from ui.sessao import trocar_conta
from views import registros as registros_view
from views.hoje import estado_proxima


def _abrir(conta_id: str) -> None:
    trocar_conta(conta_id)
    st.session_state["aba"] = "hoje"
    st.query_params["aba"] = "hoje"


def _nivel(r: dict) -> str:
    if r["niveis"].get("bad") or (r["proxima"] and r["proxima"].status == "atrasada"):
        return "bad"
    if r["niveis"].get("wa") or (r["proxima"] and r["proxima"].status == "agora"):
        return "wa"
    return "ok"


_TOM_NIVEL = {"bad": "bad", "wa": "wa", "ok": "ok", "info": ""}


def _cartao(r: dict, usuario_id: str) -> None:
    nivel = _nivel_lista(r)
    papel = "Você" if r["propria"] else NOMES_PAPEL.get(r["papel"], r["papel"].title())
    with st.container(key=f"card_central_{nivel}_{r['id'][:8]}"):
        selos = [status_badge(papel, "brand", "pessoa")]
        if r["consulta_hoje"]:
            selos.append(status_badge("Consulta hoje", "info", "estetoscopio"))
        cab = patient_card(r["titulo"], r.get("org") or "", selos)
        if r.get("erro"):
            corpo = _nota("Não consegui carregar agora. Tente de novo.", "x_circulo")
        elif r["sem_permissao"]:
            corpo = _nota("Você não tem permissão para ver os remédios desta pessoa.", "bloqueio")
        elif not r["iniciado"]:
            corpo = _nota("Ainda não começou a usar o app.", "relogio")
        else:
            pct = round(100 * r["feitas"] / r["total"]) if r["total"] else 0
            corpo = (f'<div class="dc cen-prog"><span><b>{r["feitas"]} de {r["total"]}</b> doses registradas hoje</span>'
                     f'<span class="dc-mu">{pct}%</span></div>' if r["total"] else
                     '<p class="dc cen-prog dc-mu">Nenhuma dose para hoje</p>')
            if d := r["proxima"]:
                rot, tom, tx = estado_proxima(d)
                corpo += (f'<div class="dc cen-prox">{status_badge(rot, tom)}'
                          f'<span><b>{e(d.med.nome)}</b> · {e(d.horario)} · {e(tx)}</span></div>')
            elif r["total"]:
                corpo += f'<div class="dc cen-prox">{status_badge("Todas as doses de hoje registradas", "ok")}</div>'
            alertas = [status_badge(f"{n} {NOMES_NIVEL[nv]}", nv) for nv in ("bad", "wa", "info")
                       if (n := r["niveis"].get(nv))]
            if r["estoque_baixo"]:
                alertas.append(status_badge("Estoque baixo", "wa", "pacote"))
            if alertas:
                corpo += f'<div class="dc cen-alertas"><span class="dc-mu">Alertas</span>{"".join(alertas)}</div>'
        if not r.get("erro") and (ult := _ultima(r, usuario_id)):
            corpo += f'<p class="dc cen-ult">{svg("relogio", 14, 2.2)}<span>{e(ult)}</span></p>'
        html(cab + corpo)
        with st.container(horizontal=True):
            st.button("Abrir", key=f"central_abrir_{r['id']}", width="stretch", icon=":material/arrow_forward:",
                      type="primary" if nivel in ("bad", "wa") else "secondary", on_click=_abrir, args=(r["id"],))
            if r["iniciado"] and not r["sem_permissao"] and st.button(
                    "Quem registrou", key=f"central_hist_{r['id']}", width="stretch", icon=":material/history:"):
                registros_view.dialogo(r["id"], r["titulo"])


def _nota(texto: str, icone: str) -> str:
    return f'<p class="dc cen-nota">{svg(icone, 16, 2.2)}<span>{e(texto)}</span></p>'


POR_PAGINA = 8
ORDEM_NIVEL = {"bad": 0, "wa": 1, "ok": 2, "info": 3}


def _normal(texto: str) -> str:
    """Sem acento e sem maiúsculas, para a busca achar "Jose" em "José"."""
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def _nivel_lista(r: dict) -> str:
    return _nivel(r) if r["iniciado"] and not r["sem_permissao"] and not r.get("erro") else "info"


def _ultima(r: dict, usuario_id: str) -> str:
    """'Atualizado hoje às 08:12 por Carla' (só para quem pode ver quem registrou)."""
    u = r.get("ultimo")
    if not u or not u.get("quando"):
        return ""
    quando = para_datetime(u["quando"])
    dia = quando.date()
    rotulo = ("hoje" if dia == hoje() else "ontem" if dia == hoje() - timedelta(days=1)
              else f"em {dia.strftime('%d/%m')}")
    por = str(u.get("por") or "")
    if por == str(usuario_id):
        quem = "por você"
    elif por == str(r["id"]):
        quem = "pela própria pessoa"
    else:
        quem = f'por {mascarar_email(u.get("por_nome") or "") or "outra pessoa"}'
    return f"Atualizado {rotulo} às {quando.strftime('%H:%M')} {quem}"


def _pendencias(resumos: list[dict]) -> None:
    """Resumo do que pede atenção, somando todas as pessoas (antes de buscar ou filtrar)."""
    vis = [r for r in resumos if r["iniciado"] and not r["sem_permissao"] and not r.get("erro")]
    tiles = [("bad", "alerta", sum(r["atrasadas"] for r in vis), "Doses atrasadas"),
             ("wa", "relogio", sum(_nivel(r) in ("bad", "wa") for r in vis), "Pessoas com atenção"),
             ("wa", "pacote", sum(r["estoque_baixo"] for r in vis), "Estoque baixo"),
             ("info", "estetoscopio", sum(r["consulta_hoje"] for r in vis), "Consultas hoje")]
    secao("Pendências", "Hoje, de todas as pessoas")
    metric_grid([metric_card(rot, v, i, t if v else "ok") for t, i, v, rot in tiles])


def _ir_pagina(n: int) -> None:
    st.session_state["central_pagina"] = n


def render(usuario: dict, contas: list[dict]) -> None:
    largura_ampla()
    titulo_tela("Central de cuidados", "Todas as pessoas que você acompanha")
    try:
        with st.spinner("Carregando…"):
            todos = painel.resumos_central(usuario["id"], contas)
    except VerificacaoIndisponivel as erro:
        st.error(str(erro), icon=":material/wifi_off:")
        st.button("Tentar de novo", type="primary", icon=":material/refresh:", key="central_tentar")
        return
    resumos = [r for r in todos if not r["propria"] or r["iniciado"]]
    if not resumos:
        empty_state("Você ainda não acompanha ninguém",
                    "Peça um código de convite à pessoa e digite em Rede › Conta compartilhada.", "pessoas")
        return
    if len(resumos) > 1:
        _pendencias(resumos)

    # busca, filtro e ordem
    busca = ""
    with grade("central_ferramentas"):
        col_busca, col_ordem = st.columns([3, 2], gap="small", vertical_alignment="bottom")
    if len(resumos) > 3:
        busca = col_busca.text_input("Buscar", placeholder="Buscar pelo nome", key="central_busca",
                              icon=":material/search:")
    filtros = {"todos": ("Todos", lambda r: True),
               "atencao": ("Precisa de atenção", lambda r: _nivel_lista(r) in ("bad", "wa")),
               "atrasadas": ("Dose atrasada", lambda r: r["atrasadas"] > 0),
               "estoque": ("Estoque baixo", lambda r: r["estoque_baixo"]),
               "consulta": ("Consulta hoje", lambda r: r["consulta_hoje"])}
    escolha, ordem = "todos", "prioridade"
    if len(resumos) > 1:
        escolha = st.pills("Mostrar", list(filtros), default="todos", key="central_filtro",
                           format_func=lambda k: f"{filtros[k][0]} ({sum(map(filtros[k][1], resumos))})",
                           label_visibility="collapsed") or "todos"
        ordem = col_ordem.segmented_control("Ordenar por", ["prioridade", "nome", "atualizacao"], default="prioridade",
                                     key="central_ordem", format_func={"prioridade": "Prioridade", "nome": "Nome",
                                                                       "atualizacao": "Atualização"}.get,
                                     width="stretch") or "prioridade"
    termo = _normal(busca.strip())
    lista = [r for r in resumos if filtros[escolha][1](r)
             and (not termo or termo in _normal(f'{r["titulo"]} {r.get("nome") or ""} {r.get("org") or ""}'))]
    if ordem == "nome":
        lista.sort(key=lambda r: (r["propria"], _normal(r["titulo"])))
    elif ordem == "atualizacao":   # quem está há mais tempo sem registro aparece primeiro
        lista.sort(key=lambda r: ((r.get("ultimo") or {}).get("quando") is not None,
                                  str((r.get("ultimo") or {}).get("quando") or ""), _normal(r["titulo"])))
    else:
        lista.sort(key=lambda r: (ORDEM_NIVEL[_nivel_lista(r)], -r["atrasadas"], r["propria"], _normal(r["titulo"])))

    # páginas (volta para a primeira quando a busca, o filtro ou a ordem mudam)
    assinatura = (termo, escolha, ordem)
    if st.session_state.get("_central_assinatura") != assinatura:
        st.session_state["_central_assinatura"] = assinatura
        st.session_state["central_pagina"] = 0
    paginas = max(1, -(-len(lista) // POR_PAGINA))
    pagina = min(st.session_state.get("central_pagina", 0), paginas - 1)

    atencao = sum(_nivel_lista(r) == "bad" for r in lista)
    secao("Pessoas", f"{len(lista)} · {atencao} com atenção prioritária" if atencao else f"{len(lista)}")
    if not lista:
        empty_state("Ninguém encontrado" if termo else "Ninguém nesta situação agora",
                    "Confira o nome digitado." if termo else "Escolha outro filtro para ver mais pessoas.", "pessoas")
    visiveis = lista[pagina * POR_PAGINA:(pagina + 1) * POR_PAGINA]
    for i in range(0, len(visiveis), 2):            # duas pessoas por linha no computador; uma no celular
        with grade(f"central_l{i}"):
            colunas = st.columns(2, gap="medium")
        for col, r in zip(colunas, visiveis[i:i + 2]):
            with col:
                _cartao(r, usuario["id"])
    if paginas > 1:
        with st.container(horizontal=True, vertical_alignment="center", key="central_paginas"):
            st.button("Anterior", key="central_ant", icon=":material/chevron_left:", disabled=pagina == 0,
                      on_click=_ir_pagina, args=(pagina - 1,))
            html(f'<p class="dc dc-mu" style="margin:0;text-align:center;white-space:nowrap">{pagina + 1} de {paginas}</p>')
            st.button("Próxima", key="central_prox", icon=":material/chevron_right:", icon_position="right",
                      disabled=pagina >= paginas - 1, on_click=_ir_pagina, args=(pagina + 1,))
    html(f'<p class="dc dc-aviso-alerta">{e(AVISO)}</p>')
