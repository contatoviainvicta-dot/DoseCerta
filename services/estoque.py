"""Quanto dura cada caixa e quando avisar."""
from __future__ import annotations

from dataclasses import dataclass

from core.config import ESTOQUE_DIAS_AMARELO, ESTOQUE_DIAS_VERMELHO
from core.modelos import Medicamento, plural
from core.tempo import hoje


@dataclass
class InfoEstoque:
    dias: int | None
    nivel: str          # "ok" | "atencao" | "critico"
    percentual: int
    texto: str

    @property
    def alerta(self) -> bool:
        return self.nivel != "ok"


def analisar(m: Medicamento) -> InfoEstoque:
    uso = m.uso_diario
    dias = m.estoque // uso if uso else None
    if dias is None:
        nivel = "ok"
    elif dias <= ESTOQUE_DIAS_VERMELHO:
        nivel = "critico"
    elif dias <= ESTOQUE_DIAS_AMARELO:
        nivel = "atencao"
    else:
        nivel = "ok"
    pct = min(100, round(m.estoque / (m.caixa or 1) * 100))
    faltam = m.dias_restantes(hoje())
    if faltam is not None and dias is not None and dias >= faltam:
        # tratamento com prazo: a caixa dá até o último dia, então não precisa comprar
        return InfoEstoque(dias=dias, nivel="ok", percentual=pct, texto="Dá até o fim do tratamento")
    if nivel == "ok":
        texto = "Sem horários definidos" if dias is None else f"Estoque para {dias} dias"
    else:
        acaba = "Acaba hoje" if dias == 0 else "Acaba amanhã" if dias == 1 else f"Acaba em {dias} dias"
        texto = f"Restam {plural(m.estoque, m.unidade)} · {acaba}"
    return InfoEstoque(dias=dias, nivel=nivel, percentual=pct, texto=texto)


def precisam_reposicao(meds: list[Medicamento]) -> list[Medicamento]:
    return [m for m in meds if analisar(m).alerta]


def ordenar_por_urgencia(meds: list[Medicamento]) -> list[tuple[Medicamento, InfoEstoque]]:
    itens = [(m, analisar(m)) for m in meds]
    return sorted(itens, key=lambda x: (x[1].dias if x[1].dias is not None else 10**9, x[0].nome))
