"""Verifica a cada minuto se é hora de algum remédio ou de beber água."""
from __future__ import annotations

import time as _time

import streamlit as st

from core.config import AGUA_HORAS, AGUA_INTERVALO_MIN, LEMBRETE_JANELA_MIN, LEMBRETE_REPETIR_MIN
from core.modelos import Medicamento, Perfil
from core.tempo import agora, hoje, minutos
from services.agenda import carregar_recusas, doses_do_dia, mapa_tomadas
from services.alertas import som_alarme
from services.autorizador import AcessoNegado


def _copos_hoje(repo, dia) -> int:
    try:
        return repo.agua_do_dia(dia)
    except Exception:  # arquivo database/12_agua.sql ainda não rodado
        return 0


@st.fragment(run_every=60)
def vigia(repo) -> None:
    try:
        _verificar(repo)
    except AcessoNegado:
        if not repo.vinculo_ativo:      # acesso retirado com a tela aberta: recarrega e sai da conta
            st.rerun()
        # sem permissão para ver doses (ou sem internet agora): só não há lembrete, sem erro na tela
        st.session_state.pop("_aviso_erro", None)
        st.session_state.pop("_negado", None)


def _verificar(repo) -> None:
    perfil = Perfil.de_dict(repo.obter_perfil())
    if not perfil.iniciado_em:
        return
    dia, momento, agora_s = hoje(), agora(), _time.time()
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    doses = doses_do_dia(meds, mapa_tomadas(repo.doses_no_periodo(dia, dia)), dia, momento,
                         recusas=carregar_recusas(repo, dia, dia))
    lembrados = st.session_state.setdefault("_lembrados", {})
    atual = momento.hour * 60 + momento.minute
    tocar = False

    for d in doses:
        if d.tomada or d.recusada:
            continue
        atraso = atual - minutos(d.horario)
        if atraso < 0 or atraso > LEMBRETE_JANELA_MIN:
            continue
        chave = f"{dia}_{d.chave}"
        ultimo = lembrados.get(chave)
        if ultimo is None and atraso > 15:
            lembrados[chave] = agora_s      # app aberto depois do horário: o aviso já aparece na tela
            continue
        repetir = perfil.alerta_sonoro and ultimo is not None and agora_s - ultimo >= LEMBRETE_REPETIR_MIN * 60
        if ultimo is None or repetir:
            lembrados[chave] = agora_s
            st.toast(f"Hora do remédio: {d.med.nome_completo} ({d.horario})", icon=":material/medication:", duration="long")
            tocar = tocar or perfil.alerta_sonoro

    if perfil.lembrete_agua and AGUA_HORAS[0] <= momento.hour < AGUA_HORAS[1]:
        ultimo_agua = st.session_state.setdefault("_agua", agora_s)
        if agora_s - ultimo_agua >= AGUA_INTERVALO_MIN * 60:
            st.session_state["_agua"] = agora_s
            if _copos_hoje(repo, dia) < (perfil.agua_meta or 8):
                st.toast("Hora de beber um copo de água. Marque na tela Hoje.", icon=":material/water_drop:",
                         duration="long")

    if tocar:
        with st.container(key="alarme"):
            st.audio(som_alarme(), format="audio/wav", autoplay=True)
