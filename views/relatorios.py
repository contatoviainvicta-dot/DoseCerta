"""Tela Relatórios: adesão, sinais vitais e PDF para o médico."""
from __future__ import annotations

from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from core.config import FUSO, DIAS_RELATORIO, META_FREQUENCIA, META_GLICEMIA, META_PRESSAO
from core.modelos import Consulta, Medicamento, Perfil, SinalVital
from core.tempo import agora, hoje, quando
from services import historico, indicadores
from services.adesao import autores_das_doses, calcular
from services.compartilhar import nome_exibicao
from services.agenda import carregar_recusas, mapa_tomadas
from services.relatorio_pdf import Periodo, gerar_pdf
from ui.componentes import chip, e, html, titulo_tela
from views import consultas


def _excluir(repo, sinal_id: str) -> None:
    repo.excluir_sinal(sinal_id)
    st.session_state["_aviso"] = "Registro excluído"


PERIODOS = {"7 dias": 7, "30 dias": 30, "90 dias": 90}
MEDIDAS = {"Pressão": "pressao", "Glicemia": "glicemia", "Batimentos": "frequencia", "Peso": "peso"}


def _chip_ref(s: SinalVital) -> str:
    if s.na_meta is None:
        return ""
    return chip("Na referência", "ok") if s.na_meta else chip("Fora da referência", "bad")
# Cores das séries (conferidas para daltonismo); os nomes também aparecem na legenda e na tabela.
CORES_IND = {"adesao": "#257DE0", "pontualidade": "#F47230", "continuidade": "#00B894"}


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Relatórios", "Consultas, adesão ao tratamento e sinais vitais")
    dia = hoje()
    escolha = st.segmented_control("Período", list(PERIODOS), default=f"{DIAS_RELATORIO} dias", key="periodo_rel",
                                   width="stretch", label_visibility="collapsed") or f"{DIAS_RELATORIO} dias"
    n = PERIODOS[escolha]
    inicio = dia - timedelta(days=n)
    meds = [Medicamento.de_dict(m) for m in repo.medicamentos_desde(inicio)]
    linhas = repo.doses_no_periodo(inicio, dia)
    adesao = calcular(meds, mapa_tomadas(linhas), dia, perfil.iniciado_em, n_dias=n, autores=autores_das_doses(linhas),
                      recusas=carregar_recusas(repo, inicio, dia))
    ind = indicadores.calcular(adesao, n)
    sinais = [SinalVital.de_dict(s) for s in repo.listar_sinais(agora() - timedelta(days=n + 1))]

    consultas.cartao(repo)

    with st.container(key="card_adesao"):
        _indicadores(adesao, ind, n, perfil)

    with st.container(key="card_vitais"):
        st.subheader("Registrar hoje")
        tipo = st.segmented_control("Medida", list(MEDIDAS), default="Pressão", key="tipo_vital",
                                    width="stretch", label_visibility="collapsed") or "Pressão"
        with st.form("form_vital", clear_on_submit=True, border=False):
            v2 = None
            if tipo == "Pressão":
                c1, c2 = st.columns(2)
                v1 = c1.number_input("Máxima", 40, 300, value=None, placeholder="120")
                v2 = c2.number_input("Mínima", 20, 200, value=None, placeholder="80")
                st.caption("Em mmHg. Ex.: 12 por 8 = 120 / 80")
            elif tipo == "Glicemia":
                v1 = st.number_input("Glicemia (mg/dL)", 10, 700, value=None, placeholder="98")
            elif tipo == "Batimentos":
                v1 = st.number_input("Frequência cardíaca (batimentos por minuto)", 20, 250, value=None, placeholder="72")
                st.caption("Meça em repouso, sentado, depois de 5 minutos parado.")
            else:
                v1 = st.number_input("Peso (kg)", 2.0, 350.0, value=None, step=0.1, format="%.1f", placeholder="72,5")
                st.caption("De preferência sempre no mesmo horário, pela manhã.")
            if st.form_submit_button("Salvar registro", width="stretch"):
                if v1 is None or (tipo == "Pressão" and v2 is None):
                    st.error("Preencha os valores.")
                else:
                    valor = round(v1 * 10) if tipo == "Peso" else int(v1)     # peso em décimos de kg
                    try:
                        repo.criar_sinal(MEDIDAS[tipo], valor, v2)
                    except Exception:  # arquivo database/14_recusas_sinais.sql ainda não rodado
                        st.error("Ainda não dá para salvar esta medida: falta rodar o arquivo "
                                 "database/14_recusas_sinais.sql no Supabase.")
                    else:
                        st.session_state["_aviso"] = "Registro salvo"
                        st.rerun()

        st.markdown("**Histórico recente**")
        if not sinais:
            st.caption("Nenhum registro ainda.")
        for s in sinais[:6]:
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            c1.markdown(f'<div class="dc"><p class="dc-mu" style="font-size:.9rem;margin:0">{s.nome} · {quando(s.medido_em)}</p>'
                        f'<p style="display:flex;flex-wrap:wrap;align-items:center;gap:.5rem;margin:0"><b style="font-size:1.25rem">{s.valor}</b>'
                        f'<span class="dc-mu">{s.unidade}</span>{_chip_ref(s)}</p></div>',
                        unsafe_allow_html=True)
            c2.button("", icon=":material/delete:", key=f"del_{s.id}", help="Excluir registro", on_click=_excluir, args=(repo, s.id))
        st.caption(f"Referências gerais: pressão abaixo de {META_PRESSAO[0]}/{META_PRESSAO[1]}, glicemia entre "
                   f"{META_GLICEMIA[0]} e {META_GLICEMIA[1]}, batimentos em repouso entre {META_FREQUENCIA[0]} e "
                   f"{META_FREQUENCIA[1]}. Siga a meta do seu médico.")

    with st.container(key="card_pdf"):
        st.subheader("Relatório para o médico")
        st.caption(f"PDF dos últimos {n} dias, em 6 partes: identificação, resumo e indicadores de adesão, "
                   "medicamentos (com o histórico de alterações), sinais vitais, ocorrências (recusas e quem registrou "
                   "cada dose) e espaço para a consulta. "
                   "Traz só os dados registrados, sem interpretação médica.")
        anotacoes = st.text_area("Observações do paciente ou do cuidador (opcional)", key="anotacoes_pdf",
                                 max_chars=1200, placeholder="Ex.: tontura pela manhã em 3 dias; esqueceu a dose da "
                                                             "noite no fim de semana…")
        perguntas = st.text_area("Perguntas para o médico (opcional)", key="perguntas_pdf", max_chars=800,
                                 placeholder="Ex.: posso tomar a Losartana à noite?")
        nomes, responsaveis = _pessoas(repo)
        periodo = Periodo(inicio=max(inicio, perfil.iniciado_em) if perfil.iniciado_em else inicio, fim=dia, dias=n)
        st.download_button("Gerar PDF para o Médico", type="primary", width="stretch", icon=":material/picture_as_pdf:",
                           data=gerar_pdf(perfil, meds, adesao, sinais, periodo, anotacoes or "",
                                          perguntas=perguntas or "", responsaveis=responsaveis,
                                          nomes_autores=nomes, proxima=_proxima_consulta(repo),
                                          alteracoes=historico.listar(repo, desde=_inicio_dt(periodo.inicio))),
                           mime="application/pdf", file_name=f"DoseCerta_relatorio_{dia.isoformat()}.pdf", key="pdf")


