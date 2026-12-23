"""Autorizador: confere, no servidor, se quem está usando o app pode fazer cada operação.

Esconder botões na tela é só conveniência; a segurança está aqui. Todo acesso aos
dados de um paciente passa por `RepoProtegido`, que:

* nega por padrão: uma operação sem regra nesta lista é sempre bloqueada;
* reconfere o vínculo no banco antes de cada gravação (acesso revogado vale na hora);
* reconfere também as leituras quando a última conferência tem mais de VALIDADE_LEITURA_S
  (tela parada, com a verificação automática de cada minuto);
* registra na auditoria as tentativas negadas, sem guardar dado clínico.

Modo "observar" (padrão da Fase 1): a falta de uma permissão específica só é
registrada, sem bloquear. Falta de vínculo e operações exclusivas do paciente
são bloqueadas em qualquer modo.
"""
from __future__ import annotations

from time import monotonic

# ---------- permissões ----------
VISUALIZAR_MEDICAMENTOS = "visualizar_medicamentos"
GERENCIAR_MEDICAMENTOS = "gerenciar_medicamentos"      # criar, editar, suspender (prescrição)
REGISTRAR_DOSES = "registrar_doses"
VISUALIZAR_HISTORICO_DOSES = "visualizar_historico_doses"
REGISTRAR_SINAIS_VITAIS = "registrar_sinais_vitais"
REGISTRAR_SINTOMAS = "registrar_sintomas"
VISUALIZAR_RELATORIOS = "visualizar_relatorios"
VISUALIZAR_CONSULTAS = "visualizar_consultas"
GERENCIAR_CONSULTAS = "gerenciar_consultas"
GERENCIAR_CUIDADORES = "gerenciar_cuidadores"          # contato do cuidador, Telegram, convites
VISUALIZAR_ESTOQUE = "visualizar_estoque"
GERENCIAR_ESTOQUE = "gerenciar_estoque"
EDITAR_PERFIL = "editar_perfil"

TODAS = frozenset({
    VISUALIZAR_MEDICAMENTOS, GERENCIAR_MEDICAMENTOS, REGISTRAR_DOSES, VISUALIZAR_HISTORICO_DOSES,
    REGISTRAR_SINAIS_VITAIS, REGISTRAR_SINTOMAS, VISUALIZAR_RELATORIOS, VISUALIZAR_CONSULTAS,
    GERENCIAR_CONSULTAS, GERENCIAR_CUIDADORES, VISUALIZAR_ESTOQUE, GERENCIAR_ESTOQUE, EDITAR_PERFIL,
})

# Iguais à função permissoes_padrao() do arquivo database/21_central.sql (há um teste que confere)
PADRAO = {
    "paciente": TODAS,
    "familiar": TODAS - {GERENCIAR_CUIDADORES},
    "cuidador": frozenset({
        VISUALIZAR_MEDICAMENTOS, REGISTRAR_DOSES, VISUALIZAR_HISTORICO_DOSES, REGISTRAR_SINAIS_VITAIS,
        REGISTRAR_SINTOMAS, VISUALIZAR_RELATORIOS, VISUALIZAR_CONSULTAS, VISUALIZAR_ESTOQUE}),
    # papéis de instituição (arquivo database/23): o paciente ainda escolhe o que libera
    "supervisor": frozenset({
        VISUALIZAR_MEDICAMENTOS, REGISTRAR_DOSES, VISUALIZAR_HISTORICO_DOSES, REGISTRAR_SINAIS_VITAIS,
        REGISTRAR_SINTOMAS, VISUALIZAR_RELATORIOS, VISUALIZAR_CONSULTAS, GERENCIAR_CONSULTAS,
        VISUALIZAR_ESTOQUE, GERENCIAR_ESTOQUE}),
    "profissional_saude": frozenset({
        VISUALIZAR_MEDICAMENTOS, VISUALIZAR_HISTORICO_DOSES, REGISTRAR_SINAIS_VITAIS, REGISTRAR_SINTOMAS,
        VISUALIZAR_RELATORIOS, VISUALIZAR_CONSULTAS, VISUALIZAR_ESTOQUE}),
    "admin_institucional": frozenset(),   # administra a instituição, sem dado clínico
}

