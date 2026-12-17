"""Adesão ao tratamento nos últimos dias."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from core.config import DIAS_RELATORIO
from core.modelos import Medicamento
from services.agenda import esperadas_no_dia


@dataclass
class DiaAdesao:
    data: date
    esperadas: int
    feitas: int

    @property
    def completo(self) -> bool:
        return self.feitas >= self.esperadas


@dataclass
class Adesao:
    dias: list[DiaAdesao] = field(default_factory=list)
    percentual: int | None = None
    esquecidas_por_remedio: dict[str, int] = field(default_factory=dict)

    @property
    def dias_completos(self) -> int:
        return sum(d.completo for d in self.dias)

    @property
    def esquecidas(self) -> int:
        return sum(d.esperadas - d.feitas for d in self.dias)


def calcular(meds: list[Medicamento], tomadas: dict, hoje: date, iniciado_em: date | None,
             n_dias: int = DIAS_RELATORIO) -> Adesao:
    """Considera só dias completos (até ontem) e a partir do início do uso do app."""
    nomes = {m.id: m.nome for m in meds}
    dias, falhas = [], Counter()
    for i in range(n_dias, 0, -1):
        dia = hoje - timedelta(days=i)
        if iniciado_em and dia < iniciado_em:
            continue
        esperadas = esperadas_no_dia(meds, dia)
        if not esperadas:
            continue
        feitas = 0
        for med_id, h in esperadas:
            if (med_id, dia.isoformat(), h) in tomadas:
                feitas += 1
            else:
                falhas[nomes[med_id]] += 1
        dias.append(DiaAdesao(dia, len(esperadas), feitas))
    total = sum(d.esperadas for d in dias)
    pct = round(sum(d.feitas for d in dias) / total * 100) if total else None
    return Adesao(dias=dias, percentual=pct, esquecidas_por_remedio=dict(falhas))
