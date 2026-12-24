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
    # ícones no desenho Lucide (traço 2, cantos arredondados), usados pelo Design System
    "inicio": "M3 10.5 12 3l9 7.5M5 9.5V21h14V9.5M9.5 21v-6h5v6",
    "pacote": "M21 8 12 3 3 8v8l9 5 9-5zM3 8l9 5 9-5M12 13v8M7.5 5.5l9 5",
    "pessoas": "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",
    "pessoa": "M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
    "grafico": "M3 3v18h18M8 17v-5M13 17V8M18 17v-9",
    "predio": "M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18zM6 12H4a2 2 0 0 0-2 2v8h4M18 9h2a2 2 0 0 1 2 2v11h-4M10 6h4M10 10h4M10 14h4M10 18h4",
    "engrenagem": "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
    "escudo": "M20 13c0 5-3.5 7.5-7.7 8.9a1 1 0 0 1-.6 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.6 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1zM9 12l2 2 4-4",
    "info": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16v-4M12 8h.01",
    "x_circulo": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM15 9l-6 6M9 9l6 6",
    "mais": "M12 5v14M5 12h14",
    "seta": "M5 12h14M13 6l6 6-6 6",
    "chevron": "M9 18l6-6-6-6",
    "caixa_vazia": "M22 12h-6l-2 3h-4l-2-3H2M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z",
    "atividade": "M22 12h-4l-3 9L9 3l-3 9H2",
    "tendencia": "M22 7 13.5 15.5 8.5 10.5 2 17M16 7h6v6",
    "lixeira": "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6",
    "sair": "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
    "telegram": "M21.5 4.5 2.5 11.8l6 2.2 2.3 6.5 3.4-4.3 5 3.7zM8.5 14l10-7.5",
    "estetoscopio": "M4.8 2.3A.3.3 0 1 0 5 2H4a2 2 0 0 0-2 2v5a6 6 0 0 0 6 6 6 6 0 0 0 6-6V4a2 2 0 0 0-2-2h-1a.2.2 0 1 0 .3.3M8 15v1a6 6 0 0 0 6 6 6 6 0 0 0 6-6v-4M20 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
    "frasco": "M14.5 2v17.5a2.5 2.5 0 0 1-5 0V2M8.5 2h7M14.5 16h-5",
    "bandeira": "M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1zM4 22v-7",
    "play": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM10 8l6 4-6 4z",
    "termometro": "M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0z",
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


def nav_marca() -> None:
    """Logotipo no alto do menu lateral (tablet e computador; escondido no celular)."""
    html(f'<div class="dc dc-navmarca"><span class="lg">{svg("pilula", 20, 2.4)}</span>'
         f'<div class="nm">Dose<span>Certa</span></div></div>')


def nav_conta(nome: str, detalhe: str) -> None:
    """De quem são os dados na tela, no pé do menu lateral (só no computador)."""
    html(f'<div class="dc dc-navconta"><span class="dc-av" aria-hidden="true">{e(iniciais(nome))}</span>'
         f'<div class="tx"><p class="nm">{e(nome)}</p><p class="dt">{e(detalhe)}</p></div></div>')


def nav_selo(aba: str, numero: int, descricao: str) -> None:
    """Número sobre o ícone de um item da navegação (ex.: remédios para repor). O texto vai também
    para leitores de tela."""
    if not aba.isidentifier():
        return
    html(f'<style>.st-key-nav_{aba} button::after{{content:"{int(numero)}"}}</style>'
         f'<span class="dc-sr" role="status">{e(descricao)}</span>')


def largura_ampla() -> None:
    """Tela com colunas: libera a largura maior no computador (o padrão é a largura de leitura)."""
    html('<span class="dc dc-ampla" hidden></span>')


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


# =====================================================================================
# Design System (Fase 1 do redesign). Funções puras de apresentação: recebem dados já prontos,
# nunca buscam nem decidem nada. Todo texto é escapado. Estado = ícone + texto (não só cor).
# =====================================================================================
TONS = ("ok", "wa", "bad", "info", "mu", "brand")
_ICONE_DO_TOM = {"ok": "ok_circulo", "wa": "alerta", "bad": "alerta", "info": "info", "mu": "pendente", "brand": "info"}


def _tom(tom: str | None) -> str:
    return tom if tom in TONS else ""


def _ico(nome: str | None, tam: int = 18, traco: float = 2) -> str:
    return f'<span class="dc-i">{svg(nome, tam, traco)}</span>' if nome in ICONES else ""


