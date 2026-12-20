"""Calendário do tratamento: o que acontece em cada dia.

Junta, por dia: doses programadas (seguindo a frequência de cada remédio), consultas,
exames e vacinas, início e fim de tratamentos, previsão de quando o estoque acaba e as
medições de sinais vitais.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from core.config import FUSO
from core.modelos import Consulta, Dose, Medicamento, SinalVital
from services.agenda import doses_do_dia

ICONES = {"remedio": "💊", "consulta": "🩺", "retorno": "🩺", "exame": "🧪", "vacina": "💉", "estoque": "📦",
          "inicio": "▶️", "fim": "🏁", "medicao": "❤️", "sintoma": "🤒"}
LEGENDA = [("💊", "Remédio que não é de todo dia"), ("🩺", "Consulta ou retorno"), ("🧪", "Exame"),
           ("💉", "Vacina"), ("📦", "Estoque acaba (previsão)"), ("▶️", "Início de tratamento"),
           ("🏁", "Último dia de tratamento"), ("❤️", "Medição registrada"), ("🤒", "Sintoma registrado")]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
SEMANA_LONGA = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]


@dataclass
class DiaCalendario:
    data: date
    doses: list[Dose] = field(default_factory=list)
    sem_dose: list[Medicamento] = field(default_factory=list)   # em tratamento, mas sem dose neste dia
    compromissos: list[Consulta] = field(default_factory=list)
    inicios: list[Medicamento] = field(default_factory=list)
    fins: list[Medicamento] = field(default_factory=list)
    estoque_acaba: list[Medicamento] = field(default_factory=list)
    medicoes: list[SinalVital] = field(default_factory=list)
    sintomas: list = field(default_factory=list)

    @property
    def icones(self) -> list[str]:
        saida = []
        if any(not d.med.diario for d in self.doses):
            saida.append(ICONES["remedio"])
        saida += [ICONES.get(c.tipo, "🩺") for c in self.compromissos]
        if self.estoque_acaba:
            saida.append(ICONES["estoque"])
        if self.inicios:
            saida.append(ICONES["inicio"])
        if self.fins:
            saida.append(ICONES["fim"])
        if self.sintomas:
            saida.append(ICONES["sintoma"])
        if self.medicoes:
            saida.append(ICONES["medicao"])
        return list(dict.fromkeys(saida))        # sem repetir

    def situacao(self, hoje_: date, iniciado_em: date | None) -> str:
        """Para colorir o dia que já passou: "ok" (todas com registro), "falta" (alguma sem registro) ou ""."""
        if self.data >= hoje_ or not self.doses or not iniciado_em or self.data < iniciado_em:
            return ""
        return "falta" if self.sem_registro else "ok"

    @property
    def sem_registro(self) -> list[Dose]:
        return [d for d in self.doses if not d.tomada and not d.recusada]

    @property
    def vazio(self) -> bool:
        return not (self.doses or self.compromissos or self.inicios or self.fins or self.estoque_acaba
                    or self.medicoes or self.sintomas)


def grade(ano: int, mes: int) -> list[list[date]]:
    """Semanas do mês (domingo a sábado), com os dias do mês anterior e do seguinte para completar."""
    return calendar.Calendar(firstweekday=6).monthdatescalendar(ano, mes)


def montar(meds: list[Medicamento], ativos: list[Medicamento], tomadas: dict, recusas: dict,
           consultas: list[Consulta], sinais: list[SinalVital], inicio: date, fim: date,
           hoje_: date, agora_: datetime, sintomas: list | None = None) -> dict[date, DiaCalendario]:
    """meds = remédios do período (inclui os que terminaram); ativos = os de agora (previsão de estoque)."""
    dias = {inicio + timedelta(days=i): DiaCalendario(inicio + timedelta(days=i)) for i in range((fim - inicio).days + 1)}
    for d, dia in dias.items():
        if d < hoje_:
            momento = datetime.combine(d, time(23, 59), FUSO)          # o que não foi marcado ficou sem registro
        elif d > hoje_:
            momento = datetime.combine(d, time(0, 0), FUSO)            # tudo ainda programado
        else:
            momento = agora_
        dia.doses = doses_do_dia(meds, tomadas, d, momento=momento, recusas=recusas)
        dia.sem_dose = [m for m in meds if m.vigente_em(d) and not m.programado_em(d) and m.horarios]
    for m in meds:
        if m.desde in dias:
            dias[m.desde].inicios.append(m)
        if m.ate in dias:
            dias[m.ate].fins.append(m)
    for c in consultas:
        if c.data in dias:
            dias[c.data].compromissos.append(c)
    for s in sinais:
        d = s.medido_em.astimezone(FUSO).date()
        if d in dias:
            dias[d].medicoes.append(s)
    for x in sintomas or []:
        d = x.inicio.astimezone(FUSO).date()
        if d in dias:
            dias[d].sintomas.append(x)
    for m in ativos:
        n = m.dias_estoque(hoje_)
        if n is not None and n < 730:
            acaba = hoje_ + timedelta(days=n)
            if acaba in dias:
                dias[acaba].estoque_acaba.append(m)
    for dia in dias.values():
        dia.compromissos.sort(key=lambda c: c.hora or "99")
        dia.medicoes.sort(key=lambda s: s.medido_em)
        dia.sintomas.sort(key=lambda x: x.inicio)
    return dias


def situacao_ciclo(m: Medicamento, dia: date) -> str:
    """'Dia 5 de 21 do ciclo' ou 'Pausa: volta em 28/12' (só para tratamentos em ciclo)."""
    if m.frequencia != "ciclo" or not m.desde or dia < m.desde or not m.ciclo_uso:
        return ""
    total = m.ciclo_uso + (m.ciclo_pausa or 0)
    pos = (dia - m.desde).days % total
    if pos < m.ciclo_uso:
        return f"dia {pos + 1} de {m.ciclo_uso} do ciclo"
    volta = dia + timedelta(days=total - pos)
    if m.ate and volta > m.ate:
        return "pausa até o fim do tratamento"
    return f"pausa, volta em {volta:%d/%m}"


def titulo_mes(ano: int, mes: int) -> str:
    return f"{MESES[mes - 1].capitalize()} de {ano}"


def titulo_dia(d: date) -> str:
    return f"{SEMANA_LONGA[d.weekday()]}, {d.day} de {MESES[d.month - 1]}"
