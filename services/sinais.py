"""Resumo dos sinais vitais para relatórios."""
from __future__ import annotations

from dataclasses import dataclass

from core.modelos import TIPOS_SINAL, SinalVital, kg


@dataclass
class ResumoSinal:
    tipo: str                 # "pressao" | "glicemia" | "frequencia" | "peso"
    medidas: int
    media: str
    menor: str
    maior: str
    na_meta: int | None       # % das medidas dentro da referência (None = sem referência)

    @property
    def nome(self) -> str:
        return TIPOS_SINAL[self.tipo][0]

    @property
    def unidade(self) -> str:
        return TIPOS_SINAL[self.tipo][1]


def resumir(sinais: list[SinalVital], tipo: str) -> ResumoSinal | None:
    itens = [s for s in sinais if s.tipo == tipo]
    if not itens:
        return None
    n = len(itens)
    dentro = [s.na_meta for s in itens if s.na_meta is not None]
    meta = round(sum(dentro) / len(dentro) * 100) if dentro else None
    if tipo == "pressao":
        m1 = round(sum(s.valor1 for s in itens) / n)
        m2 = round(sum((s.valor2 or 0) for s in itens) / n)
        menor = min(itens, key=lambda s: (s.valor1, s.valor2 or 0))
        maior = max(itens, key=lambda s: (s.valor1, s.valor2 or 0))
        return ResumoSinal(tipo, n, f"{m1} / {m2}", menor.valor, maior.valor, meta)
    valores = [s.valor1 for s in itens]
    fmt = kg if tipo == "peso" else str
    return ResumoSinal(tipo, n, fmt(round(sum(valores) / n)), fmt(min(valores)), fmt(max(valores)), meta)
