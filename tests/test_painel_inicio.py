"""Painel do paciente (redesign, etapa 4): escolha da dose em destaque e indicadores com dados reais."""
from datetime import datetime

from core.config import FUSO
from core.modelos import Dose, Medicamento
from views import hoje


def _med(nome="Losartana"):
    return Medicamento(id=nome, nome=nome, dose="50mg", unidade="comprimido", qtd_por_dose=1, horarios=["08:00"],
                       estoque=30)


def _dose(h, status, tomada=False, recusa=None):
    return Dose(_med(h), h, datetime(2026, 1, 1, 8, 0, tzinfo=FUSO) if tomada else None, status, recusa)


def test_destaque_e_a_atrasada_antes_da_futura():
    doses = [_dose("20:00", "pendente"), _dose("08:00", "atrasada"), _dose("07:00", "tomada", True)]
    assert hoje._proxima_aberta(doses).horario == "08:00"


def test_destaque_sem_urgente_e_a_primeira_futura():
    doses = [_dose("07:00", "tomada", True), _dose("13:00", "pendente"), _dose("20:00", "pendente")]
    assert hoje._proxima_aberta(doses).horario == "13:00"


def test_recusada_e_registrada_nao_entram():
    doses = [_dose("08:00", "recusada", recusa="enjoo"), _dose("07:00", "tomada", True)]
    assert hoje._proxima_aberta(doses) is None


def test_indicadores_usam_os_numeros_do_dia(monkeypatch):
    saida = []
    monkeypatch.setattr(hoje, "metric_grid", saida.extend)
    doses = [_dose("07:00", "tomada", True), _dose("08:00", "atrasada"), _dose("20:00", "pendente")]
    hoje._indicadores(doses, [], 1, 3, 33, 2, "Faltam 2 doses hoje.", [doses[1]])
    texto = " ".join(saida)
    assert "1 de 3" in texto and "08:00" in texto and "Passaram do horário sem registro" in texto
    assert "Estoque em dia" in texto            # nenhum remédio com estoque baixo


def test_sem_pendencias_diz_nada_pendente(monkeypatch):
    saida = []
    monkeypatch.setattr(hoje, "metric_grid", saida.extend)
    doses = [_dose("07:00", "tomada", True)]
    hoje._indicadores(doses, [], 1, 1, 100, 0, "Muito bem!", [])
    texto = " ".join(saida)
    assert "Nada pendente hoje" in texto and "Nenhuma dose atrasada" in texto
