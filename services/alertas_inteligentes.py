"""Alertas inteligentes para o paciente e os cuidadores.

São apenas informativos: mostram o que os registros indicam, sem sugerir mudança de dose,
suspensão ou qualquer conduta. A decisão é sempre do médico.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from core.config import ESTOQUE_DIAS_VERMELHO, META_PRESSAO
from core.modelos import Dose, Medicamento, SinalVital, plural
from services import indicadores
from services.adesao import Registro
from services.estoque import analisar

AVISO = "Alertas informativos. Converse com o médico antes de qualquer mudança no tratamento."
DIAS_RECORRENCIA = 7        # olha os últimos 7 dias completos
MIN_RECORRENCIA = 3         # mesmo remédio e horário com atraso ou sem registro 3 vezes ou mais
DIAS_TERMINO = 2            # tratamento com prazo que termina em até 2 dias
DIAS_PRESSAO = 7           # medidas de pressão dos últimos 7 dias


@dataclass
class Alerta:
    tipo: str               # "pendentes" | "recorrente" | "estoque" | "termino" | "pressao"
    titulo: str
    detalhe: str
    nivel: str = "wa"       # prioridade: "bad" vermelho (atenção prioritária) | "wa" amarelo (atenção ou conferência)
    #                         | "info" azul (informação e lembrete)


PRIORIDADE = {"bad": 0, "wa": 1, "info": 2}
NOMES_NIVEL = {"bad": "prioritário", "wa": "atenção", "info": "informação"}


def doses_pendentes(doses: list[Dose]) -> Alerta | None:
    late = [d for d in doses if d.status == "atrasada"]
    if not late:
        return None
    titulo = ("1 dose pendente há mais de 1 hora" if len(late) == 1
              else f"{len(late)} doses pendentes há mais de 1 hora")
    return Alerta("pendentes", titulo, ", ".join(f"{d.med.nome_completo} ({d.horario})" for d in late), "bad")


def atrasos_recorrentes(registros: list[Registro], hoje_: date) -> list[Alerta]:
    """Mesmo remédio e horário com atraso (> 1 h) ou sem registro várias vezes na última semana."""
    desde = hoje_ - timedelta(days=DIAS_RECORRENCIA)
    contagem: dict[tuple[str, str], list[Registro]] = {}
    for r in registros:
        if r.data < desde or r.data >= hoje_:
            continue
        if r.sem_registro or (r.tomada and (r.atraso_min or 0) > indicadores.JANELA_MIN):
            contagem.setdefault((r.med.id, r.horario), []).append(r)
    alertas = []
    for (_, horario), regs in sorted(contagem.items(), key=lambda x: (-len(x[1]), x[0][1])):
        if len(regs) < MIN_RECORRENCIA:
            continue
        sem = sum(r.sem_registro for r in regs)
        partes = []
        if len(regs) - sem:
            partes.append(f"{len(regs) - sem} com atraso")
        if sem:
            partes.append(f"{sem} sem registro")
        alertas.append(Alerta("recorrente", f"Atrasos recorrentes: {regs[0].med.nome_completo} das {horario}",
                              f"{len(regs)} vezes nos últimos {DIAS_RECORRENCIA} dias ({' e '.join(partes)})."))
    return alertas


def termino(meds: list[Medicamento], hoje_: date) -> list[Alerta]:
    """Remédio acabando (estoque) ou tratamento com prazo terminando."""
    alertas = []
    for m in meds:
        info = analisar(m)
        if info.dias is not None and info.dias <= ESTOQUE_DIAS_VERMELHO and info.alerta:
            alertas.append(Alerta("estoque", f"{m.nome_completo} está acabando", info.texto + ".",
                                  "bad" if info.dias <= 0 else "wa"))   # vermelho só quando acaba hoje
        faltam = m.dias_restantes(hoje_)
        if faltam is not None and 0 <= faltam <= DIAS_TERMINO:
            quando = "termina hoje" if faltam == 0 else "termina amanhã" if faltam == 1 else f"termina em {faltam} dias"
            alertas.append(Alerta("termino", f"Tratamento de {m.nome_completo} {quando}",
                                  f"Último dia cadastrado: {m.ate:%d/%m}.", "info"))
    return alertas


def pressao_fora(sinais: list[SinalVital], agora_) -> Alerta | None:
    """Medidas recentes de pressão fora da referência cadastrada no app."""
    desde = agora_ - timedelta(days=DIAS_PRESSAO)
    recentes = [s for s in sinais if s.tipo == "pressao" and s.medido_em >= desde]
    fora = [s for s in recentes if s.na_meta is False]
    if not fora:
        return None
    ult = max(fora, key=lambda s: s.medido_em)
    return Alerta("pressao", "Pressão arterial fora da referência",
                  f"{len(fora)} de {plural(len(recentes), 'medida')} nos últimos {DIAS_PRESSAO} dias fora da referência "
                  f"(abaixo de {META_PRESSAO[0]}/{META_PRESSAO[1]} mmHg). "
                  f"Última fora: {ult.valor} em {ult.medido_em:%d/%m às %H:%M}.")


def rodizio(meds: list[Medicamento], aplicacoes: list, agora_) -> list[Alerta]:
    """Aplicação recente no mesmo local e lado antes do intervalo cadastrado no protocolo."""
    from services import injecoes
    alertas = []
    for m in meds:
        recentes = [(a, b) for a, b in injecoes.repeticoes(m, aplicacoes)
                    if a.aplicado_em >= agora_ - timedelta(days=DIAS_RECORRENCIA)]
        if recentes:
            a, b = recentes[-1]
            dias = (a.aplicado_em.date() - b.aplicado_em.date()).days
            alertas.append(Alerta(
                "rodizio", f"Rodízio de locais: {m.nome_completo}",
                f"{a.onde} recebeu aplicações em {b.aplicado_em:%d/%m} e {a.aplicado_em:%d/%m} "
                f"({'no mesmo dia' if dias == 0 else f'{dias} dias de diferença'}). "
                f"O intervalo cadastrado é de {m.rotacao_dias} dias."))
    return alertas


def seguranca(pendentes: list) -> Alerta | None:
    """Sinais do verificador de segurança ainda não conferidos com um profissional."""
    if not pendentes:
        return None
    n = len(pendentes)
    nomes = list(dict.fromkeys(m for s in pendentes for m in s.meds))
    return Alerta("seguranca", "1 ponto para conferir com o profissional" if n == 1
                  else f"{n} pontos para conferir com o profissional",
                  f"Envolve: {', '.join(nomes[:4])}{'…' if len(nomes) > 4 else ''}. "
                  "Veja em Remédios › Segurança dos medicamentos.")


def calcular(doses: list[Dose], registros: list[Registro], meds: list[Medicamento], sinais: list[SinalVital],
             hoje_: date, agora_, aplicacoes: list | None = None, conferir: list | None = None) -> list[Alerta]:
    alertas = [doses_pendentes(doses), *atrasos_recorrentes(registros, hoje_), *termino(meds, hoje_),
               pressao_fora(sinais, agora_), *rodizio(meds, aplicacoes or [], agora_), seguranca(conferir or [])]
    return sorted((a for a in alertas if a), key=lambda a: PRIORIDADE.get(a.nivel, 1))   # vermelho, amarelo, azul
