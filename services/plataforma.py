"""Administração da plataforma e autorização para criar instituições (arquivo database/32_plataforma.sql).

Um lugar só para estas regras, usado pelas telas e pelo serviço de instituições:
- `eh_admin` / `pode_criar_instituicao`: quem pode o quê. Na dúvida (banco fora do ar, arquivo 32 não
  rodado, modo demonstração) a resposta é NÃO.
- O banco confere de novo em cada função: a tela e este arquivo só evitam mostrar o que vai ser recusado.
- O administrador da plataforma é gravado só pelo SQL Editor do Supabase; nada aqui consegue criar um.
- A escolha de perfil do onboarding ("Profissional") não dá permissão nenhuma.
"""
from __future__ import annotations

import logging

from services.autenticacao import ErroConta
from services.organizacoes import _chamar, _quem

log = logging.getLogger("dosecerta.plataforma")

_PERGUNTAS = ("plataforma_eh_admin", "pode_criar_instituicao")


def _perguntar(base, funcao: str, quem: str | None) -> bool:
    if not quem:
        return False
    try:
        return base.rpc_org(funcao, {"p_usuario": str(quem)}) is True
    except Exception as erro:   # sem o arquivo 32, sem banco ou modo demonstração: NÃO
        log.info("%s indisponível: %s", funcao, type(erro).__name__)
        return False


def eh_admin(base, quem: str | None) -> bool:
    return _perguntar(base, "plataforma_eh_admin", quem)


def pode_criar_instituicao(base, quem: str | None) -> bool:
    return _perguntar(base, "pode_criar_instituicao", quem)


def exigir_criar_instituicao(base, quem: str | None) -> None:
    if not pode_criar_instituicao(base, quem):
        raise ErroConta("Você não tem autorização para criar instituições. Fale com a equipe do Dose Certa.")


# ---------- só para o administrador da plataforma (o banco confere em cada uma) ----------
def instituicoes(base, quem: str) -> list[dict]:
    return _chamar(base, "plataforma_instituicoes", p_ator=_quem(quem)) or []


def autorizados(base, quem: str) -> list[dict]:
    return _chamar(base, "plataforma_autorizados", p_ator=_quem(quem)) or []


def conceder(base, quem: str, email: str) -> dict:
    email = (email or "").strip()
    if "@" not in email or len(email) > 200:
        raise ErroConta("Digite o e-mail da conta da pessoa.")
    return _chamar(base, "plataforma_conceder", p_ator=_quem(quem), p_email=email)


def revogar(base, quem: str, usuario_id: str) -> None:
    _chamar(base, "plataforma_revogar", p_ator=_quem(quem), p_usuario=str(usuario_id))


def ativar(base, quem: str, org_id: str, ativa: bool) -> None:
    _chamar(base, "plataforma_ativar_instituicao", p_ator=_quem(quem), p_org=str(org_id), p_ativa=bool(ativa))


def revisar(base, quem: str, org_id: str) -> None:
    _chamar(base, "plataforma_revisar_instituicao", p_ator=_quem(quem), p_org=str(org_id))
