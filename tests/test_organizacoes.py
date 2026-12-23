"""Central institucional (Fase 4): instituições, equipes, atribuição e autorização do paciente.
Testes obrigatórios 10, 11, 12 e 14, e as regras de segurança em volta deles.

Só rodam no banco real (as regras ficam nas funções do arquivo database/23_organizacoes.sql).
"""
from __future__ import annotations

import secrets
from datetime import timedelta

import pytest

from core.tempo import agora, hoje
from services import organizacoes as org
from services.autenticacao import ErroConta
from services.autorizador import PADRAO, AcessoNegado
from services.compartilhar import _LETRAS, _hash
from services.contexto import montar


@pytest.fixture
def b(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    return amb


def _membro(b, adm, org_id, nome, papel="cuidador"):
    uid = b.conta(nome)
    org.aceitar(b.repo(), uid, org.gerar_convite(b.repo(), adm, org_id, papel))
    return uid


def _paciente(b, adm, org_id, nome="ana", autorizar=True, permissoes=None):
    uid = b.conta(nome, com_exemplo=True)
    org.aceitar(b.repo(), uid, org.gerar_convite(b.repo(), adm, org_id, "paciente"))
    if autorizar:
        org.autorizar(b.repo(), uid, org_id, permissoes or org.SUGESTAO_PACIENTE)
    return uid


def _clinica(b, nome="Clínica"):
    adm = b.conta("adm")
    b.autorizar_criar(adm)                  # a plataforma autorizou (arquivo 32)
    return adm, org.criar(b.repo(), adm, nome, "clinica")


def _uma_dose(repo):
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    return med["id"], sorted(med["horarios"])[0]


def _equipe_com(b, adm, org_id, nome, *membros):
    eq = org.criar_equipe(b.repo(), adm, org_id, nome)
    for m in membros:
        org.equipe_membro(b.repo(), adm, eq, m, True)
    return eq


# ---------- o vínculo não libera dados: falta atribuir e o paciente autorizar ----------
def test_vinculo_sem_atribuicao_ou_sem_autorizacao_nao_da_acesso(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "cuidador")
    p = _paciente(b, adm, o, autorizar=False)
    eq = _equipe_com(b, adm, o, "Manhã", c)
    assert montar(b.repo(), c, p) is None                     # vinculado, mas não atribuído
    org.atribuir(b.repo(), adm, o, p, equipe_id=eq)
    assert montar(b.repo(), c, p) is None                     # atribuído, mas o paciente não autorizou
    org.autorizar(b.repo(), p, o, org.SUGESTAO_PACIENTE)
    ctx = montar(b.repo(), c, p)
    assert ctx and ctx.papel == "cuidador" and ctx.organizacao_id == o and ctx.personalizado
    assert ctx.permissoes == PADRAO["cuidador"]


# ---------- 10. administrador sem autorização clínica ----------
def test_10_administrador_nao_ve_dados_clinicos(b):
    adm, o = _clinica(b)
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=adm)           # mesmo atribuído a si mesmo
    assert montar(b.repo(), adm, p) is None
    assert p not in {str(x["id"]) for x in b.repo().pacientes_institucionais(adm)}
    painel = org.painel(b.repo(), adm, o)
    linha = next(x for x in painel["pacientes"] if x["paciente_id"] == p)
    assert set(linha) == {"paciente_id", "nome", "autorizacao", "atribuicoes"}   # só dados administrativos
    texto = str(painel).lower()
    assert "losartana" not in texto and "horarios" not in texto and "pressao" not in texto


# ---------- 11. cuidador removido da organização ----------
def test_11_membro_removido_perde_acesso_na_hora(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "cuidador")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, equipe_id=_equipe_com(b, adm, o, "Noite", c))
    aberto = b.protegido(c, p, "observar")                    # tela que ficou aberta no celular dele
    med, hora = _uma_dose(aberto)
    org.remover_membro(b.repo(), adm, o, c)
    assert montar(b.repo(), c, p) is None
    assert b.repo().pacientes_institucionais(c) == []
    with pytest.raises(AcessoNegado):                         # gravação confere o banco de novo
        aberto.marcar_dose(med, hoje(), hora)
    assert org.minhas(b.repo(), c) == []
    assert any(a["acao"] == "marcar_dose" and a["resultado"] == "negado" for a in b.auditoria(p))


def test_membro_comum_nao_administra_e_ultimo_admin_nao_sai(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "supervisor", "supervisor")
    for acao in (lambda: org.gerar_convite(b.repo(), c, o, "cuidador"),
                 lambda: org.criar_equipe(b.repo(), c, o, "X"),
                 lambda: org.painel(b.repo(), c, o),
                 lambda: org.remover_membro(b.repo(), c, o, adm)):
        with pytest.raises(ErroConta, match="administrador"):
            acao()
    with pytest.raises(ErroConta, match="pelo menos um administrador"):
        org.remover_membro(b.repo(), adm, o, adm)
    org.remover_membro(b.repo(), c, o, c)                     # a própria pessoa pode sair
    assert org.minhas(b.repo(), c) == []