# TETO: o máximo que cada papel pode ter, mesmo que alguém marque mais (vale também para vínculos antigos).
# Cuidador, supervisor e profissional de saúde nunca alteram a receita nem gerenciam cuidadores.
_SEM_RECEITA = TODAS - {GERENCIAR_MEDICAMENTOS, GERENCIAR_CUIDADORES}
TETO = {
    "familiar": TODAS - {GERENCIAR_CUIDADORES},
    "cuidador": _SEM_RECEITA,
    "supervisor": _SEM_RECEITA,
    "profissional_saude": _SEM_RECEITA,
    "admin_institucional": frozenset(),
}

NOMES_PAPEL = {
    "paciente": "Paciente", "familiar": "Familiar", "cuidador": "Cuidador(a)", "supervisor": "Supervisor(a)",
    "profissional_saude": "Profissional de saúde", "admin_institucional": "Administrador(a)",
}

DESCRICAO = {
    VISUALIZAR_MEDICAMENTOS: "ver os remédios", GERENCIAR_MEDICAMENTOS: "alterar remédios e alergias",
    REGISTRAR_DOSES: "registrar doses", VISUALIZAR_HISTORICO_DOSES: "ver o histórico de doses",
    REGISTRAR_SINAIS_VITAIS: "registrar sinais vitais e água", REGISTRAR_SINTOMAS: "registrar sintomas",
    VISUALIZAR_RELATORIOS: "ver relatórios", VISUALIZAR_CONSULTAS: "ver consultas",
    GERENCIAR_CONSULTAS: "alterar consultas", GERENCIAR_CUIDADORES: "gerenciar cuidadores e Telegram",
    VISUALIZAR_ESTOQUE: "ver o estoque", GERENCIAR_ESTOQUE: "repor o estoque", EDITAR_PERFIL: "alterar o perfil",
}

# ---------- regras por operação do repositório ----------
TITULAR = "titular"   # só o próprio paciente
VINCULO = ()          # basta ter vínculo ativo (dados não clínicos)

_LER_MEDS = (VISUALIZAR_MEDICAMENTOS, REGISTRAR_DOSES, VISUALIZAR_ESTOQUE, VISUALIZAR_RELATORIOS)
_LER_DOSES = (VISUALIZAR_HISTORICO_DOSES, REGISTRAR_DOSES, VISUALIZAR_RELATORIOS)

