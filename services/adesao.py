"""Adesão ao tratamento nos últimos dias."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from core.config import ATRASO_AVISO_MIN, DIAS_RELATORIO, FUSO
from core.modelos import Medicamento
from core.tempo import minutos
from services.agenda import esperadas_no_dia


@dataclass
class DiaAdesao:
    data: date
    esperadas: int
    feitas: int
    recusadas: int = 0

    @property
    def completo(self) -> bool:
        return self.feitas >= self.esperadas


@dataclass
class Registro:
    """Uma dose programada no período, tomada ou não."""
    data: date
    horario: str
    med: Medicamento
    tomado_em: datetime | None = None
    atraso_min: int | None = None          # negativo = registrada antes do horário
    por: str | None = None                 # id de quem registrou (None = sem informação)
    via: str | None = None                 # "app" | "telegram"
    recusa: str | None = None              # motivo, se a pessoa avisou que não ia tomar
    recusa_obs: str = ""

    @property
    def tomada(self) -> bool:
        return self.tomado_em is not None

    @property
    def recusada(self) -> bool:
        return self.recusa is not None and not self.tomada

    @property
    def sem_registro(self) -> bool:
        return not self.tomada and not self.recusada


@dataclass
class AdesaoRemedio:
    """Resumo de um remédio no período."""
    med: Medicamento
    esperadas: int = 0
    tomadas: int = 0
    recusadas: int = 0
    atrasadas: int = 0              # tomadas com mais de 1 hora de atraso
    esquecidas_por_horario: Counter = field(default_factory=Counter)

    @property
    def esquecidas(self) -> int:
        """Doses sem nenhum registro (nem tomada, nem recusa)."""
        return self.esperadas - self.tomadas - self.recusadas

    @property
    def percentual(self) -> int | None:
        return round(self.tomadas / self.esperadas * 100) if self.esperadas else None


@dataclass
class Adesao:
    dias: list[DiaAdesao] = field(default_factory=list)
    percentual: int | None = None
    esquecidas_por_remedio: dict[str, int] = field(default_factory=dict)
    por_remedio: list[AdesaoRemedio] = field(default_factory=list)
    esquecidas_por_horario: dict[str, int] = field(default_factory=dict)
    atrasadas: int = 0
    registros: list[Registro] = field(default_factory=list)

    @property
    def dias_completos(self) -> int:
        return sum(d.completo for d in self.dias)

    @property
    def esperadas(self) -> int:
        return sum(d.esperadas for d in self.dias)

    @property
    def tomadas(self) -> int:
        return sum(d.feitas for d in self.dias)

    @property
    def recusadas(self) -> int:
        return sum(d.recusadas for d in self.dias)

    @property
    def esquecidas(self) -> int:
        return sum(d.esperadas - d.feitas - d.recusadas for d in self.dias)

    def por_semana(self) -> list[tuple[date, date, int]]:
        """Blocos de 7 dias (do mais antigo ao mais recente): início, fim e % de doses tomadas."""
        blocos, atual = [], []
        for d in reversed(self.dias):
            atual.append(d)
            if (atual[0].data - d.data).days >= 6:
                blocos.append(atual)
                atual = []
        if atual:
            if len(atual) < 3 and blocos:       # sobra de 1-2 dias entra na semana seguinte
                blocos[-1].extend(atual)
            else:
                blocos.append(atual)
        saida = []
        for b in reversed(blocos):
            esp = sum(d.esperadas for d in b)
            saida.append((b[-1].data, b[0].data, round(sum(d.feitas for d in b) / esp * 100) if esp else 0))
        return saida


def _atraso_min(dia: date, horario: str, tomado_em: datetime) -> int:
    previsto = datetime.combine(dia, datetime.min.time(), FUSO) + timedelta(minutes=minutos(horario))
    return int((tomado_em - previsto).total_seconds() // 60)


def autores_das_doses(linhas: list[dict]) -> dict[tuple[str, str, str], tuple[str | None, str | None]]:
    """(medicamento_id, data ISO, horário) -> (quem registrou, por onde)."""
    return {(str(l["medicamento_id"]), str(l["data"])[:10], l["horario"]):
            (str(l["registrado_por"]) if l.get("registrado_por") else None, l.get("registrado_via"))
            for l in linhas}


def calcular(meds: list[Medicamento], tomadas: dict, hoje: date, iniciado_em: date | None,
             n_dias: int = DIAS_RELATORIO, autores: dict | None = None, recusas: dict | None = None) -> Adesao:
    """Considera só dias completos (até ontem) e a partir do início do uso do app."""
    por_med = {m.id: AdesaoRemedio(m) for m in meds}
    dias, falhas, horarios = [], Counter(), Counter()
    atrasadas = 0
    registros: list[Registro] = []
    autores = autores or {}
    recusas = recusas or {}
    for i in range(n_dias, 0, -1):
        dia = hoje - timedelta(days=i)
        if iniciado_em and dia < iniciado_em:
            continue
        esperadas = esperadas_no_dia(meds, dia)
        if not esperadas:
            continue
        feitas = recusadas = 0
        for med_id, h in esperadas:
            r = por_med[med_id]
            r.esperadas += 1
            chave = (med_id, dia.isoformat(), h)
            t = tomadas.get(chave)
            atraso = _atraso_min(dia, h, t) if t else None
            por, via = autores.get(chave, (None, None))
            rec = None if t else recusas.get(chave)
            if rec:
                por, via = (str(rec["registrado_por"]) if rec.get("registrado_por") else None), rec.get("registrado_via")
            registros.append(Registro(dia, h, r.med, t, atraso, por, via,
                                      rec["motivo"] if rec else None, (rec or {}).get("observacao") or ""))
            if t:
                feitas += 1
                r.tomadas += 1
                if atraso > ATRASO_AVISO_MIN:
                    r.atrasadas += 1
                    atrasadas += 1
            elif rec:
                recusadas += 1
                r.recusadas += 1
            else:
                falhas[r.med.nome] += 1
                horarios[h] += 1
                r.esquecidas_por_horario[h] += 1
        dias.append(DiaAdesao(dia, len(esperadas), feitas, recusadas))
    total = sum(d.esperadas for d in dias)
    pct = round(sum(d.feitas for d in dias) / total * 100) if total else None
    lista = sorted((r for r in por_med.values() if r.esperadas),
                   key=lambda r: (r.percentual if r.percentual is not None else 101, r.med.nome))
    return Adesao(dias=dias, percentual=pct, esquecidas_por_remedio=dict(falhas), por_remedio=lista,
                  esquecidas_por_horario=dict(sorted(horarios.items())), atrasadas=atrasadas, registros=registros)