# ---------- 12. paciente em mais de uma equipe ----------
def test_12_paciente_em_duas_equipes_e_duas_instituicoes(b):
    adm, o = _clinica(b)
    c1, c2, c3 = (_membro(b, adm, o, n) for n in ("c1", "c2", "c3"))
    e1 = _equipe_com(b, adm, o, "Manhã", c1, c3)
    e2 = _equipe_com(b, adm, o, "Noite", c2, c3)
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, equipe_id=e1)
    org.atribuir(b.repo(), adm, o, p, equipe_id=e2)
    org.atribuir(b.repo(), adm, o, p, equipe_id=e2)          # repetir não duplica
    for c in (c1, c2, c3):
        assert montar(b.repo(), c, p) is not None
    assert [str(x["id"]) for x in b.repo().pacientes_institucionais(c3)] == [p]   # sem repetir
    # segunda instituição, com outro papel
    adm2, o2 = _clinica(b, "Casa")
    org.aceitar(b.repo(), p, org.gerar_convite(b.repo(), adm2, o2, "paciente"))
    org.autorizar(b.repo(), p, o2, [x for x, _ in org.PERMISSOES_INSTITUICAO])
    s = _membro(b, adm2, o2, "sup", "supervisor")
    org.atribuir(b.repo(), adm2, o2, p, membro_id=s)
    assert montar(b.repo(), s, p).permissoes == PADRAO["supervisor"]
    assert {x["organizacao_id"] for x in org.do_paciente(b.repo(), p)} == {o, o2}
    pac = next(x for x in org.painel(b.repo(), adm, o)["pacientes"] if x["paciente_id"] == p)
    assert len(pac["atribuicoes"]) == 2
    # retirar uma equipe não tira a outra
    org.remover_atribuicao(b.repo(), adm, next(a["id"] for a in pac["atribuicoes"] if a["equipe_id"] == e1))
    assert montar(b.repo(), c1, p) is None
    assert montar(b.repo(), c2, p) is not None and montar(b.repo(), c3, p) is not None


# ---------- 14. isolamento entre organizações ----------
def test_14_isolamento_entre_instituicoes(b):
    adm_a, a = _clinica(b, "Clínica A")
    adm_b, bb = _clinica(b, "Clínica B")
    ca = _membro(b, adm_a, a, "ca")
    cb = _membro(b, adm_b, bb, "cb")
    pb = _paciente(b, adm_b, bb, "pb")
    org.atribuir(b.repo(), adm_b, bb, pb, equipe_id=_equipe_com(b, adm_b, bb, "B1", cb))
    eq_a = org.criar_equipe(b.repo(), adm_a, a, "A1")
    eq_b = org.criar_equipe(b.repo(), adm_b, bb, "B2")
    with pytest.raises(ErroConta, match="administrador"):
        org.painel(b.repo(), adm_a, bb)
    with pytest.raises(ErroConta, match="administrador"):
        org.atribuir(b.repo(), adm_a, bb, pb, membro_id=ca)
    with pytest.raises(ErroConta, match="não está vinculado"):
        org.atribuir(b.repo(), adm_a, a, pb, membro_id=ca)  # paciente de B não entra na A
    with pytest.raises(ErroConta, match="não é membro"):
        org.equipe_membro(b.repo(), adm_a, eq_a, cb, True)  # membro de B não entra em equipe da A
    with pytest.raises(ErroConta, match="administrador"):
        org.equipe_membro(b.repo(), adm_a, eq_b, ca, True)  # nem mexe em equipe da B
    with pytest.raises(ErroConta, match="administrador"):
        org.remover_membro(b.repo(), adm_a, bb, cb)
    assert montar(b.repo(), ca, pb) is None and montar(b.repo(), cb, pb) is not None
    assert all(x["paciente_id"] != pb for x in org.painel(b.repo(), adm_a, a)["pacientes"])


# ---------- autorização do paciente: revogar, desvincular, limites ----------
def test_revogacao_e_desvinculo_imediatos(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=c)
    aberto = b.protegido(c, p, "observar")
    med, hora = _uma_dose(aberto)
    org.revogar(b.repo(), p, o)
    assert montar(b.repo(), c, p) is None
    with pytest.raises(AcessoNegado):
        aberto.marcar_dose(med, hoje(), hora)
    org.autorizar(b.repo(), p, o, org.SUGESTAO_PACIENTE)      # autorizar de novo devolve o acesso
    assert montar(b.repo(), c, p) is not None
    org.desvincular(b.repo(), p, o)
    assert montar(b.repo(), c, p) is None
    assert org.do_paciente(b.repo(), p) == []
    with pytest.raises(ErroConta):
        org.autorizar(b.repo(), p, o, org.SUGESTAO_PACIENTE)  # sem vínculo não há o que autorizar