# nome -> (gravação?, permissões aceitas: basta uma | TITULAR | VINCULO)
REGRAS: dict[str, tuple[bool, object]] = {
    # contas, sessões e convites: só pelo repositório da própria conta
    **{m: (True, TITULAR) for m in (
        "buscar_usuario", "criar_usuario", "registrar_acesso", "salvar_senha", "salvar_codigo",
        "contar_tentativa", "telegram_da_conta", "criar_sessao", "buscar_sessao", "renovar_sessao",
        "apagar_sessao", "apagar_sessoes", "criar_convite", "aceitar_convite", "ver_convite",
        "listar_pacientes", "remover_acesso", "adotar_dados_antigos", "permissoes_vinculo",
        "revogar_vinculo", "registrar_auditoria", "inserir_doses", "apagar_tudo",
        "listar_convites", "cancelar_convite", "definir_permissoes", "historico_acessos",
        "acesso_institucional", "pacientes_institucionais", "rpc_org",
        "login_situacao", "login_falhou", "login_ok", "atividade_conta",
        "revisao_vinculos", "confirmar_vinculo", "vinculos_do_ator", "central_lote",
        "obter_onboarding", "salvar_onboarding")},
    "listar_cuidadores": (False, (VISUALIZAR_RELATORIOS, GERENCIAR_CUIDADORES)),
    "atendentes_institucionais": (False, (VISUALIZAR_RELATORIOS, GERENCIAR_CUIDADORES)),
    "obter_config": (False, VINCULO),
    "farmaco_cache": (False, VINCULO),          # cache de bulas, igual para todos
    "guardar_farmaco": (True, VINCULO),
    "obter_perfil": (False, VINCULO),
    "salvar_perfil": (True, None),              # depende dos campos (ver _permissao_perfil)
    "listar_medicamentos": (False, _LER_MEDS),
    "medicamentos_desde": (False, _LER_MEDS),
    "tratamentos_concluidos": (False, (VISUALIZAR_MEDICAMENTOS, VISUALIZAR_RELATORIOS)),
    "listar_alteracoes": (False, (VISUALIZAR_MEDICAMENTOS, VISUALIZAR_RELATORIOS)),
    "criar_medicamento": (True, (GERENCIAR_MEDICAMENTOS,)),
    "atualizar_medicamento": (True, (GERENCIAR_MEDICAMENTOS,)),
    "excluir_medicamento": (True, (GERENCIAR_MEDICAMENTOS,)),
    "registrar_alteracao": (True, (GERENCIAR_MEDICAMENTOS,)),
    "repor_estoque": (True, (GERENCIAR_ESTOQUE,)),
    "doses_no_periodo": (False, _LER_DOSES),
    "recusas_no_periodo": (False, _LER_DOSES),
    "marcar_dose": (True, (REGISTRAR_DOSES,)),
    "desmarcar_dose": (True, (REGISTRAR_DOSES,)),
    "recusar_dose": (True, (REGISTRAR_DOSES,)),
    "desfazer_recusa": (True, (REGISTRAR_DOSES,)),
    "listar_aplicacoes": (False, _LER_DOSES),
    "registrar_aplicacao": (True, (REGISTRAR_DOSES,)),
    "excluir_aplicacao": (True, (REGISTRAR_DOSES,)),
    "excluir_aplicacao_da_dose": (True, (REGISTRAR_DOSES,)),
    "listar_sinais": (False, (REGISTRAR_SINAIS_VITAIS, VISUALIZAR_RELATORIOS)),
    "criar_sinal": (True, (REGISTRAR_SINAIS_VITAIS,)),
    "excluir_sinal": (True, (REGISTRAR_SINAIS_VITAIS,)),
    "agua_do_dia": (False, (REGISTRAR_SINAIS_VITAIS, VISUALIZAR_RELATORIOS)),
    "somar_agua": (True, (REGISTRAR_SINAIS_VITAIS,)),
    "listar_sintomas": (False, (REGISTRAR_SINTOMAS, VISUALIZAR_RELATORIOS)),
    "criar_sintoma": (True, (REGISTRAR_SINTOMAS,)),
    "excluir_sintoma": (True, (REGISTRAR_SINTOMAS,)),
    "listar_consultas": (False, (VISUALIZAR_CONSULTAS,)),
    "ultimo_registro": (False, (VISUALIZAR_HISTORICO_DOSES,)),   # quando e quem registrou por último
    "salvar_consulta": (True, (GERENCIAR_CONSULTAS,)),
    "excluir_consulta": (True, (GERENCIAR_CONSULTAS,)),
    "listar_conferencias": (False, (VISUALIZAR_MEDICAMENTOS, VISUALIZAR_RELATORIOS)),
    "conferir_sinal": (True, (GERENCIAR_MEDICAMENTOS,)),
    "desfazer_conferencia": (True, (GERENCIAR_MEDICAMENTOS,)),
}


def _permissao_campo(campo: str) -> str:
    if campo.startswith(("cuidador_", "telegram")) or campo in ("lembrete_telegram", "alerta_cuidador"):
        return GERENCIAR_CUIDADORES
    if campo == "alergias":
        return GERENCIAR_MEDICAMENTOS
    if campo == "agua_meta":
        return REGISTRAR_SINAIS_VITAIS
    return EDITAR_PERFIL


# ---------- perfil mínimo para quem não é o paciente ----------
# Lista do que PODE sair (o resto fica de fora, inclusive campos novos que um dia forem criados).
PERFIL_SEMPRE = frozenset({"usuario_id", "nome", "fonte", "paleta", "iniciado_em", "atualizado_em",
                           "alerta_sonoro", "lembrete_agua"})
