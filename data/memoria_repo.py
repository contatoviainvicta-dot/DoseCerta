"""Repositório em memória (modo demonstração).

Usado quando o Supabase não está configurado. Os dados duram só enquanto a aba
estiver aberta. Segue as mesmas regras do banco, inclusive o ajuste de estoque.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta

from core.tempo import agora, para_data, para_datetime
from data.supabase_repo import PERFIL_PADRAO


class MemoriaRepo:
    def __init__(self, armazem: dict, usuario_id: str | None = None):
        self.contas = armazem.setdefault("usuarios", {})       # e-mail -> conta
        self.sessoes = armazem.setdefault("sessoes", {})       # resumo da chave -> lembrança
        self.convites = armazem.setdefault("convites", {})
        self.acessos = armazem.setdefault("acessos", [])       # (paciente, cuidador)
        self.permissoes = armazem.setdefault("permissoes", [])  # histórico de vínculos (Central 3.0)
        self.auditoria = armazem.setdefault("auditoria", [])
        self.tentativas = armazem.setdefault("tentativas_login", {})   # resumo do e-mail -> situação
        self.armazem_dados = armazem.setdefault("dados", {})
        self.farmacos = armazem.setdefault("farmaco_cache", {})  # igual para todas as contas
        self.db = armazem.setdefault("dados", {}).setdefault(usuario_id or "-", {})
        self.uid = usuario_id
        self.autor = usuario_id
        self._armazem = armazem
        self._preparar()

    def _quem(self) -> str:
        """Quem está registrando. Sem autor, a gravação é recusada (nunca sai em nome do paciente)."""
        if not self.autor:
            raise RuntimeError("Registro sem autor: operação recusada.")
        return str(self.autor)

    def _preparar(self) -> None:
        self.db.setdefault("perfil", dict(PERFIL_PADRAO)).setdefault("alergias", [])
        self.db.setdefault("medicamentos", [])
        self.db.setdefault("doses", [])
        self.db.setdefault("sinais", [])
        self.db.setdefault("consultas", [])
        self.db.setdefault("agua", {})
        self.db.setdefault("recusas", [])
        self.db.setdefault("alteracoes", [])
        self.db.setdefault("sintomas", [])
        self.db.setdefault("aplicacoes", [])
        self.db.setdefault("conferencias", {})

    # ---------- contas ----------
    def buscar_usuario(self, email: str) -> dict | None:
        c = self.contas.get(email)
        return dict(c) if c else None

    def criar_usuario(self, email: str, senha_hash: str) -> dict:
        self.contas[email] = {"id": str(uuid.uuid4()), "email": email, "senha_hash": senha_hash}
        return dict(self.contas[email])

    def registrar_acesso(self, usuario_id: str) -> None:
        pass

    # limite de tentativas de login (igual às funções do arquivo database/24)
    def login_situacao(self, chave: str) -> datetime | None:
        ate = self.tentativas.get(chave, {}).get("bloqueado_ate")
        return ate if ate and ate > agora() else None

    def login_falhou(self, chave: str, usuario_id: str | None, limite: int = 5, minutos: int = 15) -> datetime | None:
        t = self.tentativas.setdefault(chave, {"falhas": 0, "ultima": agora()})
        t["falhas"] = 1 if t["ultima"] < agora() - timedelta(minutes=minutos) else t["falhas"] + 1
        t["ultima"] = agora()
        if t["falhas"] < limite:
            return None
        t["falhas"], t["bloqueado_ate"] = 0, agora() + timedelta(minutes=minutos)
        if usuario_id:
            self.auditoria.append({"id": len(self.auditoria) + 1, "quando": agora(), "ator_id": None,
                                   "paciente_id": usuario_id, "acao": "login_bloqueado", "resultado": "negado"})
        return t["bloqueado_ate"]

    def login_ok(self, chave: str) -> None:
        self.tentativas.pop(chave, None)

    def atividade_conta(self, paciente_id: str, dias: int = 30) -> list[dict]:
        desde = agora() - timedelta(days=max(1, min(dias, 365)))
        linhas = [a for a in self.auditoria if a.get("paciente_id") == paciente_id
                  and a.get("ator_id") != paciente_id and para_datetime(a.get("quando") or agora()) > desde]
        saida = []
        for a in sorted(linhas, key=lambda a: para_datetime(a.get("quando") or agora()), reverse=True)[:200]:
            ator = self._resumo_conta(a["ator_id"]) if a.get("ator_id") else None
            saida.append({"quando": a.get("quando") or agora(), "ator_id": a.get("ator_id"),
                          "ator": (ator["nome"] or ator["email"]) if ator else None, "organizacao": None,
                          "acao": a["acao"], "permissao": a.get("permissao"), "resultado": a["resultado"]})
        return saida

    def _conta(self, usuario_id: str) -> dict | None:
        return next((c for c in self.contas.values() if c["id"] == usuario_id), None)

    def salvar_senha(self, usuario_id: str, senha_hash: str) -> None:
        if c := self._conta(usuario_id):
            c.update(senha_hash=senha_hash, codigo_hash=None, codigo_expira=None, codigo_tentativas=0)

    def salvar_codigo(self, usuario_id: str, codigo_hash: str, expira) -> None:
        if c := self._conta(usuario_id):
            c.update(codigo_hash=codigo_hash, codigo_expira=expira.isoformat(), codigo_tentativas=0)

    def contar_tentativa(self, usuario_id: str, tentativas: int) -> None:
        if c := self._conta(usuario_id):
            c["codigo_tentativas"] = tentativas

    def telegram_da_conta(self, usuario_id: str) -> int | None:
        return None  # sem Supabase não há Telegram

    # ---------- lembranças de login (só valem enquanto a aba estiver aberta) ----------
    def criar_sessao(self, token_hash: str, usuario_id: str, expira: datetime) -> None:
        self.sessoes[token_hash] = {"usuario_id": usuario_id, "expira_em": expira.isoformat(),
                                    "ultimo_uso": agora().isoformat()}

    def buscar_sessao(self, token_hash: str) -> dict | None:
        s = self.sessoes.get(token_hash)
        if not s:
            return None
        conta = self._conta(s["usuario_id"]) or {}
        return {**s, "email": conta.get("email")}

    def renovar_sessao(self, token_hash: str, expira: datetime) -> None:
        if s := self.sessoes.get(token_hash):
            s.update(expira_em=expira.isoformat(), ultimo_uso=agora().isoformat())

    def apagar_sessao(self, token_hash: str) -> None:
        self.sessoes.pop(token_hash, None)

    def apagar_sessoes(self, usuario_id: str, exceto: str | None = None) -> None:
        for k in [k for k, s in self.sessoes.items() if s["usuario_id"] == usuario_id and k != exceto]:
            del self.sessoes[k]

    # ---------- conta compartilhada ----------
    def criar_convite(self, codigo_hash: str, paciente_id: str, expira: datetime, papel: str = "familiar",
                      criado_por: str | None = None) -> None:
        self.convites[codigo_hash] = {"paciente_id": paciente_id, "expira_em": expira, "usado": False,
                                      "papel": papel, "criado_em": agora(), "cancelado": False}

    def listar_convites(self, paciente_id: str) -> list[dict]:
        return sorted(({"codigo_hash": h, "papel": c.get("papel", "familiar"), "criado_em": c.get("criado_em", agora()),
                        "expira_em": c["expira_em"]} for h, c in self.convites.items()
                       if c["paciente_id"] == paciente_id and not c["usado"] and not c.get("cancelado")
                       and c["expira_em"] > agora()), key=lambda c: c["criado_em"], reverse=True)

    def cancelar_convite(self, paciente_id: str, codigo_hash: str) -> None:
        c = self.convites.get(codigo_hash)
        if c and c["paciente_id"] == paciente_id and not c["usado"]:
            c["cancelado"] = True

    def aceitar_convite(self, codigo_hash: str, cuidador_id: str) -> str | None:
        c = self.convites.get(codigo_hash)
        if (not c or c["usado"] or c.get("cancelado") or c["expira_em"] < agora()
                or c["paciente_id"] == cuidador_id):
            return None
        c["usado"] = True
        if (c["paciente_id"], cuidador_id) not in self.acessos:
            self.acessos.append((c["paciente_id"], cuidador_id))
        from services.autorizador import PADRAO
        papel = c.get("papel", "familiar")
        if not self.permissoes_vinculo(c["paciente_id"], cuidador_id):
            self.permissoes.append({"paciente_id": c["paciente_id"], "ator_id": cuidador_id, "status": "ativo",
                                    "concedido_em": agora(), "origem": "convite"})
        for p in self.permissoes:
            if p["paciente_id"] == c["paciente_id"] and p["ator_id"] == cuidador_id and p["status"] == "ativo":
                p.update(papel=papel, permissoes=sorted(PADRAO[papel]), personalizado=papel != "familiar",
                         atualizado_por=c["paciente_id"])   # igual ao arquivo 22: o papel veio do convite
        return c["paciente_id"]

    def ver_convite(self, codigo_hash: str) -> dict | None:
        c = self.convites.get(codigo_hash)
        if not c:
            return None
        nome = self.armazem_dados.get(c["paciente_id"], {}).get("perfil", {}).get("nome", "")
        return {"paciente_id": c["paciente_id"], "nome": nome, "valido": not c["usado"] and not c.get("cancelado") and c["expira_em"] > agora()}

    def _resumo_conta(self, usuario_id: str) -> dict:
        conta = self._conta(usuario_id) or {}
        perfil = self.armazem_dados.get(usuario_id, {}).get("perfil", {})
        return {"id": usuario_id, "email": conta.get("email", ""), "nome": perfil.get("nome", "")}

    def listar_pacientes(self, cuidador_id: str) -> list[dict]:
        return [self._resumo_conta(p) for p, c in self.acessos if c == cuidador_id]

    def listar_cuidadores(self, paciente_id: str) -> list[dict]:
        return [self._resumo_conta(c) for p, c in self.acessos if p == paciente_id]

    def remover_acesso(self, paciente_id: str, cuidador_id: str) -> None:
        self.acessos[:] = [a for a in self.acessos if a != (paciente_id, cuidador_id)]
        self.revogar_vinculo(paciente_id, cuidador_id, None)

    # ---------- permissões por paciente e auditoria (Central 3.0) ----------
    def permissoes_vinculo(self, paciente_id: str, ator_id: str) -> dict | None:
        return next(({"papel": p["papel"], "permissoes": list(p["permissoes"]),
                      "personalizado": p.get("personalizado", False)} for p in self.permissoes
                     if p["paciente_id"] == paciente_id and p["ator_id"] == ator_id and p["status"] == "ativo"),
                    None)

    def revogar_vinculo(self, paciente_id: str, ator_id: str, por: str | None) -> None:
        for p in self.permissoes:
            if p["paciente_id"] == paciente_id and p["ator_id"] == ator_id and p["status"] == "ativo":
                p.update(status="revogado", revogado_em=agora(), revogado_por=por)

    def registrar_auditoria(self, dados: dict) -> None:
        self.auditoria.append({**dados, "quando": agora()})

    def definir_permissoes(self, paciente_id: str, ator_id: str, papel: str, permissoes: list[str], por: str) -> None:
        for p in self.permissoes:
            if p["paciente_id"] == paciente_id and p["ator_id"] == ator_id and p["status"] == "ativo":
                p.update(papel=papel, permissoes=sorted(permissoes), personalizado=True, atualizado_por=por,
                         revisado_em=agora(), revisado_por=por)

    # Central em lote (mesma regra do arquivo database/29)
    def vinculos_do_ator(self, ator_id: str) -> list[dict]:
        return [dict(p) for p in self.permissoes if p["ator_id"] == ator_id and p["status"] == "ativo"]

    def central_lote(self, ator_id: str, pacientes: list[str], desde: date, dia: date,
                     sinais_desde: datetime, aplic_desde: datetime) -> list[dict]:
        saida = []
        for pid in pacientes:
            if pid != ator_id and not self.permissoes_vinculo(pid, ator_id):
                continue                      # sem vínculo ativo: nem volta
            r = MemoriaRepo(self._armazem, pid)
            saida.append({"paciente_id": pid, "dados": {
                "perfil": r.obter_perfil(criar=False), "medicamentos": r.medicamentos_desde(desde),
                "doses": r.doses_no_periodo(desde, dia), "recusas": r.recusas_no_periodo(desde, dia),
                "sinais": r.listar_sinais(sinais_desde), "consultas": r.listar_consultas(dia),
                "aplicacoes": r.listar_aplicacoes(aplic_desde), "conferencias": r.listar_conferencias(),
                "ultimo": r.ultimo_registro()}})
        return saida

    def ultimo_registro(self) -> dict | None:
        itens = [(x.get(col), x.get("registrado_por"), tipo)
                 for chave, col, tipo in (("doses", "tomado_em", "dose"), ("recusas", "registrado_em", "recusa"),
                                          ("sinais", "medido_em", "sinal"), ("sintomas", "registrado_em", "sintoma"))
                 for x in self.db.get(chave, []) if x.get(col)]
        if not itens:
            return None
        quando, por, tipo = max(itens, key=lambda i: para_datetime(i[0]))
        conta = next((c for c in self.contas.values() if c["id"] == por), {})
        nome = ((self.armazem_dados.get(por) or {}).get("perfil") or {}).get("nome") if por else None
        return {"quando": quando, "por": por, "tipo": tipo, "por_nome": nome or conta.get("email") or ""}

    # onboarding (mesma tabela do arquivo database/31)
    def obter_onboarding(self, usuario_id: str) -> dict | None:
        o = self._armazem.setdefault("onboarding", {}).get(usuario_id)
        return dict(o, etapas_concluidas=list(o["etapas_concluidas"]), etapas_puladas=list(o["etapas_puladas"])) if o else None

    def salvar_onboarding(self, usuario_id: str, dados: dict) -> None:
        tabela = self._armazem.setdefault("onboarding", {})
        atual = tabela.get(usuario_id) or {"usuario_id": usuario_id, "perfil": None, "etapa_atual": "boas_vindas",
                                            "etapas_concluidas": [], "etapas_puladas": [], "concluido_em": None,
                                            "origem": "app", "criado_em": agora().isoformat()}
        tabela[usuario_id] = {**atual, **dados, "usuario_id": usuario_id, "atualizado_em": agora().isoformat()}

    # revisão dos vínculos antigos (mesma regra do arquivo database/27)
    @staticmethod
    def _precisa_revisao(p: dict) -> bool:
        return (p["status"] == "ativo" and not p.get("personalizado") and not p.get("atualizado_por")
                and not p.get("revisado_em"))

    def revisao_vinculos(self, paciente_id: str) -> list[dict]:
        saida = []
        for p in self.permissoes:
            if p["paciente_id"] == paciente_id and self._precisa_revisao(p):
                conta = self._resumo_conta(p["ator_id"])
                fora = sum(1 for a in self.auditoria if a.get("paciente_id") == paciente_id
                           and a.get("ator_id") == p["ator_id"] and a.get("resultado") == "observado")
                saida.append({"ator_id": p["ator_id"], "nome": conta["nome"], "email": conta["email"],
                              "papel": p["papel"], "permissoes": list(p["permissoes"]), "origem": p.get("origem"),
                              "concedido_em": p.get("concedido_em"), "fora_do_permitido": fora})
        return saida

    def confirmar_vinculo(self, paciente_id: str, ator_id: str) -> bool:
        for p in self.permissoes:
            if p["paciente_id"] == paciente_id and p["ator_id"] == ator_id and p["status"] == "ativo":
                p.update(revisado_em=agora(), revisado_por=paciente_id, personalizado=True, atualizado_por=paciente_id)
                self.registrar_auditoria({"ator_id": paciente_id, "paciente_id": paciente_id,
                                          "acao": "permissoes_confirmadas", "resultado": "permitido",
                                          "detalhes": {"para": ator_id}})
                return True
        return False

    # instituições: só com o banco configurado (modo demonstração não tem)
    def acesso_institucional(self, paciente_id: str, ator_id: str) -> list[dict]:
        return []

    def pacientes_institucionais(self, ator_id: str) -> list[dict]:
        return []

    def atendentes_institucionais(self, paciente_id: str) -> list[dict]:
        return []

    def rpc_org(self, funcao: str, params: dict):
        from data.supabase_repo import ErroBanco
        if funcao == "org_minhas":          # modo demonstração: ninguém faz parte de instituição
            return []
        if funcao in ("plataforma_eh_admin", "pode_criar_instituicao"):   # demonstração: ninguém
            return False
        raise ErroBanco("As instituições só funcionam com o banco de dados configurado.")

    def historico_acessos(self, paciente_id: str) -> list[dict]:
        quem = {None: None, paciente_id: "paciente"}
        linhas = []
        for p in self.permissoes:
            if p["paciente_id"] != paciente_id:
                continue
            conta = self._resumo_conta(p["ator_id"])
            por = p.get("revogado_por")
            linhas.append({"ator_id": p["ator_id"], "email": conta["email"], "nome": conta["nome"], "papel": p["papel"],
                           "status": p["status"], "origem": p.get("origem", "convite"),
                           "concedido_em": p.get("concedido_em", agora()), "revogado_em": p.get("revogado_em"),
                           "revogado_por_nome": quem.get(por, "a própria pessoa" if por == p["ator_id"] else "outra pessoa")})
        return sorted(linhas, key=lambda x: x["revogado_em"] or x["concedido_em"], reverse=True)

    def adotar_dados_antigos(self, usuario_id: str) -> None:
        pass

    # ---------- configurações ----------
    def obter_config(self, chave: str) -> str | None:
        return None  # sem Supabase não há robô do Telegram

    # ---------- perfil ----------
    def obter_perfil(self, criar: bool = True) -> dict:
        return dict(self.db["perfil"])

    def salvar_perfil(self, **campos) -> None:
        self.db["perfil"].update({k: (v.isoformat() if isinstance(v, date) else v) for k, v in campos.items()})

    # ---------- medicamentos ----------
    def _med(self, med_id: str) -> dict | None:
        return next((m for m in self.db["medicamentos"] if m["id"] == med_id), None)

    def listar_medicamentos(self) -> list[dict]:
        dia = agora().date().isoformat()
        return sorted((dict(m) for m in self.db["medicamentos"]
                       if m.get("ativo", True) and (not m.get("ate") or m["ate"] >= dia)), key=lambda m: m["nome"])

    def medicamentos_desde(self, inicio: date) -> list[dict]:
        ini = inicio.isoformat()
        return sorted((dict(m) for m in self.db["medicamentos"]
                       if m.get("ativo", True) and (not m.get("ate") or m["ate"] >= ini)), key=lambda m: m["nome"])

    def tratamentos_concluidos(self, desde: date) -> list[dict]:
        hoje_, ini = agora().date().isoformat(), desde.isoformat()
        itens = [dict(m) for m in self.db["medicamentos"]
                 if m.get("ativo", True) and m.get("ate") and ini <= m["ate"] < hoje_]
        return sorted(itens, key=lambda m: m["ate"], reverse=True)[:30]

    def criar_medicamento(self, dados: dict) -> dict:
        med = {"id": str(uuid.uuid4()), "ativo": True, "desde": agora().date().isoformat(), **_serial(dados)}
        self.db["medicamentos"].append(med)
        return dict(med)

    def atualizar_medicamento(self, med_id: str, dados: dict) -> None:
        if m := self._med(med_id):
            m.update(_serial(dados))

    def excluir_medicamento(self, med_id: str) -> None:
        if m := self._med(med_id):
            m["ativo"] = False

    def repor_estoque(self, med_id: str, quantidade: int) -> None:
        if m := self._med(med_id):
            m["estoque"] += max(int(quantidade), 0)

    # ---------- doses ----------
    def doses_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return [dict(d) for d in self.db["doses"] if inicio <= para_data(d["data"]) <= fim]

    def _achar(self, med_id, dia, horario):
        k = (med_id, dia.isoformat(), horario)
        return next((d for d in self.db["doses"] if (d["medicamento_id"], d["data"], d["horario"]) == k), None)

    def marcar_dose(self, med_id: str, dia: date, horario: str, tomado_em: datetime | None = None) -> None:
        if self._achar(med_id, dia, horario):
            return
        self.desfazer_recusa(med_id, dia, horario)
        self.db["doses"].append({"medicamento_id": med_id, "data": dia.isoformat(), "horario": horario,
                                 "tomado_em": (tomado_em or agora()).isoformat(),
                                 "registrado_por": self._quem(), "registrado_via": "app"})
        if m := self._med(med_id):
            m["estoque"] = max(m["estoque"] - m.get("qtd_por_dose", 1), 0)

    def desmarcar_dose(self, med_id: str, dia: date, horario: str) -> None:
        if d := self._achar(med_id, dia, horario):
            self.db["doses"].remove(d)
            if m := self._med(med_id):
                m["estoque"] += m.get("qtd_por_dose", 1)

    def inserir_doses(self, linhas: list[dict]) -> None:
        for l in linhas:
            l = {"registrado_por": self._quem(), "registrado_via": "app", **_serial(l)}
            if not self._achar(l["medicamento_id"], para_data(l["data"]), l["horario"]):
                self.db["doses"].append(l)

    # ---------- alterações no tratamento ----------
    def registrar_alteracao(self, med_id: str, nome: str, tipo: str, mudancas: str, motivo: str = "") -> None:
        self.db["alteracoes"].append({"id": str(uuid.uuid4()), "medicamento_id": med_id, "medicamento": nome, "tipo": tipo,
                                      "mudancas": mudancas, "motivo": motivo, "registrado_em": agora().isoformat(),
                                      "registrado_por": self._quem(), "registrado_via": "app"})

    def listar_alteracoes(self, desde: datetime | None = None, med_id: str | None = None) -> list[dict]:
        return [dict(a) for a in self.db["alteracoes"]
                if (not desde or para_datetime(a["registrado_em"]) >= desde)
                and (not med_id or a["medicamento_id"] == med_id)]

    # ---------- recusas ----------
    def recusas_no_periodo(self, inicio: date, fim: date) -> list[dict]:
        return [dict(r) for r in self.db["recusas"] if inicio <= para_data(r["data"]) <= fim]

    def recusar_dose(self, med_id: str, dia: date, horario: str, motivo: str, observacao: str = "") -> None:
        self.desfazer_recusa(med_id, dia, horario)
        self.db["recusas"].append({"medicamento_id": med_id, "data": dia.isoformat(), "horario": horario,
                                   "motivo": motivo, "observacao": observacao, "registrado_em": agora().isoformat(),
                                   "registrado_por": self._quem(), "registrado_via": "app"})

    def desfazer_recusa(self, med_id: str, dia: date, horario: str) -> None:
        k = (med_id, dia.isoformat(), horario)
        self.db["recusas"] = [r for r in self.db["recusas"] if (r["medicamento_id"], r["data"], r["horario"]) != k]

    # ---------- sinais vitais ----------
    def listar_sinais(self, desde: datetime) -> list[dict]:
        itens = [dict(s) for s in self.db["sinais"] if para_datetime(s["medido_em"]) >= desde]
        return sorted(itens, key=lambda s: s["medido_em"], reverse=True)

    def criar_sinal(self, tipo: str, valor1: int, valor2: int | None, medido_em: datetime | None = None) -> None:
        self.db["sinais"].append({"id": str(uuid.uuid4()), "tipo": tipo, "valor1": int(valor1),
                                  "valor2": int(valor2) if valor2 is not None else None,
                                  "medido_em": (medido_em or agora()).isoformat(),
                                  "registrado_por": self._quem(), "registrado_via": "app"})

    def excluir_sinal(self, sinal_id: str) -> None:
        self.db["sinais"] = [s for s in self.db["sinais"] if s["id"] != sinal_id]

    # ---------- injeções ----------
    def listar_aplicacoes(self, desde: datetime, med_id: str | None = None) -> list[dict]:
        itens = [dict(a) for a in self.db["aplicacoes"] if para_datetime(a["aplicado_em"]) >= desde
                 and (not med_id or a["medicamento_id"] == med_id)]
        return sorted(itens, key=lambda a: a["aplicado_em"], reverse=True)

    def registrar_aplicacao(self, dados: dict) -> None:
        dados = _serial(dados)
        if dados.get("horario"):
            self.excluir_aplicacao_da_dose(dados["medicamento_id"], dados["data"], dados["horario"])
        self.db["aplicacoes"].append({"id": str(uuid.uuid4()), **dados, "registrado_em": agora().isoformat(),
                                      "registrado_por": self._quem(), "registrado_via": "app"})

    def excluir_aplicacao(self, aplicacao_id: str) -> None:
        self.db["aplicacoes"] = [a for a in self.db["aplicacoes"] if a["id"] != aplicacao_id]

    def excluir_aplicacao_da_dose(self, med_id: str, dia, horario: str) -> None:
        k = (med_id, str(dia)[:10], horario)
        self.db["aplicacoes"] = [a for a in self.db["aplicacoes"]
                                 if (a["medicamento_id"], str(a["data"])[:10], a.get("horario")) != k]

    # ---------- diário de sintomas ----------
    def listar_sintomas(self, desde: datetime) -> list[dict]:
        itens = [dict(s) for s in self.db["sintomas"] if para_datetime(s["inicio"]) >= desde]
        return sorted(itens, key=lambda s: s["inicio"], reverse=True)

    def criar_sintoma(self, dados: dict) -> None:
        self.db["sintomas"].append({"id": str(uuid.uuid4()), **_serial(dados), "registrado_em": agora().isoformat(),
                                    "registrado_por": self._quem(), "registrado_via": "app"})

    def excluir_sintoma(self, sintoma_id: str) -> None:
        self.db["sintomas"] = [s for s in self.db["sintomas"] if s["id"] != sintoma_id]

    # ---------- água ----------
    def agua_do_dia(self, dia: date) -> int:
        return self.db["agua"].get(dia.isoformat(), 0)

    def somar_agua(self, dia: date, delta: int) -> int:
        total = min(max(self.agua_do_dia(dia) + delta, 0), 40)
        self.db["agua"][dia.isoformat()] = total
        return total

    # ---------- consultas e exames ----------
    def listar_consultas(self, desde: date) -> list[dict]:
        ini = desde.isoformat()
        itens = [dict(c) for c in self.db["consultas"] if c["data"] >= ini]
        return sorted(itens, key=lambda c: (c["data"], c.get("hora") or "99:99"))

    def salvar_consulta(self, consulta_id: str | None, dados: dict) -> None:
        dados = _serial(dados)
        if consulta_id:
            for c in self.db["consultas"]:
                if c["id"] == consulta_id:
                    c.update(dados)
        else:
            self.db["consultas"].append({"id": str(uuid.uuid4()), **dados})

    def excluir_consulta(self, consulta_id: str) -> None:
        self.db["consultas"] = [c for c in self.db["consultas"] if c["id"] != consulta_id]

    # ---------- segurança medicamentosa ----------
    def farmaco_cache(self, chaves: list[str]) -> dict[str, dict]:
        return {c: dict(self.farmacos[c]) for c in chaves if c in self.farmacos}

    def guardar_farmaco(self, chave: str, dados: dict) -> None:
        self.farmacos[chave] = {"chave": chave, "dados": dados, "buscado_em": agora().isoformat()}

    def listar_conferencias(self) -> list[dict]:
        return [dict(c) for c in self.db["conferencias"].values()]

    def conferir_sinal(self, chave: str, observacao: str = "") -> None:
        self.db["conferencias"][chave] = {"chave": chave, "observacao": observacao[:300],
                                          "conferido_em": agora().isoformat(), "registrado_por": self._quem(),
                                          "registrado_via": "app"}

    def desfazer_conferencia(self, chave: str) -> None:
        self.db["conferencias"].pop(chave, None)

    # ---------- manutenção ----------
    def apagar_tudo(self) -> None:
        self.db.clear()
        self._preparar()


def _serial(dados: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in dados.items()}
