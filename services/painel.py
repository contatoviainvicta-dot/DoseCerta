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
         "consulta_hoje": False, "ultimo": None}
    if not (az.pode(repo, az.VISUALIZAR_MEDICAMENTOS) or az.pode(repo, az.REGISTRAR_DOSES)):
        r["sem_permissao"] = True
        return r
    if az.pode(repo, az.VISUALIZAR_HISTORICO_DOSES):     # "última atualização": quando e por quem
        try:
            r["ultimo"] = repo.ultimo_registro()
        except Exception:
            pass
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


# ---------- Central de cuidados: todas as pessoas acompanhadas ----------
def _vazio(conta: dict, papel: str = "", erro: bool = False) -> dict:
    return {"id": conta["id"], "titulo": conta["nome"], "papel": papel, "propria": conta["propria"],
            "org": conta.get("org"), "nome": "", "iniciado": False, "sem_permissao": False, "erro": erro,
            "feitas": 0, "total": 0, "proxima": None, "alertas": [], "niveis": {}, "atrasadas": 0,
            "estoque_baixo": False, "consulta_hoje": False, "ultimo": None}


def _completar(r: dict, conta: dict, ctx) -> dict:
    base = _vazio(conta, ctx.papel)
    base.update({k: v for k, v in r.items() if k not in ("id", "titulo", "papel", "propria", "org")})
    return base


def resumos_central(usuario_id: str, contas: list[dict]) -> list[dict]:
    """Um resumo por conta acompanhada (quem perdeu o acesso fica de fora).

    Com o arquivo database/29, os dados de todos vêm numa consulta só; sem ele, um paciente por vez.
    Nos dois casos, cada paciente passa pelo próprio contexto e pelo RepoProtegido."""
    lote = _resumos_em_lote(usuario_id, contas)
    if lote is not None:
        return lote
    from data import obter_repositorio, obter_repositorio_paciente
    from services.contexto import montar

    saida = []
    for conta in contas:
        try:
            ctx = montar(obter_repositorio(), usuario_id, conta["id"])
        except az.AcessoNegado:      # não deu para conferir o acesso: o cartão avisa, sem dados
            saida.append(_vazio(conta, erro=True))
            continue
        if ctx is None:
            continue
        try:
            saida.append(_completar(resumo_paciente(obter_repositorio_paciente(ctx)), conta, ctx))
        except Exception:            # um paciente com problema não derruba a Central
            saida.append(_vazio(conta, ctx.papel, erro=True))
    return saida


def _resumos_em_lote(usuario_id: str, contas: list[dict]) -> list[dict] | None:
    """None = arquivo database/29 ainda não rodado (a Central usa o jeito antigo)."""
    from data import obter_repositorio
    from data.fabrica import modo_autorizacao
    from data.lote_repo import BaseLote, RepoLote
    from services.contexto import VerificacaoIndisponivel, migracao_ausente, montar

    real = obter_repositorio()
    try:
        vinculos = real.vinculos_do_ator(usuario_id)
    except Exception as erro:
        if migracao_ausente(erro):
            return None
        raise VerificacaoIndisponivel() from erro
    base = BaseLote(real, usuario_id, vinculos)
    ctxs, falhas = {}, set()
    for conta in contas:
        try:
            if ctx := montar(base, usuario_id, conta["id"]):
                ctxs[conta["id"]] = ctx
        except az.AcessoNegado:
            falhas.add(conta["id"])
    dia, momento = hoje(), agora()
    desde = dia - timedelta(days=alertas_inteligentes.DIAS_RECORRENCIA)
    sinais_desde = momento - timedelta(days=alertas_inteligentes.DIAS_PRESSAO + 1)
    aplic_desde = momento - timedelta(days=100)
    try:
        linhas = real.central_lote(usuario_id, list(ctxs), desde, dia, sinais_desde, aplic_desde) if ctxs else []
    except Exception as erro:
        if migracao_ausente(erro):
            return None
        raise VerificacaoIndisponivel() from erro
    dados = {str(l["paciente_id"]): l["dados"] for l in linhas}
    modo, farmacos, saida = modo_autorizacao(real), {}, []
    for conta in contas:
        ctx = ctxs.get(conta["id"])
        if conta["id"] in falhas or (ctx and conta["id"] not in dados):
            saida.append(_vazio(conta, ctx.papel if ctx else "", erro=True))
            continue
        if ctx is None:
            continue
        repo = az.RepoProtegido(RepoLote(dados[conta["id"]], obter_repositorio(conta["id"]), desde, dia,
                                         sinais_desde, aplic_desde, farmacos), ctx, base, modo)
        try:
            saida.append(_completar(resumo_paciente(repo), conta, ctx))
        except Exception:
            saida.append(_vazio(conta, ctx.papel, erro=True))
    return saida
