"""Repositório que grava no Supabase (Postgres).

Cada instância trabalha com uma conta só (usuario_id): toda leitura e gravação
filtra pelo dono, então uma conta nunca vê os dados de outra.
"""
from __future__ import annotations

from datetime import date, datetime

from supabase import Client

from core.tempo import agora, para_datetime


class ErroBanco(Exception):
    """Mensagem de recusa vinda de uma função do banco (ex.: 'Só o administrador…')."""

PERFIL_PADRAO = {
    "nome": "", "fonte": "padrao", "paleta": "petroleo", "alerta_cuidador": True,
    "alerta_sonoro": True, "lembrete_agua": False, "cuidador_nome": None,
    "cuidador_relacao": None, "cuidador_telefone": None, "iniciado_em": None,
}


class SupabaseRepo:
    def __init__(self, cliente: Client, usuario_id: str | None = None):
        self.c = cliente
        self.uid = usuario_id
        self.autor = usuario_id        # quem está usando o app (o cuidador, na conta compartilhada)

    def _quem(self) -> str:
        """Quem está registrando. Sem autor, a gravação é recusada (nunca sai em nome do paciente)."""
        if not self.autor:
            raise RuntimeError("Registro sem autor: operação recusada.")
        return str(self.autor)

    def _t(self, tabela: str):
        return self.c.table(tabela)

    # ---------- contas ----------
    def buscar_usuario(self, email: str) -> dict | None:
        r = (self._t("usuarios").select("id,email,senha_hash,codigo_hash,codigo_expira,codigo_tentativas")
             .eq("email", email).limit(1).execute())
        return r.data[0] if r.data else None

    def criar_usuario(self, email: str, senha_hash: str) -> dict:
        return self._t("usuarios").insert({"email": email, "senha_hash": senha_hash}).execute().data[0]

    def registrar_acesso(self, usuario_id: str) -> None:
        self._t("usuarios").update({"ultimo_acesso": agora().isoformat()}).eq("id", usuario_id).execute()

    # ---------- limite de tentativas de login (arquivo database/24) ----------
    def login_situacao(self, chave: str) -> datetime | None:
        r = self.c.rpc("login_situacao", {"p_chave": chave}).execute().data
        return para_datetime(r) if r else None

    def login_falhou(self, chave: str, usuario_id: str | None) -> datetime | None:
        r = self.c.rpc("login_falhou", {"p_chave": chave, "p_usuario": usuario_id}).execute().data
        return para_datetime(r) if r else None

    def login_ok(self, chave: str) -> None:
        self.c.rpc("login_ok", {"p_chave": chave}).execute()

    def atividade_conta(self, paciente_id: str, dias: int = 30) -> list[dict]:
        return self.c.rpc("atividade_conta", {"p_paciente": paciente_id, "p_dias": dias}).execute().data or []

    def salvar_senha(self, usuario_id: str, senha_hash: str) -> None:
        """Grava a senha nova e invalida qualquer código de recuperação."""
        self._t("usuarios").update({"senha_hash": senha_hash, "codigo_hash": None, "codigo_expira": None,
                                    "codigo_tentativas": 0}).eq("id", usuario_id).execute()

    def salvar_codigo(self, usuario_id: str, codigo_hash: str, expira) -> None:
        self._t("usuarios").update({"codigo_hash": codigo_hash, "codigo_expira": expira.isoformat(),
                                    "codigo_tentativas": 0}).eq("id", usuario_id).execute()

    def contar_tentativa(self, usuario_id: str, tentativas: int) -> None:
        self._t("usuarios").update({"codigo_tentativas": tentativas}).eq("id", usuario_id).execute()

    def telegram_da_conta(self, usuario_id: str) -> int | None:
        r = self._t("perfis").select("telegram_chat_id").eq("usuario_id", usuario_id).limit(1).execute()
        return r.data[0]["telegram_chat_id"] if r.data else None

    # ---------- lembranças de login ----------
    def criar_sessao(self, token_hash: str, usuario_id: str, expira: datetime) -> None:
        self._t("sessoes").insert({"token_hash": token_hash, "usuario_id": usuario_id,
                                   "expira_em": expira.isoformat()}).execute()

    def buscar_sessao(self, token_hash: str) -> dict | None:
        """Devolve usuario_id, email, expira_em e ultimo_uso (ou None)."""
        r = (self._t("sessoes").select("usuario_id,expira_em,ultimo_uso,usuarios(email)")
             .eq("token_hash", token_hash).limit(1).execute())
        if not r.data:
            return None
        s = r.data[0]
        return {"usuario_id": s["usuario_id"], "email": (s.get("usuarios") or {}).get("email"),
                "expira_em": s["expira_em"], "ultimo_uso": s["ultimo_uso"]}

    def renovar_sessao(self, token_hash: str, expira: datetime) -> None:
        self._t("sessoes").update({"expira_em": expira.isoformat(), "ultimo_uso": agora().isoformat()}) \
            .eq("token_hash", token_hash).execute()

    def apagar_sessao(self, token_hash: str) -> None:
        self._t("sessoes").delete().eq("token_hash", token_hash).execute()

    def apagar_sessoes(self, usuario_id: str, exceto: str | None = None) -> None:
        q = self._t("sessoes").delete().eq("usuario_id", usuario_id)
        if exceto:
            q = q.neq("token_hash", exceto)
        q.execute()

    # ---------- conta compartilhada ----------
    def criar_convite(self, codigo_hash: str, paciente_id: str, expira: datetime, papel: str = "familiar",
                      criado_por: str | None = None) -> None:
        linha = {"codigo_hash": codigo_hash, "paciente_id": paciente_id, "expira_em": expira.isoformat()}
        try:
            self._t("convites").insert({**linha, "papel": papel, "criado_por": criado_por}).execute()
        except Exception:
            if papel != "familiar":   # sem o arquivo 22 não dá para guardar o papel: não cria o convite errado
                raise
            self._t("convites").insert(linha).execute()

    def listar_convites(self, paciente_id: str) -> list[dict]:
        """Convites ainda válidos (não usados, não cancelados, não vencidos)."""
        return (self._t("convites").select("codigo_hash,papel,criado_em,expira_em").eq("paciente_id", paciente_id)
                .is_("usado_em", "null").is_("cancelado_em", "null").gt("expira_em", agora().isoformat())
                .order("criado_em", desc=True).execute().data or [])

    def cancelar_convite(self, paciente_id: str, codigo_hash: str) -> None:
        (self._t("convites").update({"cancelado_em": agora().isoformat()}).eq("paciente_id", paciente_id)
         .eq("codigo_hash", codigo_hash).is_("usado_em", "null").execute())

    def aceitar_convite(self, codigo_hash: str, cuidador_id: str) -> str | None:
        r = self.c.rpc("aceitar_convite", {"p_codigo_hash": codigo_hash, "p_cuidador": cuidador_id}).execute()
        return str(r.data) if r.data else None

    def ver_convite(self, codigo_hash: str) -> dict | None:
        """Devolve paciente_id, nome, valido (sem gastar o código)."""
        try:
            r = (self._t("convites").select("paciente_id,expira_em,usado_em,cancelado_em").eq("codigo_hash", codigo_hash)
                 .limit(1).execute())
        except Exception:   # sem o arquivo database/22 a coluna cancelado_em não existe (e nada foi cancelado)
            r = (self._t("convites").select("paciente_id,expira_em,usado_em").eq("codigo_hash", codigo_hash)
                 .limit(1).execute())
        if not r.data:
            return None
        c = r.data[0]
        p = self._t("perfis").select("nome").eq("usuario_id", c["paciente_id"]).limit(1).execute()
        valido = not c["usado_em"] and not c.get("cancelado_em") and para_datetime(c["expira_em"]) > agora()
        return {"paciente_id": str(c["paciente_id"]), "nome": (p.data[0]["nome"] if p.data else "") or "",
                "valido": valido}

    def listar_pacientes(self, cuidador_id: str) -> list[dict]:
        return self.c.rpc("listar_pacientes", {"p_cuidador": cuidador_id}).execute().data or []

    def listar_cuidadores(self, paciente_id: str) -> list[dict]:
        return self.c.rpc("listar_cuidadores", {"p_paciente": paciente_id}).execute().data or []

    def remover_acesso(self, paciente_id: str, cuidador_id: str) -> None:
        (self._t("acessos").delete().eq("paciente_id", paciente_id).eq("cuidador_id", cuidador_id).execute())

    # ---------- permissões por paciente e auditoria (Central 3.0) ----------
    def permissoes_vinculo(self, paciente_id: str, ator_id: str) -> dict | None:
        r = (self._t("permissoes_paciente").select("*").eq("paciente_id", paciente_id)
             .eq("ator_id", ator_id).eq("status", "ativo").limit(1).execute())
        return r.data[0] if r.data else None

    def revogar_vinculo(self, paciente_id: str, ator_id: str, por: str) -> None:
        """Marca como revogada (a linha fica como histórico)."""
        (self._t("permissoes_paciente").update({"status": "revogado", "revogado_em": agora().isoformat(),
                                                "revogado_por": por})
         .eq("paciente_id", paciente_id).eq("ator_id", ator_id).eq("status", "ativo").execute())

    def registrar_auditoria(self, dados: dict) -> None:
        self._t("auditoria_acessos").insert(dados).execute()

    def definir_permissoes(self, paciente_id: str, ator_id: str, papel: str, permissoes: list[str], por: str) -> None:
        (self._t("permissoes_paciente").update({"papel": papel, "permissoes": sorted(permissoes), "personalizado": True,
                                                "atualizado_em": agora().isoformat(), "atualizado_por": por,
                                                "revisado_em": agora().isoformat(), "revisado_por": por})
         .eq("paciente_id", paciente_id).eq("ator_id", ator_id).eq("status", "ativo").execute())

    # Central em lote (arquivo database/29): vínculos do ator e dados de vários pacientes numa consulta
    def vinculos_do_ator(self, ator_id: str) -> list[dict]:
        return (self._t("permissoes_paciente").select("*").eq("ator_id", ator_id).eq("status", "ativo")
                .execute().data or [])

    def central_lote(self, ator_id: str, pacientes: list[str], desde: date, dia: date,
                     sinais_desde: datetime, aplic_desde: datetime) -> list[dict]:
        return self.c.rpc("central_lote", {
            "p_ator": ator_id, "p_pacientes": list(pacientes), "p_desde": desde.isoformat(), "p_dia": dia.isoformat(),
            "p_sinais_desde": sinais_desde.isoformat(), "p_aplic_desde": aplic_desde.isoformat()}).execute().data or []

    # onboarding (arquivo database/31): progresso da configuração inicial da própria conta
    def obter_onboarding(self, usuario_id: str) -> dict | None:
        r = self._t("onboarding").select("*").eq("usuario_id", usuario_id).limit(1).execute().data
        return r[0] if r else None

    def salvar_onboarding(self, usuario_id: str, dados: dict) -> None:
        self._t("onboarding").upsert({**dados, "usuario_id": usuario_id, "atualizado_em": agora().isoformat()},
                                     on_conflict="usuario_id").execute()

    # revisão dos vínculos antigos (arquivo database/27)
    def revisao_vinculos(self, paciente_id: str) -> list[dict]:
        return self.c.rpc("revisao_vinculos", {"p_paciente": paciente_id}).execute().data or []

    def confirmar_vinculo(self, paciente_id: str, ator_id: str) -> bool:
        return bool(self.c.rpc("confirmar_vinculo", {"p_paciente": paciente_id, "p_ator": ator_id}).execute().data)

    def historico_acessos(self, paciente_id: str) -> list[dict]:
        return self.c.rpc("historico_acessos", {"p_paciente": paciente_id}).execute().data or []

    # ---------- instituições (Central 3.0, fase 4; regras nas funções do arquivo database/23) ----------
    def acesso_institucional(self, paciente_id: str, ator_id: str) -> list[dict]:
        return self.c.rpc("acesso_institucional", {"p_paciente": paciente_id, "p_ator": ator_id}).execute().data or []

    def pacientes_institucionais(self, ator_id: str) -> list[dict]:
        return self.c.rpc("pacientes_institucionais", {"p_ator": ator_id}).execute().data or []

    def atendentes_institucionais(self, paciente_id: str) -> list[dict]:
        return self.c.rpc("atendentes_institucionais", {"p_paciente": paciente_id}).execute().data or []

    def rpc_org(self, funcao: str, params: dict):
        """Chama só as funções de instituição e da plataforma (org_*, paciente_*, plataforma_*,
        pode_criar_instituicao). O erro vem com a mensagem do banco."""
        if not (funcao.startswith(("org_", "paciente_", "plataforma_")) or funcao == "pode_criar_instituicao"):
            raise ValueError(funcao)
        try:
            return self.c.rpc(funcao, params).execute().data
        except Exception as erro:
            msg = getattr(erro, "message", None) or (erro.args[0].get("message") if erro.args and isinstance(erro.args[0], dict) else None)
            if msg:
                raise ErroBanco(msg) from erro
            raise

    def adotar_dados_antigos(self, usuario_id: str) -> None:
        self.c.rpc("adotar_dados_antigos", {"p_usuario": usuario_id}).execute()

    # ---------- configurações ----------
    def obter_config(self, chave: str) -> str | None:
        r = self._t("configuracoes").select("valor").eq("chave", chave).limit(1).execute()
        return r.data[0]["valor"] if r.data else None

    # ---------- perfil ----------
    def obter_perfil(self, criar: bool = True) -> dict:
        r = self._t("perfis").select("*").eq("usuario_id", self.uid).limit(1).execute()
        if r.data:
            return r.data[0]
        if criar:   # só o próprio paciente cria o perfil ao abrir o app
            self._t("perfis").upsert({"usuario_id": self.uid}).execute()
        return dict(PERFIL_PADRAO)

    def salvar_perfil(self, **campos) -> None:
        campos = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in campos.items()}
        campos["atualizado_em"] = agora().isoformat()
        self._t("perfis").upsert({"usuario_id": self.uid, **campos}).execute()

    # ---------- medicamentos ----------
    def listar_medicamentos(self) -> list[dict]:
        # ativos e ainda dentro do prazo (ate vazio = uso contínuo)
        return (self._t("medicamentos").select("*").eq("usuario_id", self.uid).eq("ativo", True)
                .or_(f"ate.is.null,ate.gte.{agora().date().isoformat()}").order("nome").execute().data)

    def medicamentos_desde(self, inicio: date) -> list[dict]:
        # para relatórios: inclui tratamentos que terminaram dentro do período
        return (self._t("medicamentos").select("*").eq("usuario_id", self.uid).eq("ativo", True)
                .or_(f"ate.is.null,ate.gte.{inicio.isoformat()}").order("nome").execute().data)

    def tratamentos_concluidos(self, desde: date) -> list[dict]:
        """Remédios com prazo que terminaram entre `desde` e ontem (mais recentes primeiro)."""
        return (self._t("medicamentos").select("*").eq("usuario_id", self.uid).eq("ativo", True)
                .lt("ate", agora().date().isoformat()).gte("ate", desde.isoformat())
                .order("ate", desc=True).limit(30).execute().data)

    def criar_medicamento(self, dados: dict) -> dict:
        return self._t("medicamentos").insert({**_serial(dados), "usuario_id": self.uid}).execute().data[0]

    def atualizar_medicamento(self, med_id: str, dados: dict) -> None:
        self._t("medicamentos").update(_serial(dados)).eq("id", med_id).eq("usuario_id", self.uid).execute()

    def excluir_medicamento(self, med_id: str) -> None:
        # exclusão lógica: o histórico de doses continua valendo nos relatórios
        self._t("medicamentos").update({"ativo": False}).eq("id", med_id).eq("usuario_id", self.uid).execute()

    def repor_estoque(self, med_id: str, quantidade: int) -> None:
        self.c.rpc("repor_estoque", {"p_usuario": self.uid, "p_medicamento": med_id, "p_quantidade": int(quantidade)}).execute()

    # ---------- doses ----------
    def doses_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return (self._t("doses_tomadas").select("*")
                .eq("usuario_id", self.uid).gte("data", inicio.isoformat()).lte("data", fim.isoformat()).execute().data)

    def marcar_dose(self, med_id: str, dia: date, horario: str, tomado_em: datetime | None = None) -> None:
        self.c.rpc("marcar_dose", {
            "p_usuario": self.uid, "p_medicamento": med_id, "p_data": dia.isoformat(), "p_horario": horario,
            "p_tomado_em": (tomado_em or agora()).isoformat(), "p_por": self._quem(),
        }).execute()

    def desmarcar_dose(self, med_id: str, dia: date, horario: str) -> None:
        self.c.rpc("desmarcar_dose", {"p_usuario": self.uid, "p_medicamento": med_id,
                                          "p_data": dia.isoformat(), "p_horario": horario}).execute()

    def inserir_doses(self, linhas: list[dict]) -> None:
        if linhas:
            self._t("doses_tomadas").upsert([{"registrado_por": self._quem(), "registrado_via": "app",
                                              **_serial(l), "usuario_id": self.uid} for l in linhas],
                                                 on_conflict="medicamento_id,data,horario").execute()

    # ---------- alterações no tratamento ----------
    def registrar_alteracao(self, med_id: str, nome: str, tipo: str, mudancas: str, motivo: str = "") -> None:
        self._t("alteracoes_tratamento").insert({
            "usuario_id": self.uid, "medicamento_id": med_id, "medicamento": nome, "tipo": tipo, "mudancas": mudancas, "motivo": motivo,
            "registrado_em": agora().isoformat(), "registrado_por": self._quem(), "registrado_via": "app",
        }).execute()

    def listar_alteracoes(self, desde: datetime | None = None, med_id: str | None = None) -> list[dict]:
        q = self._t("alteracoes_tratamento").select("*").eq("usuario_id", self.uid)
        if desde:
            q = q.gte("registrado_em", desde.isoformat())
        if med_id:
            q = q.eq("medicamento_id", med_id)
        return q.order("registrado_em", desc=True).limit(300).execute().data

    # ---------- recusas (a pessoa avisou que não vai tomar a dose) ----------
    def recusas_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return (self._t("doses_recusadas").select("*").eq("usuario_id", self.uid)
                .gte("data", inicio.isoformat()).lte("data", fim.isoformat()).execute().data)

    def recusar_dose(self, med_id: str, dia: date, horario: str, motivo: str, observacao: str = "") -> None:
        self._t("doses_recusadas").upsert({
            "usuario_id": self.uid, "medicamento_id": med_id, "data": dia.isoformat(), "horario": horario,
            "motivo": motivo, "observacao": observacao, "registrado_em": agora().isoformat(),
            "registrado_por": self._quem(), "registrado_via": "app",
        }, on_conflict="medicamento_id,data,horario").execute()

    def desfazer_recusa(self, med_id: str, dia: date, horario: str) -> None:
        (self._t("doses_recusadas").delete().eq("usuario_id", self.uid).eq("medicamento_id", med_id)
         .eq("data", dia.isoformat()).eq("horario", horario).execute())

    # ---------- sinais vitais ----------
    def ultimo_registro(self) -> dict | None:
        """Último registro (dose, recusa, sinal ou sintoma) e quem fez."""
        achados = []
        for tabela, col, tipo in (("doses_tomadas", "tomado_em", "dose"), ("doses_recusadas", "registrado_em", "recusa"),
                                  ("sinais_vitais", "medido_em", "sinal"), ("sintomas", "registrado_em", "sintoma")):
            try:
                r = (self._t(tabela).select(f"{col},registrado_por").eq("usuario_id", self.uid)
                     .not_.is_(col, "null").order(col, desc=True).limit(1).execute().data)
            except Exception:  # tabela de um arquivo ainda não rodado
                continue
            if r:
                achados.append({"quando": r[0][col], "por": r[0].get("registrado_por"), "tipo": tipo})
        if not achados:
            return None
        u = max(achados, key=lambda a: para_datetime(a["quando"]))
        if u["por"]:
            conta = (self._t("usuarios").select("email").eq("id", u["por"]).limit(1).execute().data or [{}])[0]
            pf = (self._t("perfis").select("nome").eq("usuario_id", u["por"]).limit(1).execute().data or [{}])[0]
            u["por_nome"] = pf.get("nome") or conta.get("email") or ""
        return u

    def listar_sinais(self, desde: datetime) -> list[dict]:
        return (self._t("sinais_vitais").select("*").eq("usuario_id", self.uid).gte("medido_em", desde.isoformat())
                .order("medido_em", desc=True).execute().data)

    def criar_sinal(self, tipo: str, valor1: int, valor2: int | None, medido_em: datetime | None = None) -> None:
        self._t("sinais_vitais").insert({
            "usuario_id": self.uid, "tipo": tipo, "valor1": int(valor1), "valor2": int(valor2) if valor2 is not None else None,
            "medido_em": (medido_em or agora()).isoformat(),
            "registrado_por": self._quem(), "registrado_via": "app",
        }).execute()

    def excluir_sinal(self, sinal_id: str) -> None:
        self._t("sinais_vitais").delete().eq("id", sinal_id).eq("usuario_id", self.uid).execute()

    # ---------- injeções ----------
    def listar_aplicacoes(self, desde: datetime, med_id: str | None = None) -> list[dict]:
        q = self._t("aplicacoes").select("*").eq("usuario_id", self.uid).gte("aplicado_em", desde.isoformat())
        if med_id:
            q = q.eq("medicamento_id", med_id)
        return q.order("aplicado_em", desc=True).limit(500).execute().data

    def registrar_aplicacao(self, dados: dict) -> None:
        if dados.get("horario"):            # uma aplicação por dose: a nova substitui a anterior
            self.excluir_aplicacao_da_dose(dados["medicamento_id"], dados["data"], dados["horario"])
        self._t("aplicacoes").insert({**_serial(dados), "usuario_id": self.uid, "registrado_em": agora().isoformat(),
                                      "registrado_por": self._quem(), "registrado_via": "app"}).execute()

    def excluir_aplicacao(self, aplicacao_id: str) -> None:
        self._t("aplicacoes").delete().eq("id", aplicacao_id).eq("usuario_id", self.uid).execute()

    def excluir_aplicacao_da_dose(self, med_id: str, dia: date, horario: str) -> None:
        (self._t("aplicacoes").delete().eq("usuario_id", self.uid).eq("medicamento_id", med_id)
         .eq("data", dia.isoformat() if isinstance(dia, date) else dia).eq("horario", horario).execute())

    # ---------- diário de sintomas ----------
    def listar_sintomas(self, desde: datetime) -> list[dict]:
        return (self._t("sintomas").select("*").eq("usuario_id", self.uid).gte("inicio", desde.isoformat())
                .order("inicio", desc=True).limit(500).execute().data)

    def criar_sintoma(self, dados: dict) -> None:
        self._t("sintomas").insert({**_serial(dados), "usuario_id": self.uid, "registrado_em": agora().isoformat(),
                                    "registrado_por": self._quem(), "registrado_via": "app"}).execute()

    def excluir_sintoma(self, sintoma_id: str) -> None:
        self._t("sintomas").delete().eq("id", sintoma_id).eq("usuario_id", self.uid).execute()

    # ---------- água ----------
    def agua_do_dia(self, dia: date) -> int:
        r = (self._t("agua").select("copos").eq("usuario_id", self.uid).eq("dia", dia.isoformat())
             .limit(1).execute())
        return int(r.data[0]["copos"]) if r.data else 0

    def somar_agua(self, dia: date, delta: int) -> int:
        r = self.c.rpc("agua_somar", {"p_usuario": self.uid, "p_dia": dia.isoformat(), "p_delta": delta}).execute()
        return int(r.data or 0)

    # ---------- consultas e exames ----------
    def listar_consultas(self, desde: date) -> list[dict]:
        return (self._t("consultas").select("*").eq("usuario_id", self.uid).gte("data", desde.isoformat())
                .order("data").order("hora", nullsfirst=False).execute().data)

    def salvar_consulta(self, consulta_id: str | None, dados: dict) -> None:
        # data ou hora podem ter mudado: os avisos do Telegram voltam a valer
        dados = {**_serial(dados), "aviso_vespera_em": None, "aviso_dia_em": None}
        if consulta_id:
            self._t("consultas").update(dados).eq("id", consulta_id).eq("usuario_id", self.uid).execute()
        else:
            self._t("consultas").insert({**dados, "usuario_id": self.uid}).execute()

    def excluir_consulta(self, consulta_id: str) -> None:
        self._t("consultas").delete().eq("id", consulta_id).eq("usuario_id", self.uid).execute()

    # ---------- segurança medicamentosa ----------
    def farmaco_cache(self, chaves: list[str]) -> dict[str, dict]:
        if not chaves:
            return {}
        r = self._t("farmaco_cache").select("chave,dados,buscado_em").in_("chave", chaves).execute()
        return {x["chave"]: x for x in r.data}

    def guardar_farmaco(self, chave: str, dados: dict) -> None:
        self._t("farmaco_cache").upsert({"chave": chave, "dados": dados, "buscado_em": agora().isoformat()}).execute()

    def listar_conferencias(self) -> list[dict]:
        return self._t("seguranca_conferencias").select("*").eq("usuario_id", self.uid).execute().data

    def conferir_sinal(self, chave: str, observacao: str = "") -> None:
        self._t("seguranca_conferencias").upsert(
            {"usuario_id": self.uid, "chave": chave, "observacao": observacao[:300], "conferido_em": agora().isoformat(),
             "registrado_por": self._quem(), "registrado_via": "app"}, on_conflict="usuario_id,chave").execute()

    def desfazer_conferencia(self, chave: str) -> None:
        self._t("seguranca_conferencias").delete().eq("usuario_id", self.uid).eq("chave", chave).execute()

    # ---------- manutenção ----------
    def apagar_tudo(self) -> None:
        """Apaga os dados desta conta (a conta continua existindo)."""
        self._t("medicamentos").delete().eq("usuario_id", self.uid).execute()  # doses saem em cascata
        self._t("sinais_vitais").delete().eq("usuario_id", self.uid).execute()
        try:
            self._t("consultas").delete().eq("usuario_id", self.uid).execute()
        except Exception:  # arquivo 11 ainda não rodado
            pass
        try:
            self._t("agua").delete().eq("usuario_id", self.uid).execute()
        except Exception:  # arquivo 12 ainda não rodado
            pass
        try:
            self._t("sintomas").delete().eq("usuario_id", self.uid).execute()
        except Exception:  # arquivo 17 ainda não rodado
            pass
        try:
            self._t("aplicacoes").delete().eq("usuario_id", self.uid).execute()
        except Exception:  # arquivo 19 ainda não rodado
            pass
        try:
            self._t("seguranca_conferencias").delete().eq("usuario_id", self.uid).execute()
            self._t("perfis").upsert({"usuario_id": self.uid, "alergias": []}).execute()
        except Exception:  # arquivo 20 ainda não rodado
            pass
        self._t("perfis").upsert({"usuario_id": self.uid, **PERFIL_PADRAO}).execute()


def _serial(dados: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in dados.items()}
