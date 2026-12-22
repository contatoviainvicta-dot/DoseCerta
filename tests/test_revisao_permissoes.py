"""Auditoria, etapa 2: permissões padrão por papel, revisão dos vínculos antigos e e-mails mascarados."""
from __future__ import annotations

import pytest

from services import autorizador as az
from services import compartilhar
from services.autenticacao import ErroConta
from services.autorizador import PADRAO, TETO, AcessoNegado
from services.contexto import montar


def _antigo(amb, p, c):
    """Deixa o vínculo como os migrados no arquivo 21: familiar, nunca escolhido pelo paciente."""
    campos = {"papel": "familiar", "permissoes": sorted(PADRAO["familiar"]), "personalizado": False,
              "atualizado_por": None, "origem": "migracao"}
    if amb.tipo == "memoria":
        for v in amb.armazem["permissoes"]:
            if v["paciente_id"] == p and v["ator_id"] == c and v["status"] == "ativo":
                v.update(campos)
    else:
        (amb.cliente.table("permissoes_paciente").update(campos).eq("paciente_id", p).eq("ator_id", c)
         .eq("status", "ativo").execute())


def _par(amb, antigo=True):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    if antigo:
        _antigo(amb, p, c)
    return p, c


# ---------- permissões padrão de cada papel ----------
def test_permissoes_padrao_de_cada_papel():
    assert PADRAO["familiar"] == az.TODAS - {az.GERENCIAR_CUIDADORES}
    assert PADRAO["cuidador"] == {az.VISUALIZAR_MEDICAMENTOS, az.REGISTRAR_DOSES, az.VISUALIZAR_HISTORICO_DOSES,
                                  az.REGISTRAR_SINAIS_VITAIS, az.REGISTRAR_SINTOMAS, az.VISUALIZAR_RELATORIOS,
                                  az.VISUALIZAR_CONSULTAS, az.VISUALIZAR_ESTOQUE}
    assert PADRAO["supervisor"] == PADRAO["cuidador"] | {az.GERENCIAR_CONSULTAS, az.GERENCIAR_ESTOQUE}
    assert az.REGISTRAR_DOSES not in PADRAO["profissional_saude"]          # profissional não registra dose
    assert PADRAO["admin_institucional"] == frozenset()                     # administrador: nada clínico
    for papel in ("cuidador", "supervisor", "profissional_saude", "admin_institucional"):
        assert az.GERENCIAR_MEDICAMENTOS not in PADRAO[papel] | TETO[papel]  # ninguém profissional altera receita
    for papel in PADRAO:
        assert az.GERENCIAR_CUIDADORES not in PADRAO[papel] or papel == "paciente"


# ---------- revisão dos vínculos antigos ----------
def test_vinculo_antigo_aparece_para_revisao_e_so_para_o_paciente(amb):
    p, c = _par(amb)
    pend = compartilhar.vinculos_a_revisar(amb.repo(), p, p)
    assert [str(v["ator_id"]) for v in pend] == [c] and v_tem_receita(pend[0])
    with pytest.raises(ErroConta):
        compartilhar.vinculos_a_revisar(amb.repo(), c, p)          # cuidador não lista os vínculos do paciente
    with pytest.raises(ErroConta):
        compartilhar.confirmar_permissoes(amb.repo(), c, p, c)     # nem confirma as próprias permissões


def v_tem_receita(v):
    return "gerenciar_medicamentos" in (v.get("permissoes") or [])


def test_convite_novo_e_permissao_escolhida_nao_pedem_revisao(amb):
    p, c = _par(amb, antigo=False)                                 # convite novo (papel escolhido no convite)
    assert compartilhar.vinculos_a_revisar(amb.repo(), p, p) == []
    p2, c2 = _par(amb)
    compartilhar.definir_permissoes(amb.repo(), p2, p2, c2, "familiar", sorted(PADRAO["familiar"]))
    assert compartilhar.vinculos_a_revisar(amb.repo(), p2, p2) == []


def test_antes_de_revisar_o_excesso_so_e_registrado_depois_bloqueia(amb):
    p, c = _par(amb)
    # antes: modo observar deixa o familiar antigo mexer no contato do cuidador (só registra)
    amb.protegido(c, p, "observar").salvar_perfil(cuidador_nome="Rui")
    pend = compartilhar.vinculos_a_revisar(amb.repo(), p, p)
    assert pend[0]["fora_do_permitido"] >= 1                        # aparece na revisão
    compartilhar.confirmar_permissoes(amb.repo(), p, p, c)
    assert compartilhar.vinculos_a_revisar(amb.repo(), p, p) == []
    ctx = montar(amb.repo(), c, p)
    assert ctx.personalizado and ctx.permissoes == PADRAO["familiar"]   # nada muda no que ele pode
    with pytest.raises(AcessoNegado):                              # mas agora vale de verdade, mesmo observando
        amb.protegido(c, p, "observar").salvar_perfil(cuidador_nome="Outro")
    assert any(a["acao"] == "permissoes_confirmadas" for a in amb.auditoria(p))


def test_vinculo_revogado_nao_pede_revisao(amb):
    p, c = _par(amb)
    amb.desvincular(p, c, p)
    assert compartilhar.vinculos_a_revisar(amb.repo(), p, p) == []
    with pytest.raises(ErroConta):
        compartilhar.confirmar_permissoes(amb.repo(), p, p, c)


def test_revisao_no_banco_bate_com_a_regra(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    p, c = _par(amb)
    linha = (amb.cliente.table("permissoes_paciente").select("*").eq("paciente_id", p).eq("ator_id", c)
             .eq("status", "ativo").execute().data[0])
    assert linha["revisado_em"] is None
    compartilhar.confirmar_permissoes(amb.repo(), p, p, c)
    linha = (amb.cliente.table("permissoes_paciente").select("*").eq("paciente_id", p).eq("ator_id", c)
             .eq("status", "ativo").execute().data[0])
    assert linha["revisado_em"] and str(linha["revisado_por"]) == p and linha["personalizado"]


# ---------- e-mails dos outros cuidadores ----------
def test_cuidador_ve_os_outros_sem_o_email_completo(amb):
    p, c = _par(amb, antigo=False)
    d = amb.conta("davi")
    amb.vincular(p, d)
    vistos = amb.protegido(c, p, "bloquear").listar_cuidadores(p)
    assert vistos and all("•••@" in v["email"] for v in vistos)
    proprio = amb.protegido(p, p).listar_cuidadores(p)                # o paciente vê o e-mail inteiro
    assert all("•••" not in v["email"] for v in proprio)


def test_mascarar_email():
    assert compartilhar.mascarar_email("carla.souza@gmail.com") == "ca•••@gmail.com"
    assert compartilhar.mascarar_email("") == "" and compartilhar.mascarar_email("Carla") == "Carla"
