"""Tela que ficou aberta: revogação vale também para leituras, e permissão restrita não quebra o app."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.tempo import hoje
from services import autorizador as az
from services import compartilhar
from services.autenticacao import ErroConta
from services.autorizador import AcessoNegado

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _passar_tempo(monkeypatch, segundos: float) -> None:
    real = az.monotonic
    monkeypatch.setattr(az, "monotonic", lambda: real() + segundos)


@pytest.mark.parametrize("modo", ["observar", "bloquear"])
def test_leitura_para_depois_da_revogacao(amb, monkeypatch, modo):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p, modo)
    assert repo.listar_medicamentos()
    amb.desvincular(p, c, por=p)
    _passar_tempo(monkeypatch, az.VALIDADE_LEITURA_S + 1)
    with pytest.raises(AcessoNegado):
        repo.listar_medicamentos()
    assert not repo.vinculo_ativo
    with pytest.raises(AcessoNegado):
        repo.obter_perfil()


def test_leitura_usa_as_permissoes_novas(amb, monkeypatch):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p)
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "familiar", [az.VISUALIZAR_CONSULTAS])
    _passar_tempo(monkeypatch, az.VALIDADE_LEITURA_S + 1)
    with pytest.raises(AcessoNegado):
        repo.listar_medicamentos()
    assert repo.vinculo_ativo                     # perdeu a permissão, não o vínculo
    repo.listar_consultas(hoje())


def test_leitura_recente_nao_consulta_de_novo(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p)
    chamadas = []
    original = repo._base.permissoes_vinculo
    repo._base.permissoes_vinculo = lambda *a: chamadas.append(a) or original(*a)
    repo.listar_medicamentos()
    repo.obter_perfil()
    assert chamadas == []


def test_falha_de_rede_nega_mas_nao_encerra_o_vinculo(amb, monkeypatch):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p)
    original = repo._base.permissoes_vinculo

    def fora(*a):
        raise ConnectionError("fora do ar")
    repo._base.permissoes_vinculo = fora
    _passar_tempo(monkeypatch, az.VALIDADE_LEITURA_S + 1)
    with pytest.raises(AcessoNegado):
        repo.listar_medicamentos()
    assert repo.vinculo_ativo
    repo._base.permissoes_vinculo = original      # a rede voltou
    assert repo.listar_medicamentos()


def test_convite_cancelado_nao_aparece_como_valido(amb):
    p = amb.conta("ana")
    codigo = compartilhar.gerar_convite(amb.repo(), p)
    assert compartilhar.consultar(amb.repo(), codigo)["valido"]
    compartilhar.cancelar_convite(amb.repo(), p, p, compartilhar._hash(codigo))
    assert not compartilhar.consultar(amb.repo(), codigo)["valido"]


def _abrir(amb, p, c):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["_dosecerta_memoria"] = amb.armazem
    at.session_state["_usuario"] = {"id": c, "email": "c@exemplo.invalid"}
    at.session_state["_conta_ativa"], at.session_state["_conta_decidida"] = p, True
    at.session_state["_onb_ok"] = c
    return at.run()


@pytest.mark.parametrize("aba", ["hoje", "calendario", "estoque", "relatorios", "rede"])
@pytest.mark.parametrize("permissoes", [
    None, [], [az.VISUALIZAR_CONSULTAS], [az.VISUALIZAR_MEDICAMENTOS], [az.VISUALIZAR_ESTOQUE],
    [az.REGISTRAR_SINTOMAS]], ids=["todas", "nenhuma", "consultas", "remedios", "estoque", "sintomas"])
def test_app_abre_com_permissao_restrita(amb, permissoes, aba):
    if amb.tipo != "memoria":
        pytest.skip("a tela roda no modo demonstração")
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    if permissoes is not None:
        compartilhar.definir_permissoes(amb.repo(), p, p, c, "familiar", permissoes)
    at = _abrir(amb, p, c)
    at.session_state["aba"] = aba
    at.run()
    assert not at.exception, [x.message for x in at.exception]
    assert at.session_state["_conta_ativa"] == p
    assert len(at.error) <= 1                     # no máximo um aviso, sem repetir


def test_app_volta_para_a_propria_conta_quando_o_acesso_acaba(amb):
    if amb.tipo != "memoria":
        pytest.skip("a tela roda no modo demonstração")
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    at = _abrir(amb, p, c)
    assert at.session_state["_conta_ativa"] == p
    amb.desvincular(p, c, por=p)
    at.run()
    assert not at.exception and at.session_state["_conta_ativa"] == c


def test_verificacao_automatica_recarrega_quando_o_acesso_acaba(amb, monkeypatch):
    from ui import vigia as v
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    repo = amb.protegido(c, p)
    recarregou = []
    monkeypatch.setattr(v.st, "rerun", lambda *a, **k: recarregou.append(True))
    v.vigia.__wrapped__(repo)
    assert not recarregou
    amb.desvincular(p, c, por=p)
    _passar_tempo(monkeypatch, az.VALIDADE_LEITURA_S + 1)
    v.vigia.__wrapped__(repo)
    assert recarregou


def test_convite_cancelado_nao_pode_ser_aceito(amb):
    p, c = amb.conta("ana"), amb.conta("cuidador")
    codigo = compartilhar.gerar_convite(amb.repo(), p)
    compartilhar.cancelar_convite(amb.repo(), p, p, compartilhar._hash(codigo))
    with pytest.raises(ErroConta, match="cancelado"):
        compartilhar.aceitar(amb.repo(), codigo, c)


def test_registrar_dose_depois_da_revogacao_com_a_tela_aberta(amb, monkeypatch):
    """O cuidador toca em Registrar depois que o paciente tirou o acesso: nada é gravado e não há erro técnico."""
    from services import registros
    from services.autorizador import RepoProtegido
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("cuidador")
    amb.vincular(p, c)
    base = amb.protegido(c, p)
    repo = RepoProtegido(base._repo, base._ctx, base._base, "bloquear", em_callback=lambda: True)   # dentro do botão
    med = repo.listar_medicamentos()[0]
    horario = med["horarios"][0]
    amb.desvincular(p, c, p)
    _passar_tempo(monkeypatch, az.VALIDADE_LEITURA_S + 1)
    assert registros.registrar_dose(repo, med["id"], hoje(), horario) is None
    assert not repo.vinculo_ativo
    feitas = [d for d in amb.repo(p).doses_no_periodo(hoje(), hoje())
              if str(d["medicamento_id"]) == str(med["id"]) and d["horario"] == horario]
    assert not [d for d in feitas if str(d.get("registrado_por") or "") == str(c)]