def test_paciente_nao_libera_receita_e_papel_limita(b):
    adm, o = _clinica(b)
    with pytest.raises(ErroConta, match="inválida"):
        org.autorizar(b.repo(), b.conta("x"), o, ["gerenciar_medicamentos"])
    c = _membro(b, adm, o, "c")
    prof = _membro(b, adm, o, "prof", "profissional_saude")
    p = _paciente(b, adm, o, permissoes=[x for x, _ in org.PERMISSOES_INSTITUICAO])  # libera tudo que pode
    org.atribuir(b.repo(), adm, o, p, equipe_id=_equipe_com(b, adm, o, "E", c, prof))
    rc = b.protegido(c, p, "observar")
    assert montar(b.repo(), c, p).permissoes == PADRAO["cuidador"]   # o papel limita
    with pytest.raises(AcessoNegado):
        rc.criar_medicamento({"nome": "X"})                  # cuidador não altera receita
    with pytest.raises(AcessoNegado):
        rc.repor_estoque(_uma_dose(rc)[0], 10)
    rp = b.protegido(prof, p, "observar")
    med, hora = _uma_dose(rp)
    with pytest.raises(AcessoNegado):
        rp.marcar_dose(med, hoje(), hora)                     # profissional não registra dose
    # o cuidador registra a dose com o nome dele
    rc.marcar_dose(med, hoje(), hora)
    linha = next(d for d in b.repo(p).doses_no_periodo(hoje(), hoje()) if d["medicamento_id"] == med)
    assert str(linha["registrado_por"]) == c


# ---------- convites de instituição ----------
def test_convite_de_instituicao_uma_vez_so_e_vence(b):
    adm, o = _clinica(b)
    codigo = org.gerar_convite(b.repo(), adm, o, "cuidador")
    assert org.consultar(b.repo(), codigo)["valido"]
    org.aceitar(b.repo(), b.conta("um"), codigo)
    with pytest.raises(ErroConta, match="já usado"):
        org.aceitar(b.repo(), b.conta("dois"), codigo)
    cru = "".join(secrets.choice(_LETRAS) for _ in range(8))
    b.repo().rpc_org("org_convidar", {"p_ator": adm, "p_org": o, "p_papel": "cuidador", "p_hash": _hash(cru),
                                      "p_expira": (agora() - timedelta(hours=1)).isoformat()})
    assert not org.consultar(b.repo(), cru)["valido"]
    with pytest.raises(ErroConta, match="vencido"):
        org.aceitar(b.repo(), b.conta("tres"), cru)
    cancelado = org.gerar_convite(b.repo(), adm, o, "paciente")
    hash_c = next(c["codigo_hash"] for c in org.painel(b.repo(), adm, o)["convites"] if c["papel"] == "paciente")
    org.cancelar_convite(b.repo(), adm, hash_c)
    with pytest.raises(ErroConta):
        org.aceitar(b.repo(), b.conta("quatro"), cancelado)


def test_auditoria_institucional_sem_dados_clinicos(b):
    adm, o = _clinica(b)
    c = _membro(b, adm, o, "c")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=c)
    org.revogar(b.repo(), p, o)
    linhas = (b.cliente.table("auditoria_acessos").select("*").eq("organizacao_id", o).execute().data)
    acoes = {x["acao"] for x in linhas}
    assert {"org_criada", "org_convite_criado", "membro_entrou", "paciente_vinculado", "autorizacao_concedida",
            "paciente_atribuido", "autorizacao_revogada"} <= acoes
    texto = str([x["detalhes"] for x in linhas]).lower()
    for clinico in ("losartana", " mg", "pressao", "glicose", "dor de"):
        assert clinico not in texto


def test_memoria_avisa_que_precisa_do_banco(amb):
    if amb.tipo != "memoria":
        pytest.skip("só no modo demonstração")
    with pytest.raises(ErroConta, match="autorização"):     # demonstração: ninguém cria instituição
        org.criar(amb.repo(), amb.conta("x"), "Clínica", "clinica")
    assert montar(amb.repo(), amb.conta("a"), amb.conta("b")) is None


def test_historico_mostra_nome_de_quem_e_da_instituicao(b):
    from services import registros
    adm, o = _clinica(b, "Clínica Sol")
    c = _membro(b, adm, o, "carla")
    p = _paciente(b, adm, o)
    org.atribuir(b.repo(), adm, o, p, membro_id=c)
    rc = b.protegido(c, p, "observar")
    med, hora = _uma_dose(rc)
    rc.marcar_dose(med, hoje(), hora)
    nomes = registros.nomes_autores(b.protegido(p, p))
    assert "Clínica Sol" in nomes[c] and nomes[c].startswith("te•••@")
