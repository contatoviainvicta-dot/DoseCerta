"""Inteligência de Adesão: três indicadores calculados só com os registros feitos no app.

- Adesão: das doses programadas, quantas foram registradas (registrar não confirma que foi tomada).
- Pontualidade: das doses registradas, quantas ficaram dentro da janela do horário (1 hora antes ou depois).
- Continuidade: dos dias monitorados, em quantos todas as doses foram registradas.

São números de registro, não uma avaliação clínica.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from core.config import ATRASO_AVISO_MIN
from services.adesao import Adesao, DiaAdesao, Registro

JANELA_MIN = ATRASO_AVISO_MIN          # dentro do horário = até 1 hora antes ou depois
REFERENCIA = 80                        # linha de referência usual (80%) nos gráficos

NOMES = {"adesao": "Adesão", "pontualidade": "Pontualidade", "continuidade": "Continuidade"}
EXPLICA = {
    "adesao": "doses programadas que foram registradas",
    "pontualidade": f"doses registradas até {JANELA_MIN // 60} hora antes ou depois do horário",
    "continuidade": "dias com todas as doses registradas",
}


def _pct(parte: int, total: int) -> int | None:
    return round(parte / total * 100) if total else None


def no_horario(r: Registro) -> bool:
    return r.tomada and abs(r.atraso_min or 0) <= JANELA_MIN


@dataclass
class Bloco:
    inicio: date
    fim: date
    adesao: int | None
    pontualidade: int | None
    continuidade: int | None


@dataclass
class Indicadores:
    periodo_dias: int                  # período pedido (7, 30 ou 90)
    dias_monitorados: int              # dias com doses programadas desde o início do uso
    programadas: int = 0
    registradas: int = 0
    no_horario: int = 0
    atrasadas: int = 0                 # registradas mais de 1 hora depois
    adiantadas: int = 0                # registradas mais de 1 hora antes
    recusadas: int = 0                 # a pessoa avisou que não ia tomar (com o motivo)
    dias_completos: int = 0
    dias_sem_registro: int = 0
    maior_sequencia: int = 0           # maior número de dias seguidos com todas as doses
    blocos: list[Bloco] = field(default_factory=list)
    diario: bool = False               # blocos de 1 dia (período de 7 dias) ou de 1 semana

    @property
    def sem_registro(self) -> int:
        return self.programadas - self.registradas - self.recusadas

    @property
    def adesao(self) -> int | None:
        return _pct(self.registradas, self.programadas)

    @property
    def pontualidade(self) -> int | None:
        return _pct(self.no_horario, self.registradas)

    @property
    def continuidade(self) -> int | None:
        return _pct(self.dias_completos, self.dias_monitorados)

    @property
    def tem_dados(self) -> bool:
        return self.programadas > 0

    @property
    def periodo_incompleto(self) -> bool:
        return 0 < self.dias_monitorados < self.periodo_dias

    def valor(self, chave: str) -> int | None:
        return getattr(self, chave)


def _resumo(dias: list[DiaAdesao], registros: list[Registro]) -> tuple[int | None, int | None, int | None]:
    feitas = [r for r in registros if r.tomada]
    return (_pct(len(feitas), len(registros)), _pct(sum(no_horario(r) for r in feitas), len(feitas)),
            _pct(sum(d.completo for d in dias), len(dias)))


def _semanas(dias: list[DiaAdesao]) -> list[list[DiaAdesao]]:
    """Blocos de 7 dias contados a partir de ontem; sobra de 1-2 dias entra no bloco seguinte."""
    blocos, atual = [], []
    for d in reversed(dias):
        atual.append(d)
        if (atual[0].data - d.data).days >= 6:
            blocos.append(atual)
            atual = []
    if atual:
        if len(atual) < 3 and blocos:
            blocos[-1].extend(atual)
        else:
            blocos.append(atual)
    return [sorted(b, key=lambda d: d.data) for b in reversed(blocos)]


def calcular(adesao: Adesao, periodo_dias: int) -> Indicadores:
    regs = adesao.registros
    feitas = [r for r in regs if r.tomada]
    ind = Indicadores(
        periodo_dias=periodo_dias, dias_monitorados=len(adesao.dias), programadas=len(regs), registradas=len(feitas),
        no_horario=sum(no_horario(r) for r in feitas),
        atrasadas=sum((r.atraso_min or 0) > JANELA_MIN for r in feitas),
        adiantadas=sum((r.atraso_min or 0) < -JANELA_MIN for r in feitas),
        recusadas=sum(r.recusada for r in regs),
        dias_completos=adesao.dias_completos,
        dias_sem_registro=sum(d.feitas == 0 and d.recusadas == 0 for d in adesao.dias),
        diario=periodo_dias <= 7,
    )
    seq = 0
    for d in adesao.dias:                      # dias consecutivos (dias sem doses programadas não quebram)
        seq = seq + 1 if d.completo else 0
        ind.maior_sequencia = max(ind.maior_sequencia, seq)

    grupos = [[d] for d in adesao.dias] if ind.diario else _semanas(adesao.dias)
    for g in grupos:
        ini, fim = g[0].data, g[-1].data
        a, p, c = _resumo(g, [r for r in regs if ini <= r.data <= fim])
        ind.blocos.append(Bloco(ini, fim, a, p, c))
    return ind


# ---------------------------------------------------------------- quem registrou
def rotulo_autor(por: str | None, via: str | None, nomes: dict[str, str]) -> str:
    if not por:
        return "Sem informação"
    quem = nomes.get(por, "Outra pessoa")
    return f"{quem} (Telegram)" if via == "telegram" else quem


def quem_registrou(registros: list[Registro], sinais: list, nomes: dict[str, str]) -> list[tuple[str, int, int]]:
    """[(quem, doses registradas (tomadas ou recusadas), medidas registradas)], do maior para o menor."""
    doses = Counter(rotulo_autor(r.por, r.via, nomes) for r in registros if r.tomada or r.recusada)
    medidas = Counter(rotulo_autor(s.registrado_por, s.registrado_via, nomes) for s in sinais)
    todos = set(doses) | set(medidas)
    return sorted(((q, doses[q], medidas[q]) for q in todos),
                  key=lambda x: (x[0] == "Sem informação", -(x[1] + x[2]), x[0]))


# ---------------------------------------------------------------- painel de inteligência
@dataclass
class PorMedicamento:
    nome: str
    programadas: int
    registradas: int
    no_horario: int
    recusadas: int
    sem_registro: int
    atrasadas: int

    @property
    def adesao(self) -> int | None:
        return _pct(self.registradas, self.programadas)

    @property
    def pontualidade(self) -> int | None:
        return _pct(self.no_horario, self.registradas)


def por_medicamento(registros: list[Registro]) -> list[PorMedicamento]:
    """Uma linha por remédio, da menor para a maior adesão."""
    grupos: dict[str, list[Registro]] = {}
    for r in registros:
        grupos.setdefault(r.med.id, []).append(r)
    saida = []
    for regs in grupos.values():
        feitas = [r for r in regs if r.tomada]
        saida.append(PorMedicamento(
            nome=regs[0].med.nome_completo, programadas=len(regs), registradas=len(feitas),
            no_horario=sum(no_horario(r) for r in feitas), recusadas=sum(r.recusada for r in regs),
            sem_registro=sum(r.sem_registro for r in regs),
            atrasadas=sum((r.atraso_min or 0) > JANELA_MIN for r in feitas)))
    return sorted(saida, key=lambda m: (m.adesao if m.adesao is not None else 101, m.nome))


@dataclass
class PorHorario:
    horario: str
    programadas: int
    atrasadas: int          # registradas mais de 1 hora depois
    sem_registro: int

    @property
    def problemas(self) -> int:
        return self.atrasadas + self.sem_registro


def por_horario(registros: list[Registro]) -> list[PorHorario]:
    """Horários com mais atrasos e doses sem registro (os piores primeiro; só os que têm algum)."""
    grupos: dict[str, list[Registro]] = {}
    for r in registros:
        grupos.setdefault(r.horario, []).append(r)
    saida = [PorHorario(h, len(regs), sum(r.tomada and (r.atraso_min or 0) > JANELA_MIN for r in regs),
                        sum(r.sem_registro for r in regs)) for h, regs in grupos.items()]
    return sorted((x for x in saida if x.problemas), key=lambda x: (-x.problemas, x.horario))


@dataclass
class PorAutor:
    quem: str
    doses: int              # doses marcadas como tomadas
    no_horario: int
    recusas: int
    medidas: int

    @property
    def pontualidade(self) -> int | None:
        return _pct(self.no_horario, self.doses)


def por_autor(registros: list[Registro], sinais: list, nomes: dict[str, str]) -> list[PorAutor]:
    """Comparação entre os registros do paciente e dos cuidadores."""
    tabela: dict[str, PorAutor] = {}

    def linha(quem: str) -> PorAutor:
        return tabela.setdefault(quem, PorAutor(quem, 0, 0, 0, 0))

    for r in registros:
        if r.tomada:
            x = linha(rotulo_autor(r.por, r.via, nomes))
            x.doses += 1
            x.no_horario += no_horario(r)
        elif r.recusada:
            linha(rotulo_autor(r.por, r.via, nomes)).recusas += 1
    for s in sinais:
        linha(rotulo_autor(s.registrado_por, s.registrado_via, nomes)).medidas += 1
    return sorted(tabela.values(), key=lambda a: (a.quem == "Sem informação", -(a.doses + a.recusas + a.medidas)))


def nao_registradas_por_dia(registros: list[Registro]) -> list[tuple[date, list[Registro], list[Registro]]]:
    """[(dia, doses sem registro, doses recusadas)] dos dias que tiveram alguma, do mais recente."""
    dias: dict[date, tuple[list, list]] = {}
    for r in registros:
        if r.sem_registro:
            dias.setdefault(r.data, ([], []))[0].append(r)
        elif r.recusada:
            dias.setdefault(r.data, ([], []))[1].append(r)
    return [(d, *dias[d]) for d in sorted(dias, reverse=True)]
