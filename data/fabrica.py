"""Escolhe o repositório: Supabase se houver credenciais, senão memória (demonstração)."""
import streamlit as st

from core.config import segredo
from data.memoria_repo import MemoriaRepo
from data.supabase_repo import SupabaseRepo


@st.cache_resource(show_spinner=False)
def _conectar_supabase(url: str, chave: str) -> SupabaseRepo:
    return SupabaseRepo(url, chave)


def modo_demonstracao() -> bool:
    return not (segredo("SUPABASE_URL") and segredo("SUPABASE_KEY"))


def obter_repositorio():
    if not modo_demonstracao():
        return _conectar_supabase(segredo("SUPABASE_URL"), segredo("SUPABASE_KEY"))
    return MemoriaRepo(st.session_state.setdefault("_dosecerta_memoria", {}))
