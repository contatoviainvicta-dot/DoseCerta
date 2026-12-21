"""Central institucional (Central 3.0, fase 4): instituições, membros, equipes e autorização do paciente.

Quem decide o que cada um pode fazer é o BANCO (funções do arquivo database/23_organizacoes.sql):
elas conferem, a cada chamada, se `quem` (a conta logada, lida no servidor) é administrador da
instituição ou o próprio paciente. Ids vindos da tela (instituição, equipe, membro) só escolhem
o alvo; nunca dão permissão.

O vínculo com a instituição NÃO libera dados clínicos: isso só acontece quando o paciente autoriza.
"""
from __future__ import annotations

import secrets
from datetime import timedelta

from core.tempo import agora
from services import autorizador as az
from services.autenticacao import ErroConta
from services.compartilhar import _LETRAS, _hash, normalizar_codigo

CONVITE_HORAS = 72

TIPOS = {"clinica": "Clínica", "casa_repouso": "Casa de repouso", "empresa_cuidadores": "Empresa de cuidadores",
         "outro": "Outro"}

# papéis de quem trabalha na instituição (o paciente entra por um código próprio)
PAPEIS_MEMBRO = {
    "cuidador": "Cuidador(a)",
    "supervisor": "Supervisor(a)",
    "profissional_saude": "Profissional de saúde",
    "admin_institucional": "Administrador(a)",
}
AJUDA_PAPEL = {
    "cuidador": "Registra doses, sinais e sintomas dos pacientes atribuídos. Não altera receita nem estoque.",
    "supervisor": "Como o cuidador, e também pode alterar consultas e repor o estoque.",
    "profissional_saude": "Vê remédios, histórico e relatórios; registra sinais e sintomas. Não registra doses.",
    "admin_institucional": "Organiza membros, equipes e pacientes. Não vê dados clínicos.",
}

# o que o paciente pode liberar para uma instituição (receita, cuidadores e perfil ficam só com ele)
PERMISSOES_INSTITUICAO = [
    (az.VISUALIZAR_MEDICAMENTOS, "Ver os remédios"),
    (az.REGISTRAR_DOSES, "Registrar doses"),
    (az.VISUALIZAR_HISTORICO_DOSES, "Ver o histórico de doses"),
    (az.REGISTRAR_SINAIS_VITAIS, "Registrar sinais vitais e água"),
    (az.REGISTRAR_SINTOMAS, "Registrar sintomas"),
    (az.VISUALIZAR_CONSULTAS, "Ver consultas"),
    (az.GERENCIAR_CONSULTAS, "Alterar consultas"),
    (az.VISUALIZAR_ESTOQUE, "Ver o estoque"),
    (az.GERENCIAR_ESTOQUE, "Repor o estoque"),
    (az.VISUALIZAR_RELATORIOS, "Ver relatórios e gerar PDF"),
]
SUGESTAO_PACIENTE = sorted(az.PADRAO["cuidador"])

STATUS = {"pendente": "Aguardando sua autorização", "ativa": "Autorizada", "revogada": "Autorização retirada"}


def nome_papel(papel: str) -> str:
    return az.NOMES_PAPEL.get(papel, (papel or "").replace("_", " ").capitalize())


def _quem(quem: str | None) -> str:
    if not quem:
        raise ErroConta("Entre na sua conta de novo.")
    return str(quem)


def _chamar(base, funcao: str, **params):
    """Executa a função do banco; a recusa (ex.: 'Só o administrador…') vira ErroConta com a mesma frase."""
    try:
        return base.rpc_org(funcao, params)
    except ErroConta:
        raise
    except Exception as erro:
        if type(erro).__name__ == "ErroBanco":
            raise ErroConta(str(erro)) from erro
        raise ErroConta("Não consegui falar com o banco. Confira se o arquivo database/23_organizacoes.sql "
                        "foi executado no Supabase.") from erro


# ---------- instituição e membros ----------
def criar(base, quem: str, nome: str, tipo: str) -> str:
    nome = (nome or "").strip()
    if not 2 <= len(nome) <= 80:
        raise ErroConta("Digite o nome da instituição (de 2 a 80 letras).")
    if tipo not in TIPOS:
        raise ErroConta("Tipo inválido.")
    return str(_chamar(base, "org_criar", p_ator=_quem(quem), p_nome=nome, p_tipo=tipo))


