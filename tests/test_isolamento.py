"""Isolamento entre contas: ninguém vê ou grava dados de paciente sem vínculo ativo.

Testes obrigatórios 2, 3 e 4 da Central 3.0, mais a varredura de todas as operações.
"""
from __future__ import annotations

import inspect

import pytest

from core.tempo import hoje
from data.memoria_repo import MemoriaRepo
from data.supabase_repo import SupabaseRepo
from services.autorizador import REGRAS, TITULAR, VINCULO, AcessoNegado, RepoProtegido
from services.contexto import ContextoAcesso, montar


def _publicos(classe) -> set[str]:
    return {n for n, f in inspect.getmembers(classe, inspect.isfunction) if not n.startswith("_")}


def _uma_dose(repo):
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    return med["id"], sorted(med["horarios"])[0]


# ---------- 2. só pacientes autorizados ----------
def test_02_usuario_acessa_somente_pacientes_autorizados(amb):
    p1, p2, c = amb.conta("ana"), amb.conta("bia"), amb.conta("cuidador")
    amb.vincular(p1, c)
    assert montar(amb.repo(), c, p1).papel == "familiar"
    assert montar(amb.repo(), c, p2) is None
    assert {str(p["id"]) for p in amb.repo().listar_pacientes(c)} == {p1}


# ---------- 3. paciente externo ----------
def test_03_tentativa_de_acesso_a_paciente_externo(amb):
    p1, externo, c = amb.conta("ana"), amb.conta("externo", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p1, c)
    # contexto "forjado", como se a tela tivesse enviado o id de outro paciente
    doses_antes = len(amb.repo(externo).doses_no_periodo(hoje(), hoje()))
    falso = ContextoAcesso(c, externo, "familiar", frozenset({"visualizar_medicamentos", "registrar_doses"}))
    repo = RepoProtegido(amb.repo(externo), falso, amb.repo(), "observar")
    with pytest.raises(AcessoNegado):
        repo.listar_medicamentos()
    with pytest.raises(AcessoNegado):
        repo.marcar_dose("qualquer", hoje(), "08:00")
    negados = [a for a in amb.auditoria(externo) if a["resultado"] == "negado"]
    assert {a["acao"] for a in negados} >= {"listar_medicamentos", "marcar_dose"}
    assert all(a["ator_id"] == c for a in negados)
    assert len(amb.repo(externo).doses_no_periodo(hoje(), hoje())) == doses_antes   # nada gravado


# ---------- 4. revogação imediata ----------
@pytest.mark.parametrize("modo", ["observar", "bloquear"])
def test_04_revogacao_imediata(amb, modo):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    tela_aberta = amb.protegido(c, p, modo)                 # repositório montado antes da revogação
    med_id, horario = _uma_dose(tela_aberta)
    amb.desvincular(p, c, por=p)
    with pytest.raises(AcessoNegado):                        # gravação reconfere no banco: bloqueia já
        tela_aberta.marcar_dose(med_id, hoje(), horario)
    assert montar(amb.repo(), c, p) is None                  # próxima execução: nem monta o contexto
    assert not any(d["medicamento_id"] == med_id and d["horario"] == horario
                   for d in amb.repo(p).doses_no_periodo(hoje(), hoje()))
    acoes = [a["acao"] for a in amb.auditoria(p)]
    if amb.tipo == "supabase":                               # gatilho do banco registra o vínculo
        assert "vinculo_criado" in acoes and "vinculo_revogado" in acoes