PERFIL_POR_PERMISSAO = {
    "alergias": (VISUALIZAR_MEDICAMENTOS, GERENCIAR_MEDICAMENTOS, VISUALIZAR_RELATORIOS),
    "agua_meta": (REGISTRAR_SINAIS_VITAIS, VISUALIZAR_RELATORIOS),
    "agua_aviso_em": (REGISTRAR_SINAIS_VITAIS,),
    "cuidador_nome": (GERENCIAR_CUIDADORES,), "cuidador_relacao": (GERENCIAR_CUIDADORES,),
    "cuidador_telefone": (GERENCIAR_CUIDADORES,), "alerta_cuidador": (GERENCIAR_CUIDADORES,),
    "lembrete_telegram": (GERENCIAR_CUIDADORES,),
    # para mandar a lista de compras pelo Telegram (tela Estoque)
    "telegram_chat_id": (GERENCIAR_CUIDADORES, GERENCIAR_ESTOQUE),
    "cuidador_telegram_chat_id": (GERENCIAR_CUIDADORES, GERENCIAR_ESTOQUE),
}
# códigos que ligam um Telegram à conta: só o próprio paciente vê e grava
PERFIL_SO_TITULAR = frozenset({"telegram_codigo", "cuidador_telegram_codigo"})


def perfil_minimo(perfil: dict, ctx) -> dict:
    """O perfil do paciente reduzido ao que o contexto pode ver."""
    perfil = perfil or {}
    if ctx.titular:
        return dict(perfil)
    return {k: v for k, v in perfil.items()
            if k in PERFIL_SEMPRE or any(ctx.pode(p) for p in PERFIL_POR_PERMISSAO.get(k, ()))}


class AcessoNegado(Exception):
    """Operação bloqueada pelo autorizador. A mensagem pode ser mostrada à pessoa."""


VALIDADE_LEITURA_S = 30   # por quanto tempo uma leitura confia na última conferência do vínculo
SEM_VINCULO = "Seu acesso a esta conta foi removido ou não está mais ativo."


