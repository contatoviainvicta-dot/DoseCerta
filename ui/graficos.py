"""Tema dos gráficos (Altair) do Design System. Cores vêm de assets/css/tokens.css (ui/tokens.py).

Uso: st.altair_chart(grafico, theme=None) depois de `ativar()`; com theme="streamlit" o Streamlit
troca as cores pelas dele.
"""
from __future__ import annotations

import altair as alt

from ui.tokens import SERIES, cor

NOME = "dosecerta"


def configuracao(contraste: bool = False) -> dict:
    c = lambda n: cor(n, contraste)  # noqa: E731
    fonte = "Inter, system-ui, sans-serif"
    return {"config": {
        "background": "transparent",
        "font": fonte,
        "view": {"stroke": "transparent"},
        "range": {"category": [c(n) for n in SERIES]},
        "axis": {"labelColor": c("muted"), "titleColor": c("muted"), "labelFontSize": 12, "titleFontSize": 12,
                 "titleFontWeight": 600, "gridColor": c("chart-grid"), "domainColor": c("line"), "tickColor": c("line"),
                 "labelFont": fonte, "titleFont": fonte},
        "legend": {"labelColor": c("ink"), "titleColor": c("muted"), "labelFontSize": 12, "orient": "top",
                   "labelFont": fonte, "titleFont": fonte, "symbolType": "circle"},
        "title": {"color": c("ink"), "fontSize": 15, "fontWeight": 600, "font": fonte, "anchor": "start"},
        "bar": {"color": c("teal"), "cornerRadiusEnd": 4},
        "line": {"color": c("teal"), "strokeWidth": 2},
        "point": {"color": c("teal"), "size": 60, "filled": True},
        "rule": {"color": c("muted")},
        "text": {"color": c("ink"), "font": fonte},
    }}


def ativar(contraste: bool = False) -> None:
    nome = f"{NOME}_contraste" if contraste else NOME
    alt.theme.register(nome, enable=True)(lambda: alt.theme.ThemeConfig(configuracao(contraste)))
