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
