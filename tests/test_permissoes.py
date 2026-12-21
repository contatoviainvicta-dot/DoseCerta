"""Permissões granulares e convites (testes obrigatórios 5, 6, 7, 8 e 9 da Central 3.0)."""
from __future__ import annotations

import pytest

from core.modelos import Medicamento
from core.tempo import agora, hoje
from services import compartilhar, sintomas
from services.autenticacao import ErroConta
from services.autorizador import PADRAO, AcessoNegado


def _uma_dose(repo):
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    return med["id"], sorted(med["horarios"])[0]


def _doses(amb, p):
    return amb.repo(p).doses_no_periodo(hoje(), hoje())


# ---------- 5 e 6. convites ----------
def test_05_convite_usado_duas_vezes(amb):
    p, c1, c2 = amb.conta("ana"), amb.conta("c1"), amb.conta("c2")
    codigo = compartilhar.gerar_convite(amb.repo(), p)
    assert compartilhar.aceitar(amb.repo(), codigo, c1) == p
    with pytest.raises(ErroConta):
        compartilhar.aceitar(amb.repo(), codigo, c2)
    assert {str(x["id"]) for x in amb.repo().listar_cuidadores(p)} == {c1}


def test_06_convite_expirado(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    codigo = amb.convite_vencido(p)
    with pytest.raises(ErroConta):
        compartilhar.aceitar(amb.repo(), codigo, c)
    assert amb.repo().listar_cuidadores(p) == []


# ---------- 7 e 8. dose registrada por cuidador, com o autor certo ----------
def test_07_e_08_dose_registrada_por_cuidador_com_autor_correto(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.definir_papel(p, c, "cuidador")
    repo = amb.protegido(c, p, "bloquear")
    med_id, horario = _uma_dose(repo)
    repo.desmarcar_dose(med_id, hoje(), horario)
    repo.marcar_dose(med_id, hoje(), horario)
    dose = next(d for d in _doses(amb, p) if d["medicamento_id"] == med_id and d["horario"] == horario)
    assert str(dose["registrado_por"]) == c                 # o cuidador, nunca o paciente
    assert dose["registrado_via"] == "app"


# ---------- 9. cuidador não altera prescrição ----------
def test_09_cuidador_nao_altera_prescricao(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.definir_papel(p, c, "cuidador")
    repo = amb.protegido(c, p, "bloquear")
    antes = {m["id"]: (m["nome"], m.get("ativo")) for m in amb.repo(p).listar_medicamentos()}
    med_id = next(iter(antes))
    with pytest.raises(AcessoNegado):
        repo.criar_medicamento({"nome": "Inventado", "dosagem": "1mg", "horarios": ["08:00"]})
    with pytest.raises(AcessoNegado):
        repo.atualizar_medicamento(med_id, {"nome": "Trocado"})
    with pytest.raises(AcessoNegado):
        repo.excluir_medicamento(med_id)
    with pytest.raises(AcessoNegado):
        repo.salvar_perfil(alergias=["Inventada"])
    depois = {m["id"]: (m["nome"], m.get("ativo")) for m in amb.repo(p).listar_medicamentos()}
    assert depois == antes
    negados = [a for a in amb.auditoria(p) if a["resultado"] == "negado"]
    assert {a["permissao"] for a in negados} == {"gerenciar_medicamentos"}
    # ver e registrar continua permitido
    assert repo.listar_medicamentos()


def test_09b_modo_observar_registra_sem_bloquear(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.definir_papel(p, c, "cuidador")
    repo = amb.protegido(c, p, "observar")
    med_id = repo.listar_medicamentos()[0]["id"]
    repo.atualizar_medicamento(med_id, {"instrucao": "teste"})       # passa (modo observar)
    observados = [a for a in amb.auditoria(p) if a["resultado"] == "observado"]
    assert [(a["acao"], a["permissao"]) for a in observados] == [("atualizar_medicamento", "gerenciar_medicamentos")]


# ---------- quem já acompanha hoje continua fazendo tudo ----------
def test_familiar_mantem_o_que_ja_fazia(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("familiar")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, "bloquear")
    med_id, horario = _uma_dose(repo)
    repo.desmarcar_dose(med_id, hoje(), horario)
    repo.marcar_dose(med_id, hoje(), horario)
    repo.desmarcar_dose(med_id, hoje(), horario)
    repo.recusar_dose(med_id, hoje(), horario, "Passando mal")
    repo.desfazer_recusa(med_id, hoje(), horario)
    repo.criar_sinal("pressao", 120, 80)
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    repo.criar_sintoma(sintomas.dados("Tontura", 3, agora(), "menos_1h", "", sintomas.em_uso(meds, hoje())))
    repo.salvar_consulta(None, {"tipo": "retorno", "titulo": "Retorno", "data": hoje(), "hora": "10:00",
                                "local": "", "observacao": ""})
    repo.repor_estoque(med_id, 10)
    repo.atualizar_medicamento(med_id, {"instrucao": "ajuste do familiar"})
    repo.salvar_perfil(fonte="grande")
    repo.salvar_perfil(alergias=["Dipirona"])
    repo.somar_agua(hoje(), 250)
    assert repo.listar_sinais(agora().replace(hour=0, minute=0))
    assert not [a for a in amb.auditoria(p) if a["resultado"] != "permitido"]


def test_familiar_nao_gerencia_cuidadores_nem_telegram(amb):
    p, c = amb.conta("ana"), amb.conta("familiar")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, "bloquear")
    for campo in ("cuidador_telefone", "telegram_chat_id", "lembrete_telegram"):
        with pytest.raises(AcessoNegado):
            repo.salvar_perfil(**{campo: None})


def test_paciente_pode_tudo_na_propria_conta(amb):
    p = amb.conta("ana", com_exemplo=True)
    repo = amb.protegido(p, p, "bloquear")
    med_id, _ = _uma_dose(repo)
    repo.atualizar_medicamento(med_id, {"instrucao": "minha"})
    repo.salvar_perfil(cuidador_telefone="61999990000")
    assert repo.contexto.papel == "paciente"


# ---------- banco real: padrões e auditoria ----------
def test_padroes_iguais_no_python_e_no_banco(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    for papel in ("familiar", "cuidador", "supervisor", "profissional_saude", "admin_institucional"):
        sql = amb.cliente.rpc("permissoes_padrao", {"p_papel": papel}).execute().data
        assert set(sql) == set(PADRAO[papel]), papel


def test_auditoria_so_aceita_inclusao(amb):
    if amb.tipo != "supabase":
        pytest.skip("só no banco real")
    t = amb.cliente.table("auditoria_acessos")
    t.insert({"acao": "teste", "resultado": "permitido"}).execute()
    with pytest.raises(Exception):
        amb.cliente.table("auditoria_acessos").update({"acao": "x"}).eq("acao", "teste").execute()
    with pytest.raises(Exception):
        amb.cliente.table("auditoria_acessos").delete().eq("acao", "teste").execute()
