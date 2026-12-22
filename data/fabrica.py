"""Escolhe o repositório: Supabase se houver credenciais, senão memória (demonstração)."""
import streamlit as st
from supabase import Client, create_client

from core.config import segredo
from data.memoria_repo import MemoriaRepo
from data.supabase_repo import SupabaseRepo


@st.cache_resource(show_spinner=False)
def _cliente_supabase(url: str, chave: str) -> Client:
    return create_client(url, chave)


def modo_demonstracao() -> bool:
    return not (segredo("SUPABASE_URL") and segredo("SUPABASE_KEY"))


def obter_repositorio(usuario_id: str | None = None):
    """Sem usuario_id, serve só para criar conta e entrar."""
    if not modo_demonstracao():
        return SupabaseRepo(_cliente_supabase(segredo("SUPABASE_URL"), segredo("SUPABASE_KEY")), usuario_id)
    return MemoriaRepo(st.session_state.setdefault("_dosecerta_memoria", {}), usuario_id)


def modo_autorizacao(base) -> str:
    """Modo da checagem: bloquear ou observar, lido da tabela configuracoes.

    Sem a linha de configuração (instalação antiga), vale "observar". Se a leitura FALHAR, vale "bloquear":
    na dúvida, o app nega em vez de liberar."""
    try:
        valor = (base.obter_config("autorizacao_modo") or "observar").strip()
    except Exception:
        return "bloquear"
    return "bloquear" if valor != "observar" else "observar"


def obter_repositorio_paciente(ctx, ao_negar=None, em_callback=None):
    """Repositório do paciente do contexto, com toda chamada conferida pelo autorizador."""
    from services.autorizador import RepoProtegido

    base = obter_repositorio()
    return RepoProtegido(obter_repositorio(ctx.paciente_id), ctx, base, modo_autorizacao(base), ao_negar,
                         em_callback)
