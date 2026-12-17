"""Monta as doses do dia e calcula o status de cada uma."""
from __future__ import annotations

from datetime import date, datetime

from core.config import ATRASO_AVISO_MIN
from core.modelos import Dose, Medicamento
from core.tempo import agora, minutos, para_data, para_datetime

TURNOS = [("Manhã", "light_mode"), ("Tarde", "wb_twilight"), ("Noite", "dark_mode")]


def turno_de(horario: str) -> str:
    m = minutos(horario)
    return "Manhã" if m < 12 * 60 else "Tarde" if m < 18 * 60 else "Noite"


def status_dose(horario: str, tomado_em: datetime | None, momento: datetime | None = None) -> str:
    if tomado_em:
        return "tomada"
    momento = momento or agora()
    atual, previsto = momento.hour * 60 + momento.minute, minutos(horario)
    if atual >= previsto + ATRASO_AVISO_MIN:
        return "atrasada"
    return "agora" if atual >= previsto else "pendente"


def mapa_tomadas(linhas: list[dict]) -> dict[tuple[str, str, str], datetime]:
    """(medicamento_id, data ISO, horário) -> quando foi tomada."""
    return {(str(l["medicamento_id"]), str(l["data"])[:10], l["horario"]): para_datetime(l["tomado_em"]) for l in linhas}


def doses_do_dia(meds: list[Medicamento], tomadas: dict, dia: date, momento: datetime | None = None) -> list[Dose]:
    doses = []
    for m in meds:
        if m.desde and m.desde > dia:
            continue
        for h in m.horarios:
            t = tomadas.get((m.id, dia.isoformat(), h))
            doses.append(Dose(med=m, horario=h, tomado_em=t, status=status_dose(h, t, momento)))
    return sorted(doses, key=lambda d: (d.horario, d.med.nome))


def resumo(doses: list[Dose]) -> tuple[int, int, int]:
    total = len(doses)
    feitas = sum(d.tomada for d in doses)
    return feitas, total, round(feitas / total * 100) if total else 0


def atrasadas(doses: list[Dose]) -> list[Dose]:
    return [d for d in doses if d.status == "atrasada"]


def esperadas_no_dia(meds: list[Medicamento], dia: date) -> list[tuple[str, str]]:
    return [(m.id, h) for m in meds if not (m.desde and m.desde > para_data(dia)) for h in m.horarios]
