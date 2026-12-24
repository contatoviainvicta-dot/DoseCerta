"""Diário de sintomas e efeitos adversos.

Os sintomas aparecem lado a lado com os medicamentos em uso e as doses registradas,
só para organizar a informação: o app não afirma que um remédio causou o sintoma.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from core.config import DURACOES_SINTOMA, FUSO
from core.modelos import Medicamento
from core.tempo import para_datetime

AVISO = ("Os sintomas aparecem ao lado dos medicamentos e dos horários das doses só para organizar as "
         "informações. Isso não indica que um medicamento causou o sintoma: a avaliação é do médico.")
HORAS_CONTEXTO = 24          # doses mostradas junto de cada sintoma: as das 24 horas anteriores
SEPARADOR = "; "


@dataclass
class DoseContexto:
    """Uma dose programada nas horas antes do sintoma."""
    med: str
    data: date
    horario: str
    tomado_em: datetime | None = None
    recusa: str | None = None

    @property
    def texto(self) -> str:
        quando = f"{self.data:%d/%m} {self.horario}"
        if self.tomado_em:
            return f"{quando} {self.med}: registrada às {self.tomado_em.astimezone(FUSO):%H:%M}"
        if self.recusa:
            return f"{quando} {self.med}: marcada como não tomada ({self.recusa})"
        return f"{quando} {self.med}: sem registro"


@dataclass
class Sintoma:
    id: str
    sintoma: str
    intensidade: int
    inicio: datetime
    duracao: str = ""
    observacao: str = ""
    medicamentos: list[str] = field(default_factory=list)
    registrado_por: str | None = None
    registrado_via: str | None = None
    contexto: list[DoseContexto] = field(default_factory=list)

    @classmethod
    def de_dict(cls, d: dict) -> "Sintoma":
        meds = [m.strip() for m in (d.get("medicamentos") or "").split(SEPARADOR) if m.strip()]
        return cls(id=str(d["id"]), sintoma=d["sintoma"], intensidade=int(d["intensidade"]),
                   inicio=para_datetime(d["inicio"]).astimezone(FUSO), duracao=d.get("duracao") or "",
                   observacao=d.get("observacao") or "", medicamentos=meds,
                   registrado_por=str(d["registrado_por"]) if d.get("registrado_por") else None,
                   registrado_via=d.get("registrado_via"))

    @property
    def nome_duracao(self) -> str:
        return DURACOES_SINTOMA.get(self.duracao, "Não informada")


def em_uso(meds: list[Medicamento], dia: date) -> list[str]:
    """Nomes dos medicamentos da rotina neste dia."""
    return sorted(m.nome_completo for m in meds if m.vigente_em(dia) and m.horarios)


def dados(sintoma: str, intensidade: int, inicio: datetime, duracao: str, observacao: str,
          medicamentos: list[str]) -> dict:
    return {"sintoma": sintoma.strip()[:60], "intensidade": int(intensidade), "inicio": inicio,
            "duracao": duracao, "observacao": observacao.strip()[:500],
            "medicamentos": SEPARADOR.join(medicamentos)[:1000]}


def listar(repo, desde: datetime) -> list[Sintoma] | None:
    """None = arquivo database/17_sintomas.sql ainda não rodado."""
    try:
        return [Sintoma.de_dict(s) for s in repo.listar_sintomas(desde)]
    except Exception:
        return None


def contexto(s: Sintoma, meds: list[Medicamento], tomadas: dict, recusas: dict) -> list[DoseContexto]:
    """Doses programadas nas 24 horas antes do sintoma e o que foi registrado em cada uma."""
    ini = s.inicio - timedelta(hours=HORAS_CONTEXTO)
    saida = []
    for dia in sorted({ini.date(), s.inicio.date()}):
        for m in meds:
            if not m.programado_em(dia):
                continue
            for h in m.horarios:
                hh, mm = map(int, h.split(":"))
                previsto = datetime(dia.year, dia.month, dia.day, hh, mm, tzinfo=FUSO)
                if not ini <= previsto <= s.inicio:
                    continue
                k = (m.id, dia.isoformat(), h)
                rec = recusas.get(k)
                saida.append(DoseContexto(m.nome_completo, dia, h, tomadas.get(k), rec["motivo"] if rec else None))
    return sorted(saida, key=lambda c: (c.data, c.horario, c.med))


def com_contexto(lista: list[Sintoma], meds: list[Medicamento], tomadas: dict, recusas: dict) -> list[Sintoma]:
    for s in lista:
        s.contexto = contexto(s, meds, tomadas, recusas)
    return lista


@dataclass
class ResumoSintoma:
    sintoma: str
    vezes: int
    media: float
    maior: int
    ultimo: datetime


def resumo(lista: list[Sintoma]) -> list[ResumoSintoma]:
    grupos: dict[str, list[Sintoma]] = {}
    for s in lista:
        grupos.setdefault(s.sintoma.strip().capitalize(), []).append(s)
    saida = [ResumoSintoma(nome, len(g), round(sum(x.intensidade for x in g) / len(g), 1),
                           max(x.intensidade for x in g), max(x.inicio for x in g)) for nome, g in grupos.items()]
    return sorted(saida, key=lambda r: (-r.vezes, r.sintoma))
