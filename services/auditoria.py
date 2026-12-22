"""Histórico de acessos (Central 3.0, fase 5).

Transforma o registro de auditoria (tabela auditoria_acessos, só inclusão) em frases simples.
Mostra QUEM fez, O QUÊ e QUANDO, nunca valores de saúde. Só o próprio paciente vê o histórico
da conta dele; só o administrador vê o da instituição (conferido no banco).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core.tempo import para_datetime
from services import autorizador as az
from services import organizacoes as org
from services.autenticacao import ErroConta

DIAS = 30

ACOES = {
    "vinculo_criado": "passou a acompanhar a conta",
    "vinculo_revogado": "deixou de acompanhar a conta",
    "permissoes_alteradas": "teve as permissões alteradas",
    "convite_cancelado": "convite cancelado",
    "login_bloqueado": "bloqueada por 15 min depois de 5 senhas erradas",
    "paciente_vinculado": "vinculou-se à instituição",
    "autorizacao_concedida": "autorizou a instituição",
    "autorizacao_revogada": "retirou a autorização da instituição",
    "paciente_desvinculado": "desvinculou-se da instituição",
    "paciente_atribuido": "atribuiu o paciente a uma equipe ou pessoa",
    "atribuicao_removida": "retirou uma atribuição do paciente",
    "org_criada": "criou a instituição",
    "org_convite_criado": "gerou um código de convite",
    "membro_entrou": "entrou na instituição",
    "membro_removido": "removeu um membro (ou saiu)",
    "equipe_criada": "criou uma equipe",
    "equipe_membro_incluido": "incluiu alguém numa equipe",
    "equipe_membro_retirado": "retirou alguém de uma equipe",
    "onboarding_perfil": "escolheu o perfil na configuração inicial",
    "onboarding_concluido": "concluiu a configuração inicial",
    "onboarding_reaberto": "reabriu a configuração inicial",
}
TOM = {"negado": "bad", "observado": "wa", "permitido": ""}
ROTULO_RESULTADO = {"negado": "Bloqueado", "observado": "Sem permissão (só registrado)", "permitido": ""}


@dataclass
class Registro:
    quando: datetime
    quem: str
    texto: str
    resultado: str        # permitido | negado | observado


def descrever(acao: str, permissao: str | None, resultado: str) -> str:
    if acao in ACOES:
        return ACOES[acao]
    o_que = az.DESCRICAO.get(permissao or "", acao.replace("_", " "))
    if resultado in ("negado", "observado"):
        return f"tentou {o_que} sem permissão"
    return o_que


def _nome(texto: str | None) -> str:
    texto = texto or ""
    return texto.split("@")[0] if "@" in texto else texto      # e-mail aparece só como apelido


def _linhas(brutas) -> list[Registro]:
    saida = []
    for a in brutas:
        quem = _nome(a.get("ator")) or ("Entrada na conta" if a.get("acao") == "login_bloqueado" else "sistema")
        if a.get("organizacao"):
            quem = f"{quem} ({a['organizacao']})"
        texto = descrever(a["acao"], a.get("permissao"), a["resultado"])
        if a.get("paciente"):
            texto = f"{texto} · {_nome(a['paciente'])}"
        saida.append(Registro(para_datetime(a["quando"]), quem, texto, a["resultado"]))
    return saida


def da_conta(base, quem: str | None, paciente_id: str, dias: int = DIAS) -> list[Registro]:
    """O que outras pessoas fizeram (ou tentaram) na conta. Só o próprio paciente pode ver."""
    if not quem or str(quem) != str(paciente_id):
        raise ErroConta("Só o próprio paciente pode ver o histórico da conta.")
    return _linhas(base.atividade_conta(str(paciente_id), dias))


def da_instituicao(base, quem: str | None, org_id: str, dias: int = DIAS) -> list[Registro]:
    """Ações administrativas e tentativas negadas na instituição. Só para o administrador."""
    brutas = org._chamar(base, "org_atividade", p_ator=org._quem(quem), p_org=str(org_id), p_dias=dias) or []
    return _linhas(brutas)
