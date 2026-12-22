"""Auditoria, etapa 3: Central de cuidados em lote, sempre respeitando a permissão de cada paciente."""
from __future__ import annotations

from datetime import timedelta

import pytest

import data
import data.fabrica
from core.tempo import agora, hoje
from services import painel
from services.autorizador import PADRAO, RepoProtegido
from services.contexto import VerificacaoIndisponivel


class _ErroMigracao(Exception):
    code = "PGRST202"


@pytest.fixture
def central(amb, monkeypatch):
    """Faz a Central usar o banco de teste. `central(contas, lote=True)` devolve os resumos por id."""
    monkeypatch.setattr(data, "obter_repositorio", amb.repo)
    monkeypatch.setattr(data, "obter_repositorio_paciente",
                        lambda ctx, *a: RepoProtegido(amb.repo(ctx.paciente_id), ctx, amb.repo(), "bloquear"))
    monkeypatch.setattr(data.fabrica, "modo_autorizacao", lambda base: "bloquear")

    def rodar(ator, ids, lote=True):
        contas = [{"id": i, "nome": f"conta {i[:4]}", "propria": i == ator} for i in ids]
        with monkeypatch.context() as m:
            if not lote:
                m.setattr(painel, "_resumos_em_lote", lambda *a: None)
            return {r["id"]: r for r in painel.resumos_central(ator, contas)}
    return rodar


def _essencial(r):
    p = r["proxima"]
    return {**{k: r[k] for k in ("iniciado", "sem_permissao", "erro", "feitas", "total", "atrasadas",
                                 "estoque_baixo", "consulta_hoje", "niveis", "papel")},
            "proxima": (p.med.nome, p.horario, p.status) if p else None,
            "alertas": sorted((a.tipo, a.titulo) for a in r["alertas"]),
            "ultimo": (str((r["ultimo"] or {}).get("por")), (r["ultimo"] or {}).get("tipo")) if r["ultimo"] else None}


def _rede(amb):
    """Carla acompanha Ana (familiar) e Bia (cuidadora só de consultas) e tem a própria conta."""
    carla = amb.conta("carla", com_exemplo=True)
    ana, bia = amb.conta("ana", com_exemplo=True), amb.conta("bia", com_exemplo=True)
    amb.vincular(ana, carla)
    amb.vincular(bia, carla)
    amb.definir_papel(bia, carla, "cuidador", ["visualizar_consultas"])
    return carla, ana, bia


def test_lote_da_o_mesmo_resultado_que_um_por_um(amb, central):
    carla, ana, bia = _rede(amb)
    amb.protegido(carla, ana).marcar_dose(  # Carla registra uma dose da Ana
        amb.repo(ana).listar_medicamentos()[0]["id"], hoje(), amb.repo(ana).listar_medicamentos()[0]["horarios"][0])
    ids = [carla, ana, bia]
    lote, antigo = central(carla, ids), central(carla, ids, lote=False)
    assert set(lote) == set(antigo) == set(ids)
    for i in ids:
        assert _essencial(lote[i]) == _essencial(antigo[i]), i
    assert lote[ana]["ultimo"]["por"] == carla              # última atualização: quem registrou


def test_lote_respeita_a_permissao_de_cada_paciente(amb, central):
    carla, ana, bia = _rede(amb)
    r = central(carla, [carla, ana, bia])
    assert r[bia]["sem_permissao"] and r[bia]["total"] == 0 and not r[bia]["alertas"]
    assert r[bia]["ultimo"] is None                         # sem "ver histórico": não vê quem registrou
    assert r[ana]["total"] > 0 and r[ana]["papel"] == "familiar"


def test_vinculo_revogado_e_outro_paciente_ficam_de_fora(amb, central):
    carla, ana, bia = _rede(amb)
    estranho = amb.conta("estranho", com_exemplo=True)
    amb.desvincular(ana, carla, ana)
    r = central(carla, [carla, ana, bia, estranho])          # lista da tela desatualizada ou adulterada
    assert ana not in r and estranho not in r and bia in r
    # nem pedindo direto ao banco os dados voltam
    dia = hoje()
    linhas = amb.repo().central_lote(carla, [ana, estranho, bia], dia - timedelta(days=7), dia,
                                     agora() - timedelta(days=8), agora() - timedelta(days=100))
    assert {str(l["paciente_id"]) for l in linhas} == {bia}


def test_permissao_retirada_vale_na_hora(amb, central):
    carla, ana, _ = _rede(amb)
    assert central(carla, [ana])[ana]["total"] > 0
    amb.definir_papel(ana, carla, "familiar", ["visualizar_consultas"])
    assert central(carla, [ana])[ana]["sem_permissao"]


def test_sem_o_arquivo_29_usa_o_jeito_antigo(amb, central, monkeypatch):
    carla, ana, bia = _rede(amb)
    tipo = type(amb.repo())
    monkeypatch.setattr(tipo, "central_lote", lambda *a, **k: (_ for _ in ()).throw(_ErroMigracao()))
    r = central(carla, [carla, ana, bia])
    assert r[ana]["total"] > 0 and r[bia]["sem_permissao"]


def test_banco_fora_do_ar_nega(amb, central, monkeypatch):
    carla, ana, _ = _rede(amb)
    tipo = type(amb.repo())
    monkeypatch.setattr(tipo, "vinculos_do_ator", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("fora")))
    with pytest.raises(VerificacaoIndisponivel):
        central(carla, [carla, ana])


def test_numero_de_consultas_nao_cresce_com_o_numero_de_pacientes(amb, central, monkeypatch):
    if amb.tipo != "supabase":
        pytest.skip("conta as consultas ao banco real")
    carla = amb.conta("carla")
    pacientes = [amb.conta(f"p{i}", com_exemplo=True) for i in range(6)]
    for p in pacientes:
        amb.vincular(p, carla)
    chamadas = []
    cli = amb.cliente
    tab, rpc = cli.table, cli.rpc
    monkeypatch.setattr(cli, "table", lambda nome: (chamadas.append(nome), tab(nome))[1])
    monkeypatch.setattr(cli, "rpc", lambda f, p: (chamadas.append(f), rpc(f, p))[1])

    def contar(ids, lote=True):
        chamadas.clear()
        central(carla, ids, lote)
        return len(chamadas)
    dois, seis = contar(pacientes[:2]), contar(pacientes)
    antigo = contar(pacientes, lote=False)
    print(f"consultas ao banco: lote 2 pacientes={dois}, lote 6={seis}, um por um 6={antigo}")
    assert seis == dois, (dois, seis)                      # não cresce com mais pacientes
    assert seis * 4 < antigo, (seis, antigo)               # e é bem menos que um por um


def test_ultimo_registro_do_cuidador(amb):
    ana, carla = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(ana, carla)
    amb.definir_papel(ana, carla, "cuidador")
    med = amb.repo(ana).listar_medicamentos()[0]
    amb.protegido(carla, ana).marcar_dose(med["id"], hoje(), med["horarios"][0])
    u = amb.protegido(carla, ana).ultimo_registro()
    assert str(u["por"]) == carla and u["tipo"] == "dose" and u["por_nome"]
    amb.definir_papel(ana, carla, "cuidador", sorted(PADRAO["cuidador"] - {"visualizar_historico_doses"}))
    from services.autorizador import AcessoNegado
    with pytest.raises(AcessoNegado):
        amb.protegido(carla, ana).ultimo_registro()


def test_busca_sem_acento():
    from views.central import _normal
    assert "jose" in _normal("Dona José da Silva") and _normal("ÁGATA") == "agata"