def _inicio_dt(dia):
    return datetime.combine(dia, datetime.min.time(), FUSO)


def _pessoas(repo) -> tuple[dict[str, str], list[str]]:
    """Nomes de quem pode registrar (para o relatório) e quem acompanha pela conta compartilhada."""
    nomes = {repo.uid: "Paciente"}
    responsaveis = []
    try:
        for c in repo.listar_cuidadores(repo.uid):
            nome = nome_exibicao(c)
            nomes[str(c["id"])] = f"Cuidador(a): {nome}"
            responsaveis.append(f"{nome} (conta compartilhada)")
    except Exception:  # arquivo database/10_compartilhar.sql ainda não rodado
        pass
    return nomes, responsaveis


def _proxima_consulta(repo) -> Consulta | None:
    try:
        futuras = [Consulta.de_dict(c) for c in repo.listar_consultas(hoje())]
    except Exception:  # arquivo database/11_consultas.sql ainda não rodado
        return None
    return next((c for c in futuras if c.tipo != "exame"), None)


def _indicadores(adesao, ind, n: int, perfil: Perfil) -> None:
    st.subheader("Indicadores de adesão")
    if ind.periodo_incompleto and perfil.iniciado_em:
        st.caption(f"Com dados de {ind.dias_monitorados} dos últimos {n} dias: o uso do app começou em "
                   f"{perfil.iniciado_em:%d/%m}. Ontem é o último dia contado.")
    else:
        st.caption(f"Últimos {n} dias, até ontem. Calculados só com os registros feitos no app.")
    if not ind.tem_dados:
        st.write("Os indicadores aparecem a partir de amanhã, depois do seu primeiro dia completo de registros.")
        return

    quadros = "".join(
        f'<div style="display:flex;align-items:center;justify-content:space-between;gap:.8rem;'
        f'background:var(--ps);border-radius:14px;padding:.55rem .85rem;margin-bottom:.4rem">'
        f'<div><p style="margin:0;font-weight:700;color:var(--ink)">{indicadores.NOMES[k]}</p>'
        f'<p style="margin:0;font-size:.85rem;color:var(--mu);line-height:1.3">{e(indicadores.EXPLICA[k])}</p></div>'
        f'<p style="margin:0;font-size:1.9rem;font-weight:700;color:var(--ink);white-space:nowrap">'
        f'{"-" if ind.valor(k) is None else str(ind.valor(k)) + "%"}</p></div>'
        for k in ("adesao", "pontualidade", "continuidade"))
    html(f'<div class="dc">{quadros}</div>')
    extra = [f"{ind.registradas} de {ind.programadas} doses registradas",
             f"{ind.sem_registro} sem registro" if ind.sem_registro else "nenhuma sem registro",
             *([f"{ind.recusadas} {'recusada' if ind.recusadas == 1 else 'recusadas'}"] if ind.recusadas else []),
             f"maior sequência: {ind.maior_sequencia} {'dia completo' if ind.maior_sequencia == 1 else 'dias completos'}"]
    html(f'<p class="dc dc-mu" style="margin:.5rem 0 0;font-size:.9rem">{" · ".join(extra)}</p>')

    if len(ind.blocos) >= 2:
        chaves = ("adesao", "pontualidade") if ind.diario else ("adesao", "pontualidade", "continuidade")
        linhas = []
        for b in ind.blocos:
            rot = f"{b.fim:%d/%m}" if ind.diario else f"{b.inicio:%d/%m} a {b.fim:%d/%m}"
            for k in chaves:
                if getattr(b, k) is not None:
                    linhas.append({"Período": rot, "Fim": b.fim.isoformat(), "Indicador": indicadores.NOMES[k],
                                   "Valor": getattr(b, k)})
        df = pd.DataFrame(linhas)
        nomes = [indicadores.NOMES[k] for k in chaves]
        cor = alt.Color("Indicador:N", scale=alt.Scale(domain=nomes, range=[CORES_IND[k] for k in chaves]),
                        legend=None)
        x = alt.X("Fim:T", axis=alt.Axis(title=None, format="%d/%m", labelAngle=0, tickCount=4, grid=False))
        piso = max(min(min(df["Valor"]) - 10, 70) // 10 * 10, 0)       # aproxima as linhas sem cortar nenhuma
        y = alt.Y("Valor:Q", scale=alt.Scale(domain=[piso, 100]),
                  axis=alt.Axis(title=None, values=list(range(100, int(piso) - 1, -10 if piso >= 60 else -20)),
                                labelExpr="datum.value + '%'", gridColor="#E6ECEF"))
        dica = [alt.Tooltip("Período:N"), alt.Tooltip("Indicador:N"), alt.Tooltip("Valor:Q", format=".0f", title="%")]
        base = alt.Chart(df).encode(x=x, y=y, color=cor)
        ref = alt.Chart(pd.DataFrame({"Valor": [indicadores.REFERENCIA]})).mark_rule(
            strokeDash=[4, 3], color="#8A99A1", strokeWidth=1).encode(y=y)
        grafico = (ref + base.mark_line(strokeWidth=2) +
                   base.mark_point(filled=True, size=70, stroke="white", strokeWidth=1.5, opacity=1, clip=False).encode(tooltip=dica)
                   ).properties(height=190)
        html(f'<p class="dc" style="margin:.8rem 0 0"><b>Evolução {"por dia" if ind.diario else "por semana"}</b></p>')
        st.altair_chart(grafico, width="stretch")
        html('<div class="dc dc-legenda">' + "".join(
            f'<span><i style="background:{CORES_IND[k]};border-radius:50%"></i>{indicadores.NOMES[k]}</span>' for k in chaves)
             + '</div>')
        st.caption("Linha tracejada: referência usual de 80% para adesão." +
                   (" A continuidade aparece no gráfico nos períodos de 30 e 90 dias." if ind.diario else ""))
        with st.expander("Ver os números"):
            tabela = df.pivot_table(index=["Fim", "Período"], columns="Indicador", values="Valor").reset_index()
            tabela = tabela.drop(columns="Fim")[["Período"] + [x for x in nomes if x in tabela.columns]]
            st.dataframe(tabela, hide_index=True, width="stretch",
                         column_config={x: st.column_config.NumberColumn(format="%d%%") for x in nomes})

    if len(adesao.por_remedio) > 1 or adesao.esquecidas or adesao.recusadas:
        st.markdown("**Por remédio**")
        for r in adesao.por_remedio:
            pct = r.percentual or 0
            obs = []
            if r.esquecidas:
                obs.append(f"{r.esquecidas} sem registro")
            if r.recusadas:
                obs.append(f"{r.recusadas} {'recusada' if r.recusadas == 1 else 'recusadas'}")
            if r.atrasadas:
                obs.append(f"{r.atrasadas} com atraso")
            html(f'<div class="dc dc-row" style="gap:.6rem;margin:.15rem 0"><span><b>{e(r.med.nome_completo)}</b>'
                 f'<br><span class="dc-mu" style="font-size:.85rem">{" · ".join(obs) or "Todas registradas"}</span></span>'
                 f'{chip(f"{pct}%", "ok" if pct >= 80 else "bad")}</div>')
