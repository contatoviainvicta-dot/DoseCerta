"""Auditoria, etapa 4: painel institucional — indicadores, histórico, isolamento e atribuições simultâneas."""
from __future__ import annotations

import threading

import pytest

from services import organizacoes as org
from services.autenticacao import ErroConta
from services.autorizador import AcessoNegado
from services.contexto import montar
from tests.test_organizacoes import _clinica, _equipe_com, _membro, _paciente

CAMPOS_CLINICOS = {"alergias", "medicamentos", "doses", "sinais", "sintomas", "consultas", "estoque", "permissoes",
                   "telefone", "cuidador_telefone", "telegram_codigo"}


@pytest.fixture
def b(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    return amb


# ---------- indicadores (só com o que o painel traz) ----------
def _dados():
    return {
        "membros": [{"usuario_id": "adm", "nome": "Adm", "papel": "admin_institucional"},
                    {"usuario_id": "c1", "nome": "Carla", "papel": "cuidador"},
                    {"usuario_id": "c2", "nome": "Davi", "papel": "cuidador"},
                    {"usuario_id": "s1", "nome": "Sara", "papel": "supervisor"}],
        "equipes": [{"id": "e1", "nome": "Manhã", "membros": ["c1"]},
                    {"id": "e2", "nome": "Noite", "membros": []},
                    {"id": "e3", "nome": "Só admin", "membros": ["adm"]}],
        "pacientes": [
            {"paciente_id": "p1", "nome": "Ana", "autorizacao": "ativa", "atribuicoes": [{"id": "a", "equipe_id": "e1"}]},
            {"paciente_id": "p2", "nome": "Bia", "autorizacao": "ativa", "atribuicoes": []},
            {"paciente_id": "p3", "nome": "Caio", "autorizacao": "pendente", "atribuicoes": [{"id": "b", "equipe_id": "e2"}]},
            {"paciente_id": "p4", "nome": "Dora", "autorizacao": "ativa", "atribuicoes": [{"id": "c", "membro_id": "adm"}]},
            {"paciente_id": "p5", "nome": "Eva", "autorizacao": "ativa", "atribuicoes": [{"id": "d", "membro_id": "c2"}]},
            {"paciente_id": "p6", "nome": "Fábio", "autorizacao": "revogada", "atribuicoes": []},
            {"paciente_id": "p7", "nome": "Gil", "autorizacao": "ativa", "atribuicoes": [{"id": "e", "equipe_id": "e3"}]},
        ]}


def test_sem_cuidador_considera_equipe_vazia_e_administrador():
    ind = org.indicadores(_dados())
    sem = {p["nome"] for p in ind["pacientes"] if p["sem_cuidador"]}
    # Bia: ninguém; Caio: equipe vazia; Dora: só o administrador; Gil: equipe só com administrador
    assert sem == {"Bia", "Caio", "Dora", "Gil"}               # Fábio retirou a autorização: não conta
    assert ind["pendencias"] == {"aguardando": 1, "sem_cuidador": 4, "equipes_vazias": 2,
                                 "membros_parados": 1, "retiradas": 1}   # Sara: sem equipe e sem paciente


def test_indicadores_por_equipe_e_por_profissional():
    ind = org.indicadores(_dados())
    eq = {q["nome"]: q for q in ind["equipes"]}
    assert (eq["Manhã"]["membros"], eq["Manhã"]["pacientes"]) == (1, 1)
    assert (eq["Noite"]["membros"], eq["Noite"]["pacientes"], eq["Noite"]["aguardando"]) == (0, 1, 1)
    assert ind["membros"]["c1"] == {"pacientes": 1, "equipes": ["Manhã"]}
    assert ind["membros"]["c2"]["pacientes"] == 1 and ind["membros"]["s1"] == {"pacientes": 0, "equipes": []}


def test_painel_e_historico_nao_trazem_dado_clinico(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=c)
    dados = org.painel(b.repo(), adm, o)
    hist = org.historico_atribuicoes(b.repo(), adm, o)

    def chaves(x):
        if isinstance(x, dict):
            return set(x) | set().union(*(chaves(v) for v in x.values()))
        if isinstance(x, list):
            return set().union(*(chaves(v) for v in x)) if x else set()
        return set()
    assert not (chaves(dados) | chaves(hist)) & CAMPOS_CLINICOS


# ---------- histórico ----------
def test_historico_mostra_quem_atribuiu_e_quem_retirou(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "carla")
    eq = _equipe_com(b, adm, o, "Manhã", c)
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, equipe_id=eq)
    aid = str(org.painel(b.repo(), adm, o)["pacientes"][0]["atribuicoes"][0]["id"])
    org.remover_atribuicao(b.repo(), adm, aid)
    hist = org.historico_atribuicoes(b.repo(), adm, o)
    assert [h["acao"] for h in hist] == ["retirada", "atribuida"]
    assert all(h["alvo"] == "Equipe Manhã" and h["por"] and h["paciente"] for h in hist)


