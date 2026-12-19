"""Tratamentos com prazo que já terminaram (ex.: antibiótico) e como repeti-los."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from core.modelos import Medicamento

DIAS_HISTORICO = 180          # mostra os concluídos dos últimos 6 meses


def _chave(m: Medicamento) -> tuple[str, str]:
    return m.nome.strip().lower(), m.dose.strip().lower()


def concluidos(terminados: list[Medicamento], ativos: list[Medicamento]) -> list[Medicamento]:
    """Um item por remédio (o mais recente) e só os que não estão em uso de novo."""
    em_uso = {_chave(m) for m in ativos}
    vistos, saida = set(), []
    for m in sorted(terminados, key=lambda m: m.ate or date.min, reverse=True):
        k = _chave(m)
        if k in em_uso or k in vistos:
            continue
        vistos.add(k)
        saida.append(m)
    return saida


def duracao(m: Medicamento) -> int:
    """Quantos dias o tratamento durou (7 se não der para saber)."""
    if m.ate and m.desde and m.ate >= m.desde:
        return (m.ate - m.desde).days + 1
    return 7


def periodo(m: Medicamento) -> str:
    n = duracao(m)
    inicio = f"{m.desde:%d/%m} a " if m.desde else "até "
    return f"{inicio}{m.ate:%d/%m/%Y} · {n} {'dia' if n == 1 else 'dias'}"


def modelo_repeticao(m: Medicamento, dia: date) -> Medicamento:
    """Cópia para cadastrar de novo: começa hoje, com a mesma duração e o que sobrou em casa."""
    return replace(m, id="", desde=dia, ate=dia + timedelta(days=duracao(m) - 1))