def page_header(titulo: str, subtitulo: str = "", sobretitulo: str = "", acoes_html: str = "") -> None:
    """Título da tela. `acoes_html` só para HTML já montado por outro componente (ex.: status_badge)."""
    eb = f'<p class="eb">{e(sobretitulo)}</p>' if sobretitulo else ""
    sub = f'<p class="sub">{e(subtitulo)}</p>' if subtitulo else ""
    act = f'<div class="act">{acoes_html}</div>' if acoes_html else ""
    html(f'<div class="dc dc-ph"><div>{eb}<h1>{e(titulo)}</h1>{sub}</div>{act}</div>')


def section_header(titulo: str, auxiliar: str = "", icone: str | None = None) -> None:
    aux = f'<span class="aux">{e(auxiliar)}</span>' if auxiliar else ""
    html(f'<div class="dc dc-sh"><div class="tt">{_ico(icone, 20)}<h2>{e(titulo)}</h2></div>{aux}</div>')


def status_badge(texto: str, tom: str = "", icone: str | None = None) -> str:
    """Selo de estado (ex.: Registrada, Atrasada). Devolve HTML para usar dentro de outros componentes."""
    t = _tom(tom)
    nome = icone if icone is not None else _ICONE_DO_TOM.get(t)
    return f'<span class="dc-status {t}">{_ico(nome, 14, 2.4)}{e(texto)}</span>'


def metric_card(rotulo: str, valor, icone: str = "info", tom: str = "", dica: str = "",
                progresso: int | None = None) -> str:
    """Indicador (ex.: Doses de hoje 3/4). Devolve HTML; junte vários com metric_grid."""
    t = _tom(tom)
    pg = ""
    if progresso is not None:
        p = max(0, min(100, int(progresso)))
        pg = f'<div class="pg">{barra(p, fina=True, rotulo=rotulo)}<span>{p}%</span></div>'
    ht = f'<p class="ht">{e(dica)}</p>' if dica else ""
    return (f'<div class="dc-c dc-metric {t}"><div class="in"><span class="dc-tile-ico {t}">{svg(icone, 20)}</span>'
            f'<div class="tx"><p class="lb">{e(rotulo)}</p><p class="vl">{e("" if valor is None else str(valor))}</p>{ht}{pg}</div></div></div>')


def metric_grid(cartoes: list[str]) -> None:
    html('<div class="dc dc-metrics">' + "".join(cartoes) + "</div>")


def alert_card(titulo: str, texto: str = "", tom: str = "info", icone: str | None = None) -> None:
    t = _tom(tom) or "info"
    nome = icone or _ICONE_DO_TOM.get(t, "info")
    d = f'<p class="d">{e(texto)}</p>' if texto else ""
    papel = ' role="alert"' if t == "bad" else ""
    html(f'<div class="dc dc-alertc {t}"{papel}>{_ico(nome, 22, 2.2)}<div><p class="t">{e(titulo)}</p>{d}</div></div>')


def empty_state(titulo: str, texto: str = "", icone: str = "caixa_vazia") -> None:
    d = f'<p class="d">{e(texto)}</p>' if texto else ""
    html(f'<div class="dc dc-empty"><span class="dc-tile-ico">{svg(icone, 24)}</span><p class="t">{e(titulo)}</p>{d}</div>')


def dose_card(horario: str, nome: str, detalhe: str = "", estado: str = "", tom: str = "") -> str:
    """Linha de dose: horário, remédio e selo do estado ("Registrada", "Pendente"...).
    "Registrada" quer dizer que alguém registrou no app, não que o remédio foi ingerido."""
    t = _tom(tom)
    st_html = f'<span class="st">{status_badge(estado, t)}</span>' if estado else ""
    dt = f'<p class="dt">{e(detalhe)}</p>' if detalhe else ""
    return (f'<div class="dc dc-dose {t}"><span class="hr">{e(horario)}</span><span class="bar"></span>'
            f'<div class="tx"><p class="nm">{e(nome)}</p>{dt}{st_html}</div></div>')


def medication_card(nome: str, detalhe: str = "", icone: str = "pilula", tom: str = "",
                    selos: list[str] | None = None) -> str:
    """Cabeçalho do cartão de remédio. `selos`: HTML de status_badge."""
    t = _tom(tom)
    bd = f'<div class="bd">{"".join(selos)}</div>' if selos else ""
    dt = f'<p class="dt">{e(detalhe)}</p>' if detalhe else ""
    return (f'<div class="dc dc-medc"><span class="dc-tile-ico {t}">{svg(icone, 22)}</span>'
            f'<div class="tx"><p class="nm">{e(nome)}</p>{dt}{bd}</div></div>')


def iniciais(nome: str) -> str:
    partes = [p for p in (nome or "").split() if p[:1].isalpha()]
    if not partes:
        return "?"
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()