def gerar_convite(base, quem: str, org_id: str, papel: str) -> str:
    """Código de 8 letras, uma vez só, válido por 72 horas. papel: um de PAPEIS_MEMBRO ou 'paciente'."""
    if papel not in PAPEIS_MEMBRO and papel != "paciente":
        raise ErroConta("Papel inválido.")
    cru = "".join(secrets.choice(_LETRAS) for _ in range(8))
    _chamar(base, "org_convidar", p_ator=_quem(quem), p_org=str(org_id), p_papel=papel, p_hash=_hash(cru),
            p_expira=(agora() + timedelta(hours=CONVITE_HORAS)).isoformat())
    return f"{cru[:4]}-{cru[4:]}"


def cancelar_convite(base, quem: str, codigo_hash: str) -> None:
    _chamar(base, "org_cancelar_convite", p_ator=_quem(quem), p_hash=codigo_hash)


def consultar(base, codigo: str) -> dict | None:
    """Olha o convite de instituição sem gastar: {"organizacao_id", "nome", "papel", "valido"} ou None."""
    if len(normalizar_codigo(codigo)) != 8:
        return None
    try:
        return base.rpc_org("org_ver_convite", {"p_hash": _hash(codigo)})
    except Exception:   # sem banco ou arquivo 23 não rodado: não é convite de instituição
        return None


def aceitar(base, quem: str, codigo: str) -> dict:
    if len(normalizar_codigo(codigo)) != 8:
        raise ErroConta("O código tem 8 letras e números, como K7QM-3XPA.")
    return _chamar(base, "org_aceitar_convite", p_hash=_hash(codigo), p_usuario=_quem(quem))


def remover_membro(base, quem: str, org_id: str, membro_id: str) -> None:
    """O administrador tira alguém, ou a própria pessoa sai. Perde na hora os pacientes de lá."""
    _chamar(base, "org_remover_membro", p_ator=_quem(quem), p_org=str(org_id), p_membro=str(membro_id))


def minhas(base, quem: str) -> list[dict]:
    return _chamar(base, "org_minhas", p_usuario=_quem(quem)) or []


def painel(base, quem: str, org_id: str) -> dict:
    """Só para administrador. Traz nomes, papéis, equipes e situação da autorização (nada clínico)."""
    return _chamar(base, "org_painel", p_ator=_quem(quem), p_org=str(org_id)) or {}


# ---------- equipes e atribuição ----------
def criar_equipe(base, quem: str, org_id: str, nome: str) -> str:
    nome = (nome or "").strip()
    if not 1 <= len(nome) <= 60:
        raise ErroConta("Digite o nome da equipe.")
    return str(_chamar(base, "org_criar_equipe", p_ator=_quem(quem), p_org=str(org_id), p_nome=nome))


def equipe_membro(base, quem: str, equipe_id: str, membro_id: str, adicionar: bool) -> None:
    _chamar(base, "org_equipe_membro", p_ator=_quem(quem), p_equipe=str(equipe_id), p_membro=str(membro_id),
            p_adicionar=bool(adicionar))


def atribuir(base, quem: str, org_id: str, paciente_id: str, equipe_id: str | None = None,
             membro_id: str | None = None) -> None:
    _chamar(base, "org_atribuir", p_ator=_quem(quem), p_org=str(org_id), p_paciente=str(paciente_id),
            p_equipe=equipe_id, p_membro=membro_id)


def remover_atribuicao(base, quem: str, atribuicao_id: str) -> None:
    _chamar(base, "org_remover_atribuicao", p_ator=_quem(quem), p_atribuicao=str(atribuicao_id))


# ---------- lado do paciente (só mexe nas linhas do próprio `quem`) ----------
def do_paciente(base, quem: str) -> list[dict]:
    return _chamar(base, "paciente_orgs", p_paciente=_quem(quem)) or []


def autorizar(base, quem: str, org_id: str, permissoes) -> None:
    permitidas = {p for p, _ in PERMISSOES_INSTITUICAO}
    escolhidas = set(permissoes or ())
    if not escolhidas <= permitidas:
        raise ErroConta("Permissão inválida.")
    if not escolhidas:
        raise ErroConta("Marque pelo menos uma permissão, ou use Retirar autorização.")
    _chamar(base, "paciente_autorizar", p_paciente=_quem(quem), p_org=str(org_id), p_permissoes=sorted(escolhidas))


def revogar(base, quem: str, org_id: str) -> None:
    _chamar(base, "paciente_revogar", p_paciente=_quem(quem), p_org=str(org_id))


def desvincular(base, quem: str, org_id: str) -> None:
    _chamar(base, "paciente_desvincular", p_paciente=_quem(quem), p_org=str(org_id))
