"""Quem está agindo, sobre qual paciente e com quais permissões.

O contexto é montado no SERVIDOR a cada execução, a partir da conta logada
(guardada no servidor do Streamlit) e de uma consulta ao banco. Nenhum id vindo
da tela é aceito sem passar por aqui.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from services.autorizador import PADRAO, TETO, TODAS, AcessoNegado

INDISPONIVEL = "Não consegui conferir seu acesso a esta conta agora. Confira a internet e tente de novo."

# respostas do banco que significam "tabela ou função ainda não criada" (arquivo SQL não rodado)
_CODIGOS_MIGRACAO = {"42P01", "42883", "PGRST202", "PGRST205"}


class VerificacaoIndisponivel(AcessoNegado):
    """Não foi possível conferir a autorização (banco fora do ar, rede, erro inesperado). Nega o acesso."""

    def __init__(self, mensagem: str = INDISPONIVEL):
        super().__init__(mensagem)


def migracao_ausente(erro: Exception) -> bool:
    """True só quando o banco respondeu que a tabela/função não existe. Qualquer outro erro: False."""
    codigo = getattr(erro, "code", None)
    if codigo is None and erro.args and isinstance(erro.args[0], dict):
        codigo = erro.args[0].get("code")
    return str(codigo or "") in _CODIGOS_MIGRACAO


@dataclass(frozen=True)
class ContextoAcesso:
    ator_id: str                       # quem está usando o app
    paciente_id: str                   # de quem são os dados na tela
    papel: str                         # paciente | familiar | cuidador | ...
    permissoes: frozenset = field(default_factory=frozenset)
    organizacao_id: str | None = None  # Fase 4 (central institucional)
    personalizado: bool = False        # o paciente escolheu as permissões: valem sempre, mesmo no modo "observar"

    @property
    def titular(self) -> bool:
        return self.ator_id == self.paciente_id

    def pode(self, permissao: str) -> bool:
        return self.titular or permissao in self.permissoes


def montar(base, ator_id: str | None, paciente_id: str | None) -> ContextoAcesso | None:
    """Devolve o contexto, ou None quando o ator não tem vínculo ativo com o paciente.

    `base` é um repositório sem paciente (obter_repositorio()), usado só para ler o vínculo.
    """
    if not ator_id or not paciente_id:
        return None
    ator_id, paciente_id = str(ator_id), str(paciente_id)
    if ator_id == paciente_id:
        return ContextoAcesso(ator_id, paciente_id, "paciente", frozenset(TODAS))
    try:
        vinculo = base.permissoes_vinculo(paciente_id, ator_id)
    except Exception as erro:
        if not migracao_ausente(erro):          # rede, banco fora do ar, erro inesperado: NEGA
            raise VerificacaoIndisponivel() from erro
        # arquivo database/21_central.sql ainda não rodado: confere o vínculo antigo (tabela acessos)
        try:
            pacientes = {str(p["id"]) for p in base.listar_pacientes(ator_id)}
        except Exception as erro2:
            raise VerificacaoIndisponivel() from erro2
        vinculo = {"papel": "familiar", "permissoes": PADRAO["familiar"]} if paciente_id in pacientes else None
    if not vinculo:
        return _institucional(base, ator_id, paciente_id)
    papel = vinculo["papel"]
    return ContextoAcesso(ator_id, paciente_id, papel,
                          frozenset(vinculo.get("permissoes") or ()) & TETO.get(papel, frozenset()),
                          personalizado=bool(vinculo.get("personalizado")))


def _institucional(base, ator_id: str, paciente_id: str) -> ContextoAcesso | None:
    """Acesso por uma instituição: o banco só devolve linha quando a pessoa é membro ativo, o paciente
    está atribuído a ela (ou a uma equipe dela) e o paciente autorizou. Vale sempre (personalizado)."""
    try:
        linhas = base.acesso_institucional(paciente_id, ator_id) or []
    except Exception as erro:
        if migracao_ausente(erro):              # arquivo database/23_organizacoes.sql ainda não rodado
            return None
        raise VerificacaoIndisponivel() from erro
    if not linhas:
        return None
    permissoes = frozenset().union(*(frozenset(l.get("permissoes") or ()) & TETO.get(l.get("papel"), frozenset())
                                     for l in linhas))
    if not permissoes:
        return None
    principal = max(linhas, key=lambda l: len(l.get("permissoes") or ()))
    return ContextoAcesso(ator_id, paciente_id, principal.get("papel") or "cuidador", permissoes,
                          organizacao_id=str(principal.get("organizacao_id") or "") or None, personalizado=True)