def test_revogacao_guarda_historico(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.desvincular(p, c, por=p)
    amb.vincular(p, c)                                       # convidado de novo
    if amb.tipo == "memoria":
        linhas = [x for x in amb.armazem["permissoes"] if x["paciente_id"] == p and x["ator_id"] == c]
    else:
        linhas = (amb.cliente.table("permissoes_paciente").select("status,revogado_por")
                  .eq("paciente_id", p).eq("ator_id", c).execute().data)
    assert sorted(x["status"] for x in linhas) == ["ativo", "revogado"]
    assert next(x for x in linhas if x["status"] == "revogado")["revogado_por"] == p


# ---------- autor e paciente não podem ser trocados pela tela ----------
def test_uid_e_autor_nao_podem_ser_trocados(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p)
    with pytest.raises(AttributeError):
        repo.autor = p
    with pytest.raises(AttributeError):
        repo.uid = c
    assert (repo.uid, repo.autor) == (p, c)


def test_listar_cuidadores_de_outro_paciente_bloqueado(amb):
    p, outro, c = amb.conta("ana"), amb.conta("bia"), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, "observar")
    assert repo.listar_cuidadores(p)
    with pytest.raises(AcessoNegado):
        repo.listar_cuidadores(outro)


def test_operacoes_so_do_paciente_bloqueadas_mesmo_observando(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, "observar")
    antes = len(amb.repo(p).listar_medicamentos())
    for nome, args in [("apagar_tudo", ()), ("inserir_doses", ([],)), ("listar_pacientes", (c,)),
                       ("criar_convite", ("x", p, None)), ("buscar_usuario", ("a@b.c",))]:
        with pytest.raises(AcessoNegado):
            getattr(repo, nome)(*args)
    assert len(amb.repo(p).listar_medicamentos()) == antes


# ---------- varredura: toda operação tem regra e nega sem permissão ----------
def test_toda_operacao_do_repositorio_tem_regra():
    metodos = _publicos(SupabaseRepo)
    assert metodos == _publicos(MemoriaRepo), "os dois repositórios devem ter as mesmas operações"
    sem_regra = metodos - set(REGRAS)
    assert not sem_regra, f"operações sem regra no autorizador: {sorted(sem_regra)}"


class _Base:
    """Banco falso: o vínculo existe, mas sem nenhuma permissão."""

    def __init__(self):
        self.auditoria = []

    def permissoes_vinculo(self, paciente_id, ator_id):
        return {"papel": "cuidador", "permissoes": []}

    def registrar_auditoria(self, dados):
        self.auditoria.append(dados)


class _Gravador:
    """Repositório falso que anota o que foi executado."""

    def __init__(self):
        self.executados = []

    def __getattr__(self, nome):
        return lambda *a, **k: self.executados.append(nome)


def test_varredura_sem_permissao_nega_tudo_que_e_clinico():
    base, alvo = _Base(), _Gravador()
    ctx = ContextoAcesso("cuidador", "paciente", "cuidador")
    repo = RepoProtegido(alvo, ctx, base, "bloquear")
    for nome, (_, aceitas) in REGRAS.items():
        args = ("paciente",) if nome == "listar_cuidadores" else ()
        kwargs = {"nome": "x"} if nome == "salvar_perfil" else {}
        if aceitas == VINCULO:
            getattr(repo, nome)(*args, **kwargs)
            continue
        with pytest.raises(AcessoNegado):
            getattr(repo, nome)(*args, **kwargs)
    assert set(alvo.executados) == {n for n, (_, a) in REGRAS.items() if a == VINCULO}
    assert all(r["resultado"] == "negado" for r in base.auditoria)
    assert all(set(r["detalhes"]) == {"papel"} for r in base.auditoria)   # nada clínico na auditoria


def test_operacao_desconhecida_e_negada():
    repo = RepoProtegido(_Gravador(), ContextoAcesso("paciente", "paciente", "paciente"), _Base(), "observar")
    with pytest.raises(AcessoNegado):
        repo.operacao_nova_sem_regra()


def test_regras_titular_e_vinculo_nao_vazam_clinico():
    clinicas = {"listar_medicamentos", "doses_no_periodo", "listar_sinais", "listar_sintomas", "listar_consultas"}
    assert all(REGRAS[n][1] not in (VINCULO, TITULAR) for n in clinicas)
