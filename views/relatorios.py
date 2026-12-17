"""Tela Relatórios: adesão, sinais vitais e PDF para o médico."""
from __future__ import annotations

from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

from core.config import DIAS_RELATORIO, META_GLICEMIA, META_PRESSAO, PALETAS
from core.modelos import Medicamento, Perfil, SinalVital
from core.tempo import agora, data_curta, hoje, quando
from services.adesao import calcular
from services.agenda import mapa_tomadas
from services.relatorio_pdf import gerar_pdf
from ui.componentes import chip, e, html, titulo_tela


def _excluir(repo, sinal_id: str) -> None:
    repo.excluir_sinal(sinal_id)
    st.session_state["_aviso"] = "Registro excluído"


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Relatórios", "Adesão ao tratamento e sinais vitais")
    dia = hoje()
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    tomadas = mapa_tomadas(repo.doses_no_periodo(dia - timedelta(days=DIAS_RELATORIO), dia))
    adesao = calcular(meds, tomadas, dia, perfil.iniciado_em)
    sinais = [SinalVital.de_dict(s) for s in repo.listar_sinais(agora() - timedelta(days=DIAS_RELATORIO + 1))]
    cores = PALETAS.get(perfil.paleta, PALETAS["petroleo"])

    with st.container(key="card_adesao"):
        html('<p class="dc dc-mu"><b>Adesão · últimos 30 dias</b></p>')
        if adesao.percentual is None:
            st.write("O gráfico aparece a partir de amanhã, depois do seu primeiro dia completo de registros.")
        else:
            esq = adesao.esquecidas
            html(f'<div class="dc"><p><span class="dc-pct">{adesao.percentual}%</span> <b>de regularidade</b></p>'
                 f'<p class="dc-mu">{adesao.dias_completos} de {len(adesao.dias)} dias com todas as doses · '
                 f'{esq} {"dose esquecida" if esq == 1 else "doses esquecidas"}</p></div>')
            df = pd.DataFrame([{"Dia": d.data.strftime("%d/%m"), "Adesão": round(d.feitas / d.esperadas * 100),
                                "Doses": f"{d.feitas} de {d.esperadas}",
                                "Situação": "Todas as doses" if d.completo else "Dose esquecida"} for d in adesao.dias])
            grafico = alt.Chart(df).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
                x=alt.X("Dia:O", sort=None, axis=alt.Axis(title=None, labels=False, ticks=False)),
                y=alt.Y("Adesão:Q", scale=alt.Scale(domain=[0, 100]), axis=alt.Axis(title=None, values=[0, 50, 100], labelExpr="datum.value + '%'")),
                color=alt.Color("Situação:N", legend=None,
                                scale=alt.Scale(domain=["Todas as doses", "Dose esquecida"], range=[cores["ok"], cores["amber"]])),
                tooltip=["Dia", "Doses", "Situação"],
            ).properties(height=150)
            st.altair_chart(grafico, width="stretch")
            html(f'<div class="dc dc-row dc-mu" style="font-size:.85rem"><span>{data_curta(adesao.dias[0].data)}</span><span>Ontem</span></div>'
                 f'<div class="dc dc-legenda"><span><i style="background:{cores["ok"]}"></i>Todas as doses</span>'
                 f'<span><i style="background:{cores["amber"]}"></i>Dose esquecida</span></div>')

    with st.container(key="card_vitais"):
        st.subheader("Registrar hoje")
        tipo = st.segmented_control("Medida", ["Pressão", "Glicemia"], default="Pressão", key="tipo_vital",
                                    width="stretch", label_visibility="collapsed") or "Pressão"
        with st.form("form_vital", clear_on_submit=True, border=False):
            if tipo == "Pressão":
                c1, c2 = st.columns(2)
                v1 = c1.number_input("Máxima", 40, 300, value=None, placeholder="120")
                v2 = c2.number_input("Mínima", 20, 200, value=None, placeholder="80")
                st.caption("Em mmHg. Ex.: 12 por 8 = 120 / 80")
            else:
                v1 = st.number_input("Glicemia (mg/dL)", 10, 700, value=None, placeholder="98")
                v2 = None
            if st.form_submit_button("Salvar registro", width="stretch"):
                if v1 is None or (tipo == "Pressão" and v2 is None):
                    st.error("Preencha os valores.")
                else:
                    repo.criar_sinal("pressao" if tipo == "Pressão" else "glicemia", v1, v2)
                    st.session_state["_aviso"] = "Registro salvo"
                    st.rerun()

        st.markdown("**Histórico recente**")
        if not sinais:
            st.caption("Nenhum registro ainda.")
        for s in sinais[:6]:
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            c1.markdown(f'<div class="dc"><p class="dc-mu" style="font-size:.9rem;margin:0">{s.nome} · {quando(s.medido_em)}</p>'
                        f'<p style="display:flex;flex-wrap:wrap;align-items:center;gap:.5rem;margin:0"><b style="font-size:1.25rem">{s.valor}</b>'
                        f'<span class="dc-mu">{s.unidade}</span>{chip("Na meta", "ok") if s.na_meta else chip("Fora da meta", "bad")}</p></div>',
                        unsafe_allow_html=True)
            c2.button("", icon=":material/delete:", key=f"del_{s.id}", help="Excluir registro", on_click=_excluir, args=(repo, s.id))
        st.caption(f"Metas gerais: pressão abaixo de {META_PRESSAO[0]}/{META_PRESSAO[1]}, glicemia entre "
                   f"{META_GLICEMIA[0]} e {META_GLICEMIA[1]}. Siga a meta do seu médico.")

    st.download_button("Gerar PDF para o Médico", type="primary", width="stretch", icon=":material/picture_as_pdf:",
                       data=gerar_pdf(perfil, meds, adesao, sinais), mime="application/pdf",
                       file_name=f"DoseCerta_relatorio_{dia.isoformat()}.pdf", key="pdf")
