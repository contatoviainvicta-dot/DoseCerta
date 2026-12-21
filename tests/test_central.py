"""Central familiar (Fase 2): vários pacientes, papéis, permissões escolhidas pelo paciente,
cancelamento de convite, histórico e relatórios conforme permissão (testes obrigatórios 1 e 15)."""
from __future__ import annotations

import pytest

from core.tempo import hoje
from services import compartilhar, painel
from services.autenticacao import ErroConta
from services.autorizador import PADRAO, AcessoNegado
from services.contexto import montar


def _uma_dose(repo):
    med = next(m for m in repo.listar_medicamentos() if m.get("horarios"))
    return med["id"], sorted(med["horarios"])[0]


# ---------- 1. um cuidador, vários pacientes ----------
def test_01_cuidador_acompanha_varios_pacientes(amb):
    c = amb.conta("cuidador")
    pacientes = [amb.conta(n, com_exemplo=True) for n in ("ana", "bia", "caio")]
    for p in pacientes:
        amb.vincular(p, c)
    estranho = amb.conta("estranho", com_exemplo=True)
    assert {str(x["id"]) for x in amb.repo().listar_pacientes(c)} == set(pacientes)
    for p in pacientes:
        r = painel.resumo_paciente(amb.protegido(c, p, "bloquear"))
        assert r["iniciado"] and r["total"] > 0 and not r["sem_permissao"]
    assert montar(amb.repo(), c, estranho) is None          # fora da carteira: nem monta


# ---------- 15. relatórios conforme permissão ----------
def test_15_relatorio_conforme_permissoes(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.protegido(c, p, "observar").exigir("visualizar_relatorios", "ver_relatorios")   # tem: passa
    sem = [x for x in PADRAO["cuidador"] if x != "visualizar_relatorios"]
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", sem)
    repo = amb.protegido(c, p, "observar")      # mesmo observando: o paciente escolheu, então vale
    with pytest.raises(AcessoNegado):
        repo.exigir("visualizar_relatorios", "ver_relatorios")
    assert any(a["acao"] == "ver_relatorios" and a["resultado"] == "negado" for a in amb.auditoria(p))


# ---------- convites com papel ----------
def test_convite_de_cuidador_ja_entra_sem_alterar_receita(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    codigo = compartilhar.gerar_convite(amb.repo(), p, "cuidador")
    compartilhar.aceitar(amb.repo(), codigo, c)
    ctx = montar(amb.repo(), c, p)
    assert ctx.papel == "cuidador" and ctx.personalizado
    assert set(ctx.permissoes) == set(PADRAO["cuidador"])
    repo = amb.protegido(c, p, "observar")      # vale mesmo no modo observar
    med_id, horario = _uma_dose(repo)
    with pytest.raises(AcessoNegado):
        repo.atualizar_medicamento(med_id, {"instrucao": "trocada"})
    repo.desmarcar_dose(med_id, hoje(), horario)
    repo.marcar_dose(med_id, hoje(), horario)    # registrar continua permitido


def test_convite_cancelado_nao_vale(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    codigo = compartilhar.gerar_convite(amb.repo(), p)
    pendentes = amb.repo().listar_convites(p)
    assert len(pendentes) == 1
    compartilhar.cancelar_convite(amb.repo(), p, p, pendentes[0]["codigo_hash"])
    assert amb.repo().listar_convites(p) == []
    with pytest.raises(ErroConta):
        compartilhar.aceitar(amb.repo(), codigo, c)


def test_so_o_paciente_cancela_convite(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    compartilhar.gerar_convite(amb.repo(), p)
    h = amb.repo().listar_convites(p)[0]["codigo_hash"]
    with pytest.raises(ErroConta):
        compartilhar.cancelar_convite(amb.repo(), c, p, h)
    assert len(amb.repo().listar_convites(p)) == 1


# ---------- permissões escolhidas pelo paciente ----------
def test_so_o_paciente_define_permissoes(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    amb.vincular(p, c)
    with pytest.raises(ErroConta):              # o próprio cuidador tentando se dar permissão
        compartilhar.definir_permissoes(amb.repo(), c, p, c, "familiar", ["gerenciar_medicamentos"])
    with pytest.raises(ErroConta):              # gerenciar cuidadores não pode ser delegado
        compartilhar.definir_permissoes(amb.repo(), p, p, c, "familiar", ["gerenciar_cuidadores"])
    assert montar(amb.repo(), c, p).personalizado is False


def test_permissao_retirada_vale_na_hora(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("familiar")
    amb.vincular(p, c)
    tela_aberta = amb.protegido(c, p, "observar")
    med_id, horario = _uma_dose(tela_aberta)
    sem_doses = [x for x in PADRAO["familiar"] if x != "registrar_doses"]
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "familiar", sem_doses)
    with pytest.raises(AcessoNegado):           # gravação reconfere no banco
        tela_aberta.marcar_dose(med_id, hoje(), horario)
    alteracao = next(a for a in amb.auditoria(p) if a["acao"] == "permissoes_alteradas")
    assert set(alteracao["detalhes"]) == {"para", "papel", "permissoes"}   # nada clínico


def test_resumo_sem_permissao_de_ver_remedios(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", ["registrar_sintomas"])
    r = painel.resumo_paciente(amb.protegido(c, p, "observar"))
    assert r["sem_permissao"] and r["total"] == 0


# ---------- histórico ----------
def test_historico_mostra_ativos_e_revogados(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    amb.vincular(p, c)
    amb.desvincular(p, c, por=p)
    amb.vincular(p, c)
    hist = amb.repo().historico_acessos(p)
    assert sorted(h["status"] for h in hist) == ["ativo", "revogado"]
    assert next(h for h in hist if h["status"] == "revogado")["revogado_por_nome"] == "paciente"
