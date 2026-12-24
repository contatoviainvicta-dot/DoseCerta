"""Vocabulário único do estado da dose (redesign, etapa 5): sem "administrada", registrar ≠ tomar."""
import re
from datetime import datetime
from pathlib import Path

from core.config import FUSO
from core.modelos import Dose, Medicamento
from ui import estados as est
from views import hoje

RAIZ = Path(__file__).resolve().parents[1]


def _dose(status, tomada=False, recusa=None):
    med = Medicamento(id="m", nome="Losartana", dose="50mg", unidade="comprimido", qtd_por_dose=1,
                      horarios=["08:00"], estoque=30)
    return Dose(med, "08:00", datetime(2026, 1, 1, 8, 0, tzinfo=FUSO) if tomada else None, status, recusa)


def test_nenhuma_tela_da_rotina_diz_administrada():
    """O app não sabe se o remédio foi administrado; só o que foi registrado."""
    for arq in ("views/hoje.py", "views/calendario.py", "services/registros.py", "ui/estados.py", "ui/dialogos.py"):
        textos = re.findall(r'"([^"]*)"', (RAIZ / arq).read_text())
        assert not [t for t in textos if re.search(r"\badministrad", t, re.I)], arq


def test_situacao_usa_o_vocabulario():
    assert hoje.situacao(_dose("pendente"))[0] == est.PROGRAMADA
    assert hoje.situacao(_dose("agora"))[0] == est.NA_HORA
    assert hoje.situacao(_dose("atrasada"))[0] == est.ATRASADA
    assert hoje.situacao(_dose("recusada", recusa="enjoo"))[0] == est.NAO_TOMADA
    assert hoje.situacao(_dose("tomada", tomada=True))[0].startswith(est.REGISTRADA)


def test_proxima_dose_usa_o_vocabulario():
    assert hoje.estado_proxima(_dose("atrasada"))[0] == est.ATRASADA
    assert hoje.estado_proxima(_dose("tomada", tomada=True))[0] == est.REGISTRADA


def test_legenda_explica_que_registrar_nao_confirma():
    texto = est.legenda_html()
    for rotulo, _, _ in est.LEGENDA:
        assert rotulo in texto
    assert "não confirma que o remédio foi tomado" in texto
    assert texto.count("<svg") == len(est.LEGENDA)          # cada estado com ícone, não só cor