class RepoProtegido:
    """Envolve o repositório de um paciente e confere cada chamada.

    `uid` (paciente) e `autor` (quem registra) vêm do contexto e não podem ser trocados pela tela.
    """

    def __init__(self, repo, ctx, base, modo: str = "observar", ao_negar=None, em_callback=None):
        from services.contexto import ContextoAcesso, montar

        # não confia no contexto recebido: confere de novo no banco quem pode o quê
        indisponivel = None
        try:
            efetivo = ctx if ctx.titular else montar(base, ctx.ator_id, ctx.paciente_id)
        except AcessoNegado as erro:                    # não deu para conferir: nada passa
            efetivo, indisponivel = None, str(erro)
        repo.uid, repo.autor = ctx.paciente_id, ctx.ator_id
        d = self.__dict__
        d["_repo"], d["_base"], d["_ao_negar"], d["_em_callback"] = repo, base, ao_negar, em_callback
        d["_ctx"] = efetivo or ContextoAcesso(ctx.ator_id, ctx.paciente_id, "sem_vinculo")
        d["_sem_vinculo"] = efetivo is None
        d["_motivo"] = indisponivel or SEM_VINCULO
        d["_bloquear"] = modo == "bloquear"
        d["_registrados"] = set()
        d["_conferido_em"] = monotonic()

    # leitura de atributos simples (uid, autor) continua possível
    @property
    def uid(self):
        return self._ctx.paciente_id

    @property
    def autor(self):
        return self._ctx.ator_id

    @property
    def contexto(self):
        return self._ctx

    @property
    def vinculo_ativo(self) -> bool:
        """False depois que o banco respondeu que o vínculo não existe mais."""
        return not self._sem_vinculo

    def exigir(self, permissao: str, acao: str) -> None:
        """Confere uma permissão antes de uma ação que não é uma operação do repositório (ex.: exportar PDF)."""
        if self._sem_vinculo:
            self._negar(acao, None, self._motivo, duro=True)
        if not self._ctx.pode(permissao):
            self._negar(acao, permissao, f"Você não tem permissão para {DESCRICAO[permissao]} desta conta.")

    def __setattr__(self, nome, valor):
        raise AttributeError(f"repositório protegido: '{nome}' não pode ser alterado")

    def __getattr__(self, nome: str):
        if nome.startswith("_"):
            raise AttributeError(nome)
        alvo = getattr(self._repo, nome)
        if not callable(alvo):
            raise AttributeError(nome)

        def chamada(*args, **kwargs):
            try:
                self._autorizar(nome, args, kwargs)
            except AcessoNegado:
                # dentro de um botão (callback) a tela ainda não começou: não executa e só deixa o aviso
                if self._em_callback and self._em_callback():
                    return None
                raise
            if nome in ("listar_cuidadores", "atendentes_institucionais") and not self._ctx.titular:
                # quem acompanha vê os outros pelo nome; o e-mail aparece mascarado
                from services.compartilhar import mascarar_email
                return [{**c, "email": mascarar_email(c.get("email")),
                         "nome": mascarar_email(c.get("nome")) if "@" in (c.get("nome") or "") else c.get("nome")}
                        for c in (alvo(*args, **kwargs) or [])]
            if nome == "obter_perfil" and not self._ctx.titular:
                # quem acompanha recebe só os campos que pode ver, e ler não cria perfil
                return perfil_minimo(alvo(*args, **{**kwargs, "criar": False}), self._ctx)
            return alvo(*args, **kwargs)

        chamada.__name__ = nome
        return chamada

    # ---------- checagem ----------
    def _autorizar(self, nome: str, args: tuple, kwargs: dict) -> None:
        from services.contexto import montar

        regra = REGRAS.get(nome)
        if regra is None:                                      # nega por padrão
            self._negar(nome, None, "Operação não permitida.", duro=True)
        escrita, aceitas = regra
        if self._sem_vinculo:
            self._negar(nome, None, self._motivo, duro=True)
        ctx = self._ctx
        vencido = monotonic() - self._conferido_em > VALIDADE_LEITURA_S
        if (escrita or vencido) and not ctx.titular:           # reconfere no banco antes de seguir
            try:
                ctx = montar(self._base, ctx.ator_id, ctx.paciente_id)
            except AcessoNegado as erro:                       # não deu para conferir: não segue
                self._negar(nome, None, str(erro), duro=True)
            if ctx is None or ctx.paciente_id != self._ctx.paciente_id:
                self.__dict__["_sem_vinculo"], self.__dict__["_motivo"] = True, SEM_VINCULO
                self._negar(nome, None, SEM_VINCULO, duro=True)
            self.__dict__["_ctx"], self.__dict__["_conferido_em"] = ctx, monotonic()
        if ctx.titular:
            return
        if aceitas == TITULAR:
            self._negar(nome, None, "Só o próprio paciente pode fazer isso.", duro=True)
        if nome == "listar_cuidadores" and str((args or [kwargs.get("paciente_id")])[0]) != ctx.paciente_id:
            self._negar(nome, None, "Operação não permitida.", duro=True)
        if nome == "salvar_perfil":
            if PERFIL_SO_TITULAR & set(kwargs):
                self._negar(nome, None, "Só o próprio paciente pode conectar o Telegram.", duro=True)
            for campo in kwargs:
                p = _permissao_campo(campo)
                if not ctx.pode(p):
                    self._negar(nome, p, f"Você não tem permissão para {DESCRICAO[p]} desta conta.",
                                personalizado=ctx.personalizado)
            return
        if aceitas and not any(ctx.pode(p) for p in aceitas):
            p = aceitas[0]
            self._negar(nome, p, f"Você não tem permissão para {DESCRICAO[p]} desta conta.",
                        personalizado=ctx.personalizado)

    def _negar(self, nome: str, permissao: str | None, mensagem: str, duro: bool = False,
               personalizado: bool | None = None) -> None:
        if personalizado is None:
            personalizado = self._ctx.personalizado
        bloqueia = duro or self._bloquear or personalizado
        chave = (nome, permissao, bloqueia)
        if chave not in self._registrados:                    # uma linha por operação, por execução
            self._registrados.add(chave)
            try:
                self._base.registrar_auditoria({
                    "ator_id": self._ctx.ator_id, "paciente_id": self._ctx.paciente_id,
                    "organizacao_id": self._ctx.organizacao_id, "acao": nome, "permissao": permissao,
                    "resultado": "negado" if bloqueia else "observado",
                    "detalhes": {"papel": self._ctx.papel}})
            except Exception:  # auditoria indisponível não pode derrubar o app
                pass
        if not bloqueia:
            return
        if self._ao_negar:
            self._ao_negar(mensagem)
        raise AcessoNegado(mensagem)


def pode(repo, permissao: str) -> bool:
    """Para a tela decidir se mostra um botão. Só conveniência: a regra vale no RepoProtegido."""
    ctx = getattr(repo, "contexto", None)
    return ctx is None or ctx.pode(permissao)
