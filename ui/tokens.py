"""Valores do Design System para o Python (gráficos), lidos de assets/css/tokens.css.

Um lugar só para as cores: o CSS e os gráficos usam o mesmo arquivo.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PASTA_CSS = Path(__file__).resolve().parents[1] / "assets" / "css"
_VAR = re.compile(r"--(dc-[a-z0-9-]+)\s*:\s*([^;]+);")


@lru_cache(maxsize=2)
def tokens(contraste: bool = False) -> dict[str, str]:
    """{"dc-teal": "#0D8588", ...}. Com contraste, aplica por cima os valores do Alto contraste."""
    valores = dict(_VAR.findall((PASTA_CSS / "tokens.css").read_text(encoding="utf-8")))
    if contraste:
        valores.update(_VAR.findall((PASTA_CSS / "tokens-contraste.css").read_text(encoding="utf-8")))
    return {k: v.strip() for k, v in valores.items()}


def cor(nome: str, contraste: bool = False) -> str:
    """cor("teal") ou cor("dc-teal") -> "#0D8588"."""
    chave = nome if nome.startswith("dc-") else f"dc-{nome}"
    return tokens(contraste)[chave]


# ordem fixa das séries dos gráficos (a cor segue a série, nunca a posição). Três no máximo:
# a partir da quarta, use pequenos gráficos lado a lado ou agrupe em "Outros"
SERIES = ("chart-1", "chart-2", "chart-3")


def rgb(nome: str, contraste: bool = False) -> tuple[int, int, int]:
    """cor("chart-1") em (r, g, b), para o PDF."""
    h = cor(nome, contraste).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
