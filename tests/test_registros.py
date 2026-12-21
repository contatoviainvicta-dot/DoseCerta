"""Cuidador profissional (Fase 3): registro simultâneo (teste obrigatório 13), linha do tempo
"quem registrou" e filtros da Central."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from core.tempo import agora, hoje
from services import compartilhar, painel, registros


def _uma_dose_livre(repo):
    feitas = {(str(d["medicamento_id"]), d["horario"]) for d in repo.doses_no_periodo(hoje(), hoje())}
    for m in repo.listar_medicamentos():
        for h in sorted(m.get("horarios") or []):
            if (str(m["id"]), h) not in feitas and not m.get("injetavel"):
                return m["id"], h
    raise AssertionError("sem dose livre")


def _estoque(amb, p, med_id):
    return next(m["estoque"] for m in amb.repo(p).listar_medicamentos() if m["id"] == med_id)


# ---------- 13. dois cuidadores registrando ao mesmo tempo ----------
def test_13_dois_cuidadores_registrando_simultaneamente(amb):
    p, c1, c2 = amb.conta("ana", com_exemplo=True), amb.conta("c1"), amb.conta("c2")
    amb.vincular(p, c1)
    amb.vincular(p, c2)
    r1, r2 = amb.protegido(c1, p), amb.protegido(c2, p)
    med_id, horario = _uma_dose_livre(r1)
    antes = _estoque(amb, p, med_id)
    if amb.tipo == "supabase":      # de verdade ao mesmo tempo
        with ThreadPoolExecutor(2) as ex:
            avisos = list(ex.map(lambda r: registros.registrar_dose(r, med_id, hoje(), horario), (r1, r2)))
    else:
        avisos = [registros.registrar_dose(r, med_id, hoje(), horario) for r in (r1, r2)]
    assert sorted(a is None for a in avisos) == [False, True]          # um registrou, o outro foi avisado
    aviso = next(a for a in avisos if a)
    assert "já tinha sido registrada por" in aviso
    linhas = [d for d in amb.repo(p).doses_no_periodo(hoje(), hoje())
              if str(d["medicamento_id"]) == str(med_id) and d["horario"] == horario]
    assert len(linhas) == 1                                             # um único registro
    vencedor = str(linhas[0]["registrado_por"])
    assert vencedor in (c1, c2)
    perdedor = c2 if vencedor == c1 else c1
    assert avisos[[c1, c2].index(perdedor)] == aviso
    qtd = next(m.get("qtd_por_dose", 1) for m in amb.repo(p).listar_medicamentos() if m["id"] == med_id)
    assert _estoque(amb, p, med_id) == max(antes - qtd, 0)              # estoque baixou uma vez só


def test_mesma_pessoa_tocando_duas_vezes_nao_gera_aviso(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("c1")
    amb.vincular(p, c)
    r = amb.protegido(c, p)
    med_id, horario = _uma_dose_livre(r)
    assert registros.registrar_dose(r, med_id, hoje(), horario) is None
    assert registros.registrar_dose(r, med_id, hoje(), horario) is None


# ---------- linha do tempo "quem registrou" ----------
def test_linha_do_tempo_mostra_o_autor_sem_valores(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    rp, rc = amb.protegido(p, p), amb.protegido(c, p)
    med_id, horario = _uma_dose_livre(rp)
    registros.registrar_dose(rp, med_id, hoje(), horario)                # a própria paciente
    rc.criar_sinal("pressao", 187, 123, agora())                         # a cuidadora
    eventos, faltou = registros.linha_do_tempo(rc, 2, eu=c)
    assert not faltou
    dose = next(ev for ev in eventos if ev.tipo == "dose" and ev.detalhe.endswith(horario))
    sinal = next(ev for ev in eventos if ev.tipo == "sinal" and ev.autor == "você")
    assert dose.autor not in ("você", "outra pessoa")                    # nome da paciente
    assert sinal.detalhe == "Pressão"
    assert not any("187" in ev.detalhe or "123" in ev.detalhe for ev in eventos)   # sem valores clínicos


def test_linha_do_tempo_respeita_permissoes(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", ["registrar_doses"])
    eventos, faltou = registros.linha_do_tempo(amb.protegido(c, p, "bloquear"), 7, eu=c)
    assert "sinais vitais" in faltou and "sintomas" in faltou
    assert {ev.tipo for ev in eventos} <= {"dose", "recusa", "aplicacao"}
    assert not [a for a in amb.auditoria(p) if a["resultado"] == "negado"]   # nem tentou ler o que não pode


# ---------- filtros da Central ----------
def test_resumo_tem_os_dados_dos_filtros(amb):
    p, c = amb.conta("ana", com_exemplo=True), amb.conta("carla")
    amb.vincular(p, c)
    amb.repo(p).salvar_consulta(None, {"tipo": "retorno", "titulo": "Retorno", "data": hoje(), "hora": "23:50",
                                       "local": "", "observacao": ""})
    r = painel.resumo_paciente(amb.protegido(c, p))
    assert r["consulta_hoje"] is True
    assert isinstance(r["atrasadas"], int) and isinstance(r["estoque_baixo"], bool)
    compartilhar.definir_permissoes(amb.repo(), p, p, c, "cuidador", ["registrar_doses"])
    assert painel.resumo_paciente(amb.protegido(c, p))["consulta_hoje"] is False   # sem ver consultas
