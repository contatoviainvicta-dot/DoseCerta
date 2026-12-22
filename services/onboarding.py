"""Onboarding: lê e grava o progresso da configuração inicial da conta logada (arquivo database/31).

Sempre da CONTA LOGADA (usuario_id vem da sessão do servidor): ninguém faz o onboarding de outra pessoa.
Não grava remédios, alergias nem permissões: isso continua com os cadastros e convites de sempre.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from core import onboarding as nucleo
from core.onboarding import Estado
from core.tempo import agora, para_datetime
from services.contexto import VerificacaoIndisponivel, migracao_ausente


def _por_migracao(erro: BaseException | None) -> bool:
    while erro is not None:
        if migracao_ausente(erro):
            return True
        erro = erro.__cause__
    return False


def _de_linha(linha: dict) -> Estado:
    return Estado(perfil=linha.get("perfil"), etapa_atual=linha.get("etapa_atual") or "boas_vindas",
                  concluidas=tuple(linha.get("etapas_concluidas") or ()),
                  puladas=tuple(linha.get("etapas_puladas") or ()),
                  concluido_em=para_datetime(linha["concluido_em"]) if linha.get("concluido_em") else None,
                  adiado=bool(linha.get("adiado_em")), origem=linha.get("origem") or "app")


def _em_instituicao(base, usuario_id: str) -> bool:
    from services import organizacoes
    try:
        return bool(organizacoes.minhas(base, usuario_id))
    except Exception as erro:
        if _por_migracao(erro):           # arquivo database/23 não rodado: não há instituições
            return False
        raise VerificacaoIndisponivel() from erro


def carregar(base, usuario_id: str, tem_tratamento: bool, acompanha: bool) -> Estado | None:
    """Estado do onboarding da conta. None = arquivo database/31 ainda não rodado (o app usa a tela antiga).

    Conta sem linha: quem já usava o app (remédios, pessoas acompanhadas ou instituição) conta como
    concluído; quem não tem nada começa do início. Falha de comunicação: nega (não conclui por engano)."""
    try:
        linha = base.obter_onboarding(usuario_id)
    except Exception as erro:
        if _por_migracao(erro):
            return None
        raise VerificacaoIndisponivel() from erro
    if linha:
        return _de_linha(linha)
    if tem_tratamento or acompanha:      # evita consultar instituições quando já se sabe
        return nucleo.legado(tem_tratamento, acompanha, False)
    return nucleo.legado(False, False, _em_instituicao(base, usuario_id)) or Estado()


def _salvar(base, usuario_id: str, estado: Estado) -> Estado:
    base.salvar_onboarding(usuario_id, {
        "perfil": estado.perfil, "etapa_atual": estado.etapa_atual,
        "etapas_concluidas": list(estado.concluidas), "etapas_puladas": list(estado.puladas),
        "concluido_em": estado.concluido_em.isoformat() if estado.concluido_em and estado.concluido_em != datetime.min
        else None, "adiado_em": agora().isoformat() if estado.adiado else None, "origem": estado.origem})
    return estado


def _auditar(base, usuario_id: str, acao: str, detalhes: dict | None = None) -> None:
    try:   # o histórico não pode impedir a pessoa de seguir
        base.registrar_auditoria({"ator_id": usuario_id, "paciente_id": usuario_id, "acao": acao,
                                  "resultado": "permitido", "detalhes": detalhes or {}})
    except Exception:
        pass


def iniciar(base, usuario_id: str) -> None:
    """Conta recém-criada: registra o começo do onboarding já na criação. Assim, mesmo quem entrou por um
    link de convite (e já acompanha alguém) passa pela configuração, e a regra de contas antigas não se aplica."""
    try:
        if not base.obter_onboarding(usuario_id):
            _salvar(base, usuario_id, Estado())
    except Exception:   # arquivo database/31 não rodado ou falha: o app decide na próxima tela
        pass


def em_andamento(base, usuario_id: str) -> bool:
    """Já tem configuração inicial aberta (não concluída)? Usado para pedir confirmação antes de aceitar um
    convite aberto pelo link. Qualquer falha: False (vale o comportamento de antes)."""
    try:
        linha = base.obter_onboarding(usuario_id)
    except Exception:
        return False
    return bool(linha) and not linha.get("concluido_em")


def avancar(base, usuario_id: str, estado: Estado, pulou: bool = False) -> Estado:
    return _salvar(base, usuario_id, nucleo.avancar(estado, pulou))


def voltar(base, usuario_id: str, estado: Estado) -> Estado:
    return _salvar(base, usuario_id, nucleo.voltar(estado))


def escolher_perfil(base, usuario_id: str, estado: Estado, perfil: str) -> Estado:
    novo = _salvar(base, usuario_id, nucleo.escolher_perfil(estado, perfil))
    _auditar(base, usuario_id, "onboarding_perfil", {"perfil": perfil})
    return novo


def pular_ate(base, usuario_id: str, estado: Estado, alvo: str) -> Estado:
    return _salvar(base, usuario_id, nucleo.pular_ate(estado, alvo))


def virar_paciente(base, usuario_id: str, estado: Estado) -> Estado:
    """Só muda o roteiro: o começo do acompanhamento (iniciado_em) é gravado pela tela, no perfil da conta."""
    novo = _salvar(base, usuario_id, nucleo.virar_paciente(estado))
    _auditar(base, usuario_id, "onboarding_perfil", {"perfil": "paciente", "de": estado.perfil})
    return novo


def ir_para(base, usuario_id: str, estado: Estado, etapa: str) -> Estado:
    return _salvar(base, usuario_id, replace(nucleo.ir_para(estado, etapa), adiado=estado.adiado))


def avancar_para(base, usuario_id: str, estado: Estado, alvo: str) -> Estado:
    return _salvar(base, usuario_id, nucleo.avancar_para(estado, alvo))


def acompanhados(base, usuario_id: str) -> list[dict]:
    """Pessoas que a conta pode atender: por convite do paciente e, para profissionais, pela instituição
    (atribuído pelo administrador E autorizado pelo paciente). Papel e permissões CONFERIDOS no banco
    (montar). Só leitura: o onboarding nunca muda permissão. Acesso revogado não aparece."""
    from services.compartilhar import nome_exibicao
    from services.contexto import montar
    try:
        lista = list(base.listar_pacientes(usuario_id))
    except Exception as erro:
        if not _por_migracao(erro):
            raise VerificacaoIndisponivel() from erro
        lista = []
    try:
        ja = {str(p["id"]) for p in lista}
        lista += [p for p in base.pacientes_institucionais(usuario_id) if str(p["id"]) not in ja]
    except Exception as erro:
        if not _por_migracao(erro):           # banco fora do ar: não mostra lista pela metade
            raise VerificacaoIndisponivel() from erro
    pessoas = []
    for p in lista:
        ctx = montar(base, usuario_id, str(p["id"]))
        if ctx is not None:
            pessoas.append({"id": str(p["id"]), "nome": nome_exibicao(p), "papel": ctx.papel,
                            "permissoes": sorted(ctx.permissoes), "organizacao": p.get("organizacao")})
    return pessoas


def instituicoes(base, usuario_id: str) -> list[dict]:
    """Instituições de que a conta faz parte (nome e papel; nada clínico). Sem o arquivo 23: nenhuma."""
    from services import organizacoes
    try:
        return [{"id": str(o["organizacao_id"]), "nome": o["nome"], "papel": o["papel"]}
                for o in organizacoes.minhas(base, usuario_id)]
    except Exception as erro:
        if _por_migracao(erro):
            return []
        raise VerificacaoIndisponivel() from erro


def adiar(base, usuario_id: str, estado: Estado) -> Estado:
    """'Continuar depois': só depois das etapas obrigatórias. O app libera e o Início mostra como retomar."""
    if not estado.obrigatorias_feitas:
        raise ValueError("Faltam etapas obrigatórias.")
    return _salvar(base, usuario_id, replace(estado, adiado=True))


def retomar(base, usuario_id: str, estado: Estado, etapa: str | None = None) -> Estado:
    """Volta ao onboarding (pelo cartão do Início). Se já tinha concluído, reabre e fica no histórico."""
    alvo = etapa or estado.etapa_atual
    novo = replace(nucleo.ir_para(estado, alvo), concluido_em=None, origem="app")
    if estado.concluido:
        _auditar(base, usuario_id, "onboarding_reaberto", {"etapa": alvo})
    return _salvar(base, usuario_id, novo)


def concluir(base, usuario_id: str, estado: Estado) -> Estado:
    """Só na tela de conclusão e com as obrigatórias feitas (evita conclusão por engano)."""
    if estado.etapa_atual != "conclusao" or not estado.obrigatorias_feitas:
        raise ValueError("A configuração ainda não chegou ao fim.")
    novo = _salvar(base, usuario_id, replace(estado, concluido_em=agora(), adiado=False,
                                              concluidas=tuple(dict.fromkeys(estado.concluidas + ("conclusao",)))))
    _auditar(base, usuario_id, "onboarding_concluido", {"perfil": estado.perfil, "puladas": list(estado.puladas)})
    return novo
