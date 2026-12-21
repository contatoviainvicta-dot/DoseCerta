"""Resumo de um paciente para a tela Início e para a Central de cuidados.

Tudo passa pelo repositório protegido: o que a pessoa não pode ver simplesmente não entra.
"""
from __future__ import annotations

from datetime import timedelta

from core.modelos import Dose, Medicamento, Perfil, SinalVital
from core.tempo import agora, hoje, para_data
from services import alertas_inteligentes, injecoes, seguranca
from services import autorizador as az
from services.adesao import calcular
from services.agenda import carregar_recusas, doses_do_dia, mapa_tomadas, resumo


def calcular_alertas(repo, perfil: Perfil, meds: list[Medicamento], doses: list[Dose], dia) -> list:
    """Alertas informativos (doses pendentes, atrasos recorrentes, remédio acabando, pressão...)."""
    try:
        ini = dia - timedelta(days=alertas_inteligentes.DIAS_RECORRENCIA)
        linhas = repo.doses_no_periodo(ini, dia)
        semana = calcular([Medicamento.de_dict(m) for m in repo.medicamentos_desde(ini)], mapa_tomadas(linhas), dia,
                          perfil.iniciado_em, n_dias=alertas_inteligentes.DIAS_RECORRENCIA,
                          recusas=carregar_recusas(repo, ini, dia))
        sinais = [SinalVital.de_dict(x) for x in
                  repo.listar_sinais(agora() - timedelta(days=alertas_inteligentes.DIAS_PRESSAO + 1))]
        aplicacoes = []
        if any(m.injetavel and m.rotacao_dias for m in meds):
            aplicacoes = injecoes.listar(repo, agora() - timedelta(days=100)) or []
        try:  # só com o que já está guardado: a tela não espera a internet
            conferir = seguranca.carregar(repo, meds, perfil.alergias, buscar=False).pendentes
        except Exception:
            conferir = []
        return alertas_inteligentes.calcular(doses, semana.registros, meds, sinais, dia, agora(), aplicacoes, conferir)
    except Exception:  # um alerta nunca pode derrubar a tela
        return alertas_inteligentes.calcular(doses, [], meds, [], dia, agora())


def resumo_paciente(repo) -> dict:
    """{"nome", "iniciado", "sem_permissao", "feitas", "total", "proxima" (Dose|None), "alertas", "niveis",
    "atrasadas", "estoque_baixo", "consulta_hoje"}."""
    perfil = Perfil.de_dict(repo.obter_perfil())
    r = {"nome": perfil.nome, "iniciado": bool(perfil.iniciado_em), "sem_permissao": False, "feitas": 0,
         "total": 0, "proxima": None, "alertas": [], "niveis": {}, "atrasadas": 0, "estoque_baixo": False,
         "consulta_hoje": False}
    if not (az.pode(repo, az.VISUALIZAR_MEDICAMENTOS) or az.pode(repo, az.REGISTRAR_DOSES)):
        r["sem_permissao"] = True
        return r
    if not perfil.iniciado_em:
        return r
    dia = hoje()
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    doses = doses_do_dia(meds, mapa_tomadas(repo.doses_no_periodo(dia, dia)), dia,
                         recusas=carregar_recusas(repo, dia, dia))
    r["feitas"], r["total"], _ = resumo(doses)
    abertas = [d for d in doses if not d.tomada and not d.recusada]
    urgentes = [d for d in abertas if d.status in ("atrasada", "agora")]
    r["proxima"] = (urgentes or abertas or [None])[0]
    r["alertas"] = calcular_alertas(repo, perfil, meds, doses, dia)
    for a in r["alertas"]:
        r["niveis"][a.nivel] = r["niveis"].get(a.nivel, 0) + 1
    r["atrasadas"] = sum(d.status == "atrasada" for d in abertas)
    r["estoque_baixo"] = any(a.tipo == "estoque" for a in r["alertas"])
    if az.pode(repo, az.VISUALIZAR_CONSULTAS):
        try:
            r["consulta_hoje"] = any(para_data(c["data"]) == dia for c in repo.listar_consultas(dia))
        except Exception:  # arquivo database/11 ainda não rodado
            pass
    return r
