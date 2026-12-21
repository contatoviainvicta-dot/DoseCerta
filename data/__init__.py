"""Acesso aos dados: Supabase em produção, memória no modo demonstração."""
from data.fabrica import modo_demonstracao, obter_repositorio, obter_repositorio_paciente

__all__ = ["obter_repositorio", "obter_repositorio_paciente", "modo_demonstracao"]
