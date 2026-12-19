"""Resumo dos sinais vitais para relatórios."""
from __future__ import annotations

from dataclasses import dataclass

from core.modelos import SinalVital


@dataclass
class ResumoSinal:
    tipo: str                 # "pressao" | "glicemia"
    medidas: int
    media: str
    menor: str
    maior: str
    na_meta: int              # % das medidas dentro da meta

    @property
    def nome(self) -> str:
        return "Pressão" if self.tipo == "pressao" else "Glicemia"

    @property
    def unidade(self) -> str:
        return "mmHg" if self.tipo == "pressao" else "mg/dL"


def resumir(sinais: list[SinalVital], tipo: str) -> ResumoSinal | None:
    itens = [s for s in sinais if s.tipo == tipo]
    if not itens:
        return None
    n = len(itens)
    meta = round(sum(s.na_meta for s in itens) / n * 100)
    if tipo == "pressao":
        m1 = round(sum(s.valor1 for s in itens) / n)
        m2 = round(sum((s.valor2 or 0) for s in itens) / n)
        menor = min(itens, key=lambda s: (s.valor1, s.valor2 or 0))
        maior = max(itens, key=lambda s: (s.valor1, s.valor2 or 0))
        return ResumoSinal(tipo, n, f"{m1} / {m2}", menor.valor, maior.valor, meta)
    valores = [s.valor1 for s in itens]
    return ResumoSinal(tipo, n, str(round(sum(valores) / n)), str(min(valores)), str(max(valores)), meta)