def patient_card(nome: str, detalhe: str = "", selos: list[str] | None = None) -> str:
    """Identificação de uma pessoa acompanhada (iniciais no lugar de foto)."""
    bd = f'<div class="bd">{"".join(selos)}</div>' if selos else ""
    dt = f'<p class="dt">{e(detalhe)}</p>' if detalhe else ""
    return (f'<div class="dc dc-pat"><span class="dc-av" aria-hidden="true">{e(iniciais(nome))}</span>'
            f'<div class="tx"><p class="nm">{e(nome)}</p>{dt}{bd}</div></div>')


def cartao(chave: str, tom: str = ""):
    """Cartão do Design System para conteúdo com botões: `with cartao("dose_1", "wa"):`.
    tom: ok / wa / bad / destaque (faixa à esquerda)."""
    sufixo = f"_{tom}" if tom in ("ok", "wa", "bad", "destaque") else ""
    return st.container(key=f"ds_{chave}{sufixo}")


def grade(chave: str):
    """Área com colunas que empilham no celular: `with grade("painel"): a, b = st.columns(2)`."""
    return st.container(key=f"grade_{chave}")


def confirmation_dialog(rotulo: str, mensagem: str, ao_confirmar, args: tuple = (), chave: str = "",
                        confirmar: str = "Confirmar", perigo: bool = False, icone: str | None = None) -> None:
    """Confirmação antes de uma ação importante (ex.: remover, desativar). Abre um quadro com a
    explicação e um botão; nada acontece sem o segundo toque."""
    k = chave or rotulo
    with st.popover(rotulo, width="stretch", icon=icone):
        with st.container(key=f"{'perigo' if perigo else 'confirma'}_{k}"):
            st.write(mensagem)
            st.button(confirmar, type="primary", width="stretch", key=f"ok_{k}", on_click=ao_confirmar, args=args)


def opcao(icone: str, titulo: str, texto: str = "", selos: list[str] | None = None) -> str:
    """Cabeçalho de um cartão de escolha (ex.: "Cuido dos meus remédios"). O botão fica logo abaixo."""
    bd = f'<div class="bd">{"".join(selos)}</div>' if selos else ""
    tx = f'<p class="d">{e(texto)}</p>' if texto else ""
    return (f'<div class="dc dc-opc"><span class="dc-tile-ico">{svg(icone, 22, 2.2)}</span>'
            f'<div class="tx"><p class="t">{e(titulo)}</p>{tx}{bd}</div></div>')


def etapa_header(n: int, total: int, nome_etapa: str, titulo: str, texto: str = "") -> None:
    """Topo de uma etapa guiada: "Etapa 2 de 8", barra de progresso e título."""
    n, total = int(n), max(int(total), 1)
    pct = max(0, min(100, round(100 * n / total)))
    sub = f'<p class="sub">{e(texto)}</p>' if texto else ""
    html(f'<div class="dc dc-etapa"><div class="lin"><span class="n">Etapa {n} de {total}</span>'
         f'<span class="nm">{e(nome_etapa)}</span></div>'
         f'<div class="dc-bar trilho" role="progressbar" aria-label="Etapa {n} de {total}" aria-valuemin="0" '
         f'aria-valuemax="100" aria-valuenow="{pct}"><i style="width:{pct}%"></i></div>'
         f'<h1>{e(titulo)}</h1>{sub}</div>')


def painel_marca(titulo: str, texto: str, itens: list[tuple[str, str]], rodape: str = "") -> None:
    """Painel Deep Teal da tela de entrada: logotipo, frase e o que o app faz (só fatos do app)."""
    lis = "".join(f'<li><span class="ic">{svg(i, 20, 2.2)}</span><span>{e(t)}</span></li>' for i, t in itens)
    rd = f'<p class="rd">{svg("escudo", 16, 2.2)}<span>{e(rodape)}</span></p>' if rodape else ""
    html(f'<div class="dc dc-painel"><div class="mc"><span class="lg" aria-hidden="true">{svg("pilula", 26, 2.4)}</span>'
         f'<span class="nm">Dose<span>Certa</span></span></div><h1>{e(titulo)}</h1><p class="tx">{e(texto)}</p>'
         f'<ul>{lis}</ul>{rd}</div>')


_ICONE_UNIDADE = {"comprimido": "comprimido", "cápsula": "capsula", "dose": "gota", "aplicação": "seringa"}


def icone_remedio(med) -> str:
    """Nome do ícone de um remédio: seringa para injetável, senão pela unidade."""
    return "seringa" if getattr(med, "injetavel", False) else _ICONE_UNIDADE.get(getattr(med, "unidade", ""), "pilula")