def test_so_o_administrador_ve_o_historico(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    p = _paciente(b, adm, o)
    for quem in (c, p, b.conta("estranho")):
        with pytest.raises(ErroConta):
            org.historico_atribuicoes(b.repo(), quem, o)


# ---------- isolamento e administrador sem acesso clínico ----------
def test_administrador_de_uma_instituicao_nao_mexe_na_outra(b):
    adm_a, o_a = _clinica(b, "Clínica A")
    adm_b, o_b = _clinica(b, "Clínica B")
    p_b = _paciente(b, adm_b, o_b)
    c_a = _membro(b, adm_a, o_a, "ca")
    for acao in (lambda: org.painel(b.repo(), adm_a, o_b),
                 lambda: org.historico_atribuicoes(b.repo(), adm_a, o_b),
                 lambda: org.atribuir(b.repo(), adm_a, o_b, p_b, membro_id=c_a),
                 lambda: org.atribuir(b.repo(), adm_a, o_a, p_b, membro_id=c_a)):   # paciente de outra
        with pytest.raises(ErroConta):
            acao()
    assert montar(b.repo(), c_a, p_b) is None


def test_administrador_atribuido_continua_sem_dados_clinicos(b):
    adm, o = _clinica(b)
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=adm)          # mesmo se atribuído a si mesmo
    assert montar(b.repo(), adm, p) is None
    from services.autorizador import RepoProtegido
    from services.contexto import ContextoAcesso
    falso = ContextoAcesso(adm, p, "familiar", frozenset({"visualizar_medicamentos"}))   # contexto forjado
    with pytest.raises(AcessoNegado):
        RepoProtegido(b.repo(p), falso, b.repo(), "bloquear").listar_medicamentos()
    assert org.indicadores(org.painel(b.repo(), adm, o))["pacientes"][0]["sem_cuidador"]


# ---------- atribuições simultâneas ----------
def test_atribuicoes_simultaneas_nao_duplicam(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    eq = _equipe_com(b, adm, o, "Manhã", c)
    p = _paciente(b, adm, o)
    erros = []

    def vai(**alvo):
        try:
            org.atribuir(b.repo(), adm, o, p, **alvo)
        except Exception as erro:   # noqa: BLE001 - o teste quer ver qualquer erro
            erros.append(erro)
    ts = [threading.Thread(target=vai, kwargs={"membro_id": c} if i % 2 else {"equipe_id": eq}) for i in range(12)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not erros
    ativas = (b.cliente.table("atribuicoes_paciente").select("equipe_id,membro_id").eq("paciente_id", p)
              .eq("status", "ativa").execute().data)
    assert len(ativas) == 2                                        # uma para a equipe, uma para a pessoa


def test_banco_recusa_atribuicao_duplicada_mesmo_por_fora(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=c)
    with pytest.raises(Exception):
        b.cliente.table("atribuicoes_paciente").insert(
            {"organizacao_id": o, "paciente_id": p, "membro_id": c, "criado_por": adm}).execute()
