"""Preparação comum dos testes.

Cada teste roda em dois "bancos":
* memoria  — o repositório do modo demonstração (sempre roda);
* supabase — o repositório real contra um banco de TESTE (Postgres + PostgREST local).
  Só roda se a variável DOSECERTA_TESTE_POSTGREST apontar para ele, ex.:
      DOSECERTA_TESTE_POSTGREST=http://localhost:3011 python -m pytest tests
  Nunca aponte para o banco de produção.
* Testes da administração da plataforma também precisam de DOSECERTA_TESTE_PG (endereço do Postgres de
  TESTE, ex.: postgresql://postgres:senha@localhost:5432/mig): o administrador da plataforma só é gravado
  direto no banco (como no SQL Editor), nunca pelo app.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.tempo import agora  # noqa: E402
from data.memoria_repo import MemoriaRepo  # noqa: E402
from data.supabase_repo import SupabaseRepo  # noqa: E402
from services import compartilhar  # noqa: E402
from services.autorizador import PADRAO, RepoProtegido  # noqa: E402
from services.contexto import montar  # noqa: E402
from services.exemplo import carregar_exemplo  # noqa: E402

POSTGREST = os.environ.get("DOSECERTA_TESTE_POSTGREST")
PG = os.environ.get("DOSECERTA_TESTE_PG")


class _ClienteLocal:
    """Imita o cliente do Supabase (table + rpc) usando um PostgREST de teste."""

    def __init__(self, url: str):
        from postgrest import SyncPostgrestClient
        self.p = SyncPostgrestClient(url)

    def table(self, nome):
        return self.p.from_(nome)

    def rpc(self, funcao, params):
        return self.p.rpc(funcao, params)


class Ambiente:
    def __init__(self, tipo: str):
        self.tipo = tipo
        self.armazem: dict = {}
        self.cliente = _ClienteLocal(POSTGREST) if tipo == "supabase" else None

    def repo(self, uid: str | None = None):
        return MemoriaRepo(self.armazem, uid) if self.tipo == "memoria" else SupabaseRepo(self.cliente, uid)

    def conta(self, nome: str, com_exemplo: bool = False) -> str:
        u = self.repo().criar_usuario(f"teste-{nome}-{uuid.uuid4().hex[:10]}@exemplo.invalid", "x")
        uid = str(u["id"])
        if com_exemplo:
            carregar_exemplo(self.repo(uid), nome.title())
        return uid

    def autorizar_criar(self, uid: str) -> None:
        """O que a administração da plataforma faz: autoriza a pessoa a criar instituições."""
        if self.tipo == "supabase":
            self.cliente.table("permissoes_plataforma").insert(
                {"usuario_id": uid, "permissao": "criar_instituicao"}).execute()

    def admin_plataforma(self, uid: str) -> None:
        """Cadastra administrador da plataforma direto no banco (como no SQL Editor do Supabase)."""
        if not PG:
            pytest.skip("precisa de DOSECERTA_TESTE_PG (Postgres de teste)")
        uuid.UUID(uid)                     # só um id de verdade entra no comando
        subprocess.run(["psql", PG, "-qtAc", f"insert into public.administradores_plataforma (usuario_id) "
                        f"values ('{uid}') on conflict do nothing"], check=True, capture_output=True)

    def sql_como(self, papel: str, comando: str) -> str:
        """Roda um comando no banco de teste com o papel dado (ex.: anon). Devolve '' se deu certo ou o erro."""
        if not PG:
            pytest.skip("precisa de DOSECERTA_TESTE_PG (Postgres de teste)")
        assert papel in ("anon", "authenticated", "service_role")
        r = subprocess.run(["psql", PG, "-v", "ON_ERROR_STOP=1", "-qtAc",
                            f"begin; set local role {papel}; {comando}; rollback;"], capture_output=True, text=True)
        return "" if r.returncode == 0 else r.stderr.strip()

    def vincular(self, paciente: str, cuidador: str) -> None:
        codigo = compartilhar.gerar_convite(self.repo(), paciente)
        assert compartilhar.aceitar(self.repo(), codigo, cuidador) == paciente

    def desvincular(self, paciente: str, cuidador: str, por: str) -> None:
        base = self.repo()
        base.revogar_vinculo(paciente, cuidador, por)
        base.remover_acesso(paciente, cuidador)

    def definir_papel(self, paciente: str, ator: str, papel: str, permissoes=None) -> None:
        perms = sorted(PADRAO[papel] if permissoes is None else permissoes)
        if self.tipo == "memoria":
            for p in self.armazem["permissoes"]:
                if p["paciente_id"] == paciente and p["ator_id"] == ator and p["status"] == "ativo":
                    p.update(papel=papel, permissoes=perms)
        else:
            (self.cliente.table("permissoes_paciente").update({"papel": papel, "permissoes": perms})
             .eq("paciente_id", paciente).eq("ator_id", ator).eq("status", "ativo").execute())

    def protegido(self, ator: str, paciente: str, modo: str = "bloquear", ctx=None):
        ctx = ctx or montar(self.repo(), ator, paciente)
        assert ctx is not None, "sem vínculo"
        return RepoProtegido(self.repo(paciente), ctx, self.repo(), modo)

    def auditoria(self, paciente: str) -> list[dict]:
        if self.tipo == "memoria":
            return [a for a in self.armazem.get("auditoria", []) if a.get("paciente_id") == paciente]
        return (self.cliente.table("auditoria_acessos").select("*").eq("paciente_id", paciente)
                .order("id").execute().data)

    def convite_vencido(self, paciente: str) -> str:
        cru = "".join(secrets.choice(compartilhar._LETRAS) for _ in range(8))
        self.repo().criar_convite(compartilhar._hash(cru), paciente, agora() - timedelta(hours=1))
        return cru


@pytest.fixture(params=["memoria", "supabase"])
def amb(request):
    if request.param == "supabase" and not POSTGREST:
        pytest.skip("banco de teste não configurado (DOSECERTA_TESTE_POSTGREST)")
    return Ambiente(request.param)
