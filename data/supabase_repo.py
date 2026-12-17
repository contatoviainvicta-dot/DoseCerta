"""Repositório que grava no Supabase (Postgres)."""
from __future__ import annotations

from datetime import date, datetime

from supabase import Client, create_client

from core.tempo import agora

PERFIL_PADRAO = {
    "nome": "", "fonte": "padrao", "paleta": "petroleo", "alerta_cuidador": True,
    "alerta_sonoro": True, "lembrete_agua": False, "cuidador_nome": None,
    "cuidador_relacao": None, "cuidador_telefone": None, "iniciado_em": None,
}
_UUID_ZERO = "00000000-0000-0000-0000-000000000000"


class SupabaseRepo:
    def __init__(self, url: str, chave: str):
        self.c: Client = create_client(url, chave)

    # ---------- perfil ----------
    def obter_perfil(self) -> dict:
        r = self.c.table("perfil").select("*").eq("id", 1).limit(1).execute()
        if r.data:
            return r.data[0]
        self.c.table("perfil").upsert({"id": 1}).execute()
        return dict(PERFIL_PADRAO)

    def salvar_perfil(self, **campos) -> None:
        campos = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in campos.items()}
        campos["atualizado_em"] = agora().isoformat()
        self.c.table("perfil").upsert({"id": 1, **campos}).execute()

    # ---------- medicamentos ----------
    def listar_medicamentos(self) -> list[dict]:
        return self.c.table("medicamentos").select("*").eq("ativo", True).order("nome").execute().data

    def criar_medicamento(self, dados: dict) -> dict:
        return self.c.table("medicamentos").insert(_serial(dados)).execute().data[0]

    def atualizar_medicamento(self, med_id: str, dados: dict) -> None:
        self.c.table("medicamentos").update(_serial(dados)).eq("id", med_id).execute()

    def excluir_medicamento(self, med_id: str) -> None:
        # exclusão lógica: o histórico de doses continua valendo nos relatórios
        self.c.table("medicamentos").update({"ativo": False}).eq("id", med_id).execute()

    def repor_estoque(self, med_id: str, quantidade: int) -> None:
        self.c.rpc("repor_estoque", {"p_medicamento": med_id, "p_quantidade": int(quantidade)}).execute()

    # ---------- doses ----------
    def doses_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return (self.c.table("doses_tomadas").select("medicamento_id,data,horario,tomado_em")
                .gte("data", inicio.isoformat()).lte("data", fim.isoformat()).execute().data)

    def marcar_dose(self, med_id: str, dia: date, horario: str, tomado_em: datetime | None = None) -> None:
        self.c.rpc("marcar_dose", {
            "p_medicamento": med_id, "p_data": dia.isoformat(), "p_horario": horario,
            "p_tomado_em": (tomado_em or agora()).isoformat(),
        }).execute()

    def desmarcar_dose(self, med_id: str, dia: date, horario: str) -> None:
        self.c.rpc("desmarcar_dose", {"p_medicamento": med_id, "p_data": dia.isoformat(), "p_horario": horario}).execute()

    def inserir_doses(self, linhas: list[dict]) -> None:
        if linhas:
            self.c.table("doses_tomadas").upsert([_serial(l) for l in linhas],
                                                 on_conflict="medicamento_id,data,horario").execute()

    # ---------- sinais vitais ----------
    def listar_sinais(self, desde: datetime) -> list[dict]:
        return (self.c.table("sinais_vitais").select("*").gte("medido_em", desde.isoformat())
                .order("medido_em", desc=True).execute().data)

    def criar_sinal(self, tipo: str, valor1: int, valor2: int | None, medido_em: datetime | None = None) -> None:
        self.c.table("sinais_vitais").insert({
            "tipo": tipo, "valor1": int(valor1), "valor2": int(valor2) if valor2 is not None else None,
            "medido_em": (medido_em or agora()).isoformat(),
        }).execute()

    def excluir_sinal(self, sinal_id: str) -> None:
        self.c.table("sinais_vitais").delete().eq("id", sinal_id).execute()

    # ---------- manutenção ----------
    def apagar_tudo(self) -> None:
        self.c.table("medicamentos").delete().neq("id", _UUID_ZERO).execute()  # doses saem em cascata
        self.c.table("sinais_vitais").delete().neq("id", _UUID_ZERO).execute()
        self.c.table("perfil").upsert({"id": 1, **PERFIL_PADRAO}).execute()


def _serial(dados: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in dados.items()}
