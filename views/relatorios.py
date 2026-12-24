"""Tela Relatórios: adesão, sinais vitais e PDF para o médico."""
from __future__ import annotations

from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from core.config import FUSO, DIAS_RELATORIO, META_FREQUENCIA, META_GLICEMIA, META_PRESSAO
from core.modelos import Consulta, Medicamento, Perfil, SinalVital
from core.tempo import agora, hoje, para_datetime, quando
from services import historico, indicadores, injecoes, seguranca, sintomas
from services import autorizador as az
from services.autorizador import AcessoNegado
from services.adesao import autores_das_doses, calcular
from services.compartilhar import nome_exibicao
from services.agenda import carregar_recusas, mapa_tomadas
from services.relatorio_pdf import Periodo, gerar_pdf
from ui import graficos
from ui import estados as est
from ui.componentes import (e, empty_state, grade, html, largura_ampla, metric_card, metric_grid, secao, status_badge,
                            titulo_tela)
from ui.tokens import cor
from ui.dialogos import registrar_aplicacao, registrar_sintoma
from views import consultas
from views import registros as registros_view


def _excluir(repo, sinal_id: str) -> None:
    repo.excluir_sinal(sinal_id)
    st.session_state["_aviso"] = "Registro excluído"


def _excluir_aplicacao(repo, aplicacao_id: str) -> None:
    repo.excluir_aplicacao(aplicacao_id)
    st.session_state["_aviso"] = "Aplicação excluída"


def _excluir_sintoma(repo, sintoma_id: str) -> None:
    repo.excluir_sintoma(sintoma_id)
    st.session_state["_aviso"] = "Sintoma excluído"


PERIODOS = {"7 dias": 7, "30 dias": 30, "90 dias": 90}
MEDIDAS = {"Pressão": "pressao", "Glicemia": "glicemia", "Batimentos": "frequencia", "Peso": "peso"}


def _chip_ref(s: SinalVital) -> str:
    if s.na_meta is None:
        return ""
    return status_badge("Na referência", "ok") if s.na_meta else status_badge("Fora da referência", "bad")
# Cores das séries: tokens --dc-chart-* (conferidos para daltonismo; mais escuros no Alto contraste).
# Os nomes também aparecem na legenda e na tabela "Ver os números", então a cor nunca é a única pista.
_CONTRASTE = False


def _c(nome: str) -> str:
    return cor(nome, _CONTRASTE)


def _cores_ind() -> dict[str, str]:
    return {"adesao": _c("chart-1"), "pontualidade": _c("chart-2"), "continuidade": _c("chart-3")}


def render(repo, perfil: Perfil) -> None:
    largura_ampla()
    titulo_tela("Dados e relatórios", "Adesão, sinais vitais, sintomas, injeções e relatório para o médico")
    try:  # relatórios e PDF seguem a permissão (conferida no servidor e registrada na auditoria)
        if hasattr(repo, "exigir"):
            repo.exigir(az.VISUALIZAR_RELATORIOS, "ver_relatorios")
    except AcessoNegado as negado:
        st.session_state.pop("_aviso_erro", None)   # já mostrado aqui
        st.session_state.pop("_negado", None)
        st.info(str(negado), icon=":material/lock:")
        return
    global _CONTRASTE
    _CONTRASTE = perfil.paleta == "contraste"
    graficos.ativar(_CONTRASTE)           # tema dos gráficos (fonte, eixos, grade) com as cores do app
    dia = hoje()
    escolha = st.segmented_control("Período", list(PERIODOS), default=f"{DIAS_RELATORIO} dias", key="periodo_rel",
                                   width="stretch", label_visibility="collapsed") or f"{DIAS_RELATORIO} dias"
    n = PERIODOS[escolha]
    inicio = dia - timedelta(days=n)
    meds = [Medicamento.de_dict(m) for m in repo.medicamentos_desde(inicio)]
    linhas = repo.doses_no_periodo(inicio - timedelta(days=1), dia)     # o dia antes: contexto dos sintomas
    recusas = carregar_recusas(repo, inicio - timedelta(days=1), dia)
    adesao = calcular(meds, mapa_tomadas(linhas), dia, perfil.iniciado_em, n_dias=n, autores=autores_das_doses(linhas),
                      recusas=recusas)
    ind = indicadores.calcular(adesao, n)
    sinais = [SinalVital.de_dict(s) for s in repo.listar_sinais(agora() - timedelta(days=n + 1))]

    aba = st.segmented_control("Ver", ["Visão geral", "Painel de inteligência"], default="Visão geral",
                               key="aba_rel", width="stretch", label_visibility="collapsed") or "Visão geral"
    if aba == "Painel de inteligência":
        _painel(repo, perfil, meds, adesao, ind, sinais, n, inicio, dia)
        return

    consultas.cartao(repo)

    # computador: adesão, sintomas e injeções à esquerda; medidas, quem registrou e PDF à direita
    with grade("relatorios"):
        col_esq, col_dir = st.columns([3, 2], gap="medium")
    with col_esq, st.container(key="card_adesao"):
        _indicadores(adesao, ind, n, perfil)

    with col_dir, st.container(key="card_vitais"):
        secao("Registrar hoje")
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

        html('<p class="dc rel-sub">Histórico recente</p>')
        if not sinais:
            empty_state("Nenhuma medida registrada", "Registre pressão, glicemia, batimentos ou peso acima.", "atividade")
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

    nomes, responsaveis = _pessoas(repo)
    lista_sintomas = sintomas.listar(repo, _inicio_dt(inicio))
    if lista_sintomas:
        sintomas.com_contexto(lista_sintomas, meds, mapa_tomadas(linhas), recusas)
    with col_esq, st.container(key="card_sintomas"):
        _diario(repo, lista_sintomas, linhas, meds, nomes, n)

    injetaveis = [m for m in meds if m.injetavel]
    aplicacoes = injecoes.listar(repo, min(_inicio_dt(inicio), agora() - timedelta(days=100))) if injetaveis else []
    if injetaveis:
        with col_esq, st.container(key="card_injecoes"):
            _injecoes(repo, injetaveis, aplicacoes, nomes)

    with col_dir, st.container(key="card_quem_registrou"):
        secao("Quem registrou")
        with st.expander(f"Registros dos últimos {registros_view.DIAS} dias, com o autor"):
            registros_view.mostrar(repo)

    with col_dir, st.container(key="card_pdf"):
        secao("Relatório para o médico")
        st.caption(f"PDF dos últimos {n} dias, em 7 partes: identificação, resumo e indicadores de adesão, "
                   "medicamentos (com o histórico de alterações e os pontos para conferência), sinais vitais, diário de sintomas (ao lado das "
                   "doses), ocorrências (doses marcadas como não tomadas e quem registrou cada dose) e espaço para a consulta. "
                   "Traz só os dados registrados, sem interpretação médica.")
        anotacoes = st.text_area("Observações do paciente ou do cuidador (opcional)", key="anotacoes_pdf",
                                 max_chars=1200, placeholder="Ex.: tontura pela manhã em 3 dias; esqueceu a dose da "
                                                             "noite no fim de semana…")
        perguntas = st.text_area("Perguntas para o médico (opcional)", key="perguntas_pdf", max_chars=800,
                                 placeholder="Ex.: posso tomar a Losartana à noite?")
        periodo = Periodo(inicio=max(inicio, perfil.iniciado_em) if perfil.iniciado_em else inicio, fim=dia, dias=n)
        st.download_button("Gerar PDF para o Médico", type="primary", width="stretch", icon=":material/picture_as_pdf:",
                           data=gerar_pdf(perfil, meds, adesao, sinais, periodo, anotacoes or "",
                                          perguntas=perguntas or "", responsaveis=responsaveis,
                                          nomes_autores=nomes, proxima=_proxima_consulta(repo),
                                          alteracoes=historico.listar(repo, desde=_inicio_dt(periodo.inicio)),
                                          sintomas=lista_sintomas or [],
                                          aplicacoes=[a for a in (aplicacoes or []) if a.aplicado_em >= _inicio_dt(inicio)],
                                          conferencia=_conferencia(repo, perfil)),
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


def _conferencia(repo, perfil: Perfil):
    """Pontos do verificador de segurança (remédios em uso) para o PDF. Sem o arquivo 20, fica de fora."""
    try:
        ativos = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
        return seguranca.carregar(repo, ativos, perfil.alergias) if ativos else None
    except Exception:
        return None


def _proxima_consulta(repo) -> Consulta | None:
    try:
        futuras = [Consulta.de_dict(c) for c in repo.listar_consultas(hoje())]
    except Exception:  # arquivo database/11_consultas.sql ainda não rodado
        return None
    return next((c for c in futuras if c.tipo in ("consulta", "retorno")), None)


def _indicadores(adesao, ind, n: int, perfil: Perfil) -> None:
    secao("Indicadores de adesão")
    if ind.periodo_incompleto and perfil.iniciado_em:
        st.caption(f"Com dados de {ind.dias_monitorados} dos últimos {n} dias: o uso do app começou em "
                   f"{perfil.iniciado_em:%d/%m}. Ontem é o último dia contado.")
    else:
        st.caption(f"Últimos {n} dias, até ontem. Calculados só com os registros feitos no app.")
    if not ind.tem_dados:
        st.write("Os indicadores aparecem a partir de amanhã, depois do seu primeiro dia completo de registros.")
        return

    icones = {"adesao": "ok_circulo", "pontualidade": "relogio", "continuidade": "calendario"}
    metric_grid([metric_card(indicadores.NOMES[k], "-" if ind.valor(k) is None else f"{ind.valor(k)}%", icones[k],
                             dica=indicadores.EXPLICA[k]) for k in ("adesao", "pontualidade", "continuidade")])
    extra = [f"{ind.registradas} de {ind.programadas} doses registradas",
             f"{ind.sem_registro} sem registro" if ind.sem_registro else "nenhuma sem registro",
             *([f"{ind.recusadas} {'marcada como não tomada' if ind.recusadas == 1 else 'marcadas como não tomadas'}"] if ind.recusadas else []),
             f"maior sequência: {ind.maior_sequencia} {'dia completo' if ind.maior_sequencia == 1 else 'dias completos'}"]
    html(f'<p class="dc rel-extra">{e(" · ".join(extra))}</p>')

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
        cor = alt.Color("Indicador:N", scale=alt.Scale(domain=nomes, range=[_cores_ind()[k] for k in chaves]),
                        legend=None)
        x = alt.X("Fim:T", axis=alt.Axis(title=None, format="%d/%m", labelAngle=0, tickCount=4, grid=False))
        piso = max(min(min(df["Valor"]) - 10, 70) // 10 * 10, 0)       # aproxima as linhas sem cortar nenhuma
        y = alt.Y("Valor:Q", scale=alt.Scale(domain=[piso, 100]),
                  axis=alt.Axis(title=None, values=list(range(100, int(piso) - 1, -10 if piso >= 60 else -20)),
                                labelExpr="datum.value + '%'", gridColor=_c("chart-grid")))
        dica = [alt.Tooltip("Período:N"), alt.Tooltip("Indicador:N"), alt.Tooltip("Valor:Q", format=".0f", title="%")]
        base = alt.Chart(df).encode(x=x, y=y, color=cor)
        ref = alt.Chart(pd.DataFrame({"Valor": [indicadores.REFERENCIA]})).mark_rule(
            strokeDash=[4, 3], color=_c("muted"), strokeWidth=1).encode(y=y)
        grafico = (ref + base.mark_line(strokeWidth=2) +
                   base.mark_point(filled=True, size=70, stroke="white", strokeWidth=1.5, opacity=1, clip=False).encode(tooltip=dica)
                   ).properties(height=190)
        html(f'<p class="dc rel-sub">Evolução {"por dia" if ind.diario else "por semana"}</p>')
        st.altair_chart(grafico, width="stretch", theme=None)
        html('<div class="dc dc-legenda">' + "".join(
            f'<span><i style="background:{_cores_ind()[k]};border-radius:50%"></i>{indicadores.NOMES[k]}</span>' for k in chaves)
             + '</div>')
        st.caption("Linha tracejada: referência usual de 80% para adesão." +
                   (" A continuidade aparece no gráfico nos períodos de 30 e 90 dias." if ind.diario else ""))
        with st.expander("Ver os números"):
            tabela = df.pivot_table(index=["Fim", "Período"], columns="Indicador", values="Valor").reset_index()
            tabela = tabela.drop(columns="Fim")[["Período"] + [x for x in nomes if x in tabela.columns]]
            st.dataframe(tabela, hide_index=True, width="stretch",
                         column_config={x: st.column_config.NumberColumn(format="%d%%") for x in nomes})

    if len(adesao.por_remedio) > 1 or adesao.esquecidas or adesao.recusadas:
        html('<p class="dc rel-sub">Por remédio</p>')
        for r in adesao.por_remedio:
            pct = r.percentual or 0
            obs = []
            if r.esquecidas:
                obs.append(f"{r.esquecidas} sem registro")
            if r.recusadas:
                obs.append(f"{r.recusadas} {'marcada como não tomada' if r.recusadas == 1 else 'marcadas como não tomadas'}")
            if r.atrasadas:
                obs.append(f"{r.atrasadas} com atraso")
            html(f'<div class="dc dc-row" style="gap:.6rem;margin:.15rem 0"><span><b>{e(r.med.nome_completo)}</b>'
                 f'<br><span class="dc-mu" style="font-size:.85rem">{" · ".join(obs) or "Todas registradas"}</span></span>'
                 f'{status_badge(f"{pct}%", "ok" if pct >= 80 else "bad")}</div>')


# ---------------------------------------------------------------- painel de inteligência
def _cores_horario() -> dict[str, str]:
    return {"Com atraso": _c("chart-1"), "Sem registro": _c("chart-2")}


def _painel(repo, perfil: Perfil, meds, adesao, ind, sinais, n: int, inicio, dia) -> None:
    regs = adesao.registros
    with st.container(key="card_painel_ind"):
        _indicadores(adesao, ind, n, perfil)
    if not ind.tem_dados:
        return

    with st.container(key="card_painel_meds"):
        secao("Comparação entre medicamentos")
        st.caption("Adesão de cada remédio no período (doses registradas ÷ programadas). Registrar não confirma que o "
                   "remédio foi tomado.")
        lista = indicadores.por_medicamento(regs)
        df = pd.DataFrame([{"Remédio": m.nome, "Adesão": m.adesao or 0, "Rótulo": f"{m.adesao or 0}%",
                            "Doses": f"{m.registradas} de {m.programadas}"} for m in lista])
        x = alt.X("Adesão:Q", scale=alt.Scale(domain=[0, 115], nice=False),
                  axis=alt.Axis(title=None, values=[0, 20, 40, 60, 80, 100], labelExpr="datum.value + '%'",
                                gridColor=_c("chart-grid")))
        y = alt.Y("Remédio:N", sort=None, axis=alt.Axis(title=None, labelLimit=150, ticks=False, domain=False))
        dica = [alt.Tooltip("Remédio:N"), alt.Tooltip("Adesão:Q", format=".0f", title="Adesão (%)"),
                alt.Tooltip("Doses:N", title="Registradas")]
        barras = alt.Chart(df).mark_bar(color=_cores_ind()["adesao"], cornerRadiusEnd=4, height=18).encode(
            x=x, y=y, tooltip=dica)
        rotulos = alt.Chart(df).mark_text(align="left", dx=5, color=_c("ink"), fontWeight="bold").encode(
            x=x, y=y, text="Rótulo:N")
        ref = alt.Chart(pd.DataFrame({"Adesão": [indicadores.REFERENCIA]})).mark_rule(
            strokeDash=[4, 3], color=_c("ink"), strokeWidth=1.5).encode(x=x)
        st.altair_chart((barras + ref + rotulos).configure_view(stroke=None).properties(height=max(90, 34 * len(lista))), width="stretch", theme=None)
        st.caption("Linha tracejada: referência usual de 80%.")
        tabela = pd.DataFrame([{"Remédio": m.nome, "Adesão": m.adesao, "Pontualidade": m.pontualidade,
                                "Com atraso": m.atrasadas, "Marcadas como não tomadas": m.recusadas, "Sem registro": m.sem_registro}
                               for m in lista])
        st.dataframe(tabela, hide_index=True, width="stretch",
                     column_config={"Adesão": st.column_config.NumberColumn(format="%d%%"),
                                    "Pontualidade": st.column_config.NumberColumn(format="%d%%")})

    with st.container(key="card_painel_horarios"):
        secao("Horários com mais atrasos e faltas")
        horarios = indicadores.por_horario(regs)
        if not horarios:
            st.write("Nenhum atraso nem dose sem registro no período.")
        else:
            st.caption("Com atraso: registrada mais de 1 hora depois do horário. Sem registro: ninguém registrou a dose "
                       "nem avisou que ela não seria tomada.")
            linhas = [{"Horário": h.horario, "Tipo": tipo, "Doses": q, "Ordem": i}
                      for h in horarios for i, (tipo, q) in enumerate((("Com atraso", h.atrasadas),
                                                                        ("Sem registro", h.sem_registro))) if q]
            df = pd.DataFrame(linhas)
            maior = max(h.problemas for h in horarios)
            grafico = alt.Chart(df).mark_bar(height=18, stroke="white", strokeWidth=2).encode(
                x=alt.X("Doses:Q", stack="zero", scale=alt.Scale(domain=[0, maior]),
                        axis=alt.Axis(title=None, tickMinStep=1, format="d", gridColor=_c("chart-grid"))),
                y=alt.Y("Horário:N", sort=[h.horario for h in horarios],
                        axis=alt.Axis(title=None, ticks=False, domain=False)),
                color=alt.Color("Tipo:N", scale=alt.Scale(domain=list(_cores_horario()), range=list(_cores_horario().values())),
                                legend=None),
                order=alt.Order("Ordem:Q"),
                tooltip=[alt.Tooltip("Horário:N"), alt.Tooltip("Tipo:N"), alt.Tooltip("Doses:Q")],
            ).properties(height=max(80, 32 * len(horarios)))
            st.altair_chart(grafico, width="stretch", theme=None)
            html('<div class="dc dc-legenda">' + "".join(
                f'<span><i style="background:{c}"></i>{t}</span>' for t, c in _cores_horario().items()) + '</div>')
            with st.expander("Ver os números"):
                st.dataframe(pd.DataFrame([{"Horário": h.horario, "Programadas": h.programadas,
                                            "Com atraso": h.atrasadas, "Sem registro": h.sem_registro}
                                           for h in horarios]), hide_index=True, width="stretch")

    with st.container(key="card_painel_faltas"):
        secao("Doses não registradas")
        dias = indicadores.nao_registradas_por_dia(regs)
        if not dias:
            st.write("Todas as doses do período tiveram registro.")
        else:
            st.caption("Por dia, do mais recente. As doses marcadas como não tomadas (com motivo) aparecem à parte.")

            def mostrar(lista):
                for d, sem, rec in lista:
                    itens = "".join(f'<li>{r.horario} · {e(r.med.nome_completo)}</li>'
                                    for r in sorted(sem, key=lambda r: r.horario))
                    itens += "".join(f'<li>{r.horario} · {e(r.med.nome_completo)} {status_badge(f"{est.NAO_TOMADA}: {r.recusa}", "mu")}</li>'
                                     for r in sorted(rec, key=lambda r: r.horario))
                    html(f'<div class="dc" style="margin:.35rem 0"><b>{d:%d/%m} ({SEMANA[d.weekday()]})</b>'
                         f'<ul style="margin:.15rem 0 0;padding-left:1.2rem">{itens}</ul></div>')

            mostrar(dias[:5])
            if len(dias) > 5:
                with st.expander(f"Ver mais {len(dias) - 5} dias"):
                    mostrar(dias[5:])

    nomes, _ = _pessoas(repo)
    with st.container(key="card_painel_autores"):
        secao("Paciente e cuidadores")
        autores = indicadores.por_autor(regs, sinais, nomes)
        if not autores:
            st.write("Nenhum registro no período.")
        else:
            st.caption("Quem fez os registros no período. Pontualidade = doses marcadas por essa pessoa "
                       "até 1 hora antes ou depois do horário.")
            st.dataframe(pd.DataFrame([{"Quem registrou": a.quem, "Doses registradas": a.doses,
                                        "Pontualidade": a.pontualidade, "Marcadas como não tomadas": a.recusas, "Medidas": a.medidas}
                                       for a in autores]),
                         hide_index=True, width="stretch",
                         column_config={"Pontualidade": st.column_config.NumberColumn(format="%d%%")})
            if any(a.quem == "Sem informação" for a in autores):
                st.caption("Sem informação: registros feitos antes de o app guardar quem registrou.")

    with st.container(key="card_painel_pdf"):
        secao("Exportar o painel")
        st.caption(f"PDF só com os indicadores dos últimos {n} dias: evolução, comparação entre medicamentos, "
                   "horários, doses não registradas e registros do paciente e dos cuidadores. "
                   "Traz só os dados registrados, sem interpretação médica.")
        _, responsaveis = _pessoas(repo)
        periodo = Periodo(inicio=max(inicio, perfil.iniciado_em) if perfil.iniciado_em else inicio, fim=dia, dias=n)
        st.download_button("Baixar PDF dos indicadores", type="primary", width="stretch",
                           icon=":material/insights:",
                           data=gerar_pdf(perfil, meds, adesao, sinais, periodo, responsaveis=responsaveis,
                                          nomes_autores=nomes, modo="painel"),
                           mime="application/pdf", file_name=f"DoseCerta_painel_{dia.isoformat()}.pdf",
                           key="pdf_painel")


SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


# ---------------------------------------------------------------- diário de sintomas


def _diario(repo, lista, linhas, meds, nomes, n: int) -> None:
    secao("Diário de sintomas")
    st.caption("Tontura, náusea, dor de cabeça… Anote o que sentiu, com a intensidade de 0 a 10.")
    if st.button("Registrar sintoma", icon=":material/add:", width="stretch", key="sintoma_novo"):
        registrar_sintoma(repo)
    if lista is None:
        st.caption("Ainda não configurado: rode o arquivo database/17_sintomas.sql no Supabase.")
        return
    if not lista:
        st.caption(f"Nenhum sintoma registrado nos últimos {n} dias.")
        return

    html('<div class="dc" style="display:flex;flex-wrap:wrap;gap:.4rem;margin:.3rem 0">' + "".join(
        status_badge(f"{r.sintoma} · {r.vezes}x · média {str(r.media).replace('.', ',')}") for r in sintomas.resumo(lista))
         + '</div>')

    # Linha do tempo: sintomas e doses registradas, lado a lado
    nomes_med = {m.id: m.nome_completo for m in meds}
    pontos = [{"Linha": s.sintoma.strip().capitalize(), "Quando": s.inicio.isoformat(), "Intensidade": s.intensidade,
               "Detalhe": f"Intensidade {s.intensidade}/10 · {s.nome_duracao}"} for s in lista]
    doses = []
    for l in linhas:
        nome = nomes_med.get(str(l["medicamento_id"]))
        if nome:
            doses.append({"Linha": nome, "Quando": l["tomado_em"],
                          "Detalhe": f"Programada {l['horario']} · registrada {quando(para_datetime(l['tomado_em']))}"})
    ordem = list(dict.fromkeys(p["Linha"] for p in sorted(pontos, key=lambda p: p["Linha"]))) + sorted(set(nomes_med.values()))
    y = alt.Y("Linha:N", sort=ordem, scale=alt.Scale(domain=ordem),
              axis=alt.Axis(title=None, labelLimit=130, ticks=False, domain=False, grid=True, gridColor=_c("chart-grid")))
    x = alt.X("Quando:T", axis=alt.Axis(title=None, format="%d/%m", labelAngle=0, tickCount=5, grid=False))
    dica = [alt.Tooltip("Linha:N", title="O quê"), alt.Tooltip("Quando:T", format="%d/%m %H:%M", title="Quando"),
            alt.Tooltip("Detalhe:N", title="Detalhe")]
    camadas = []
    if doses:
        camadas.append(alt.Chart(pd.DataFrame(doses)).mark_tick(color=_c("chart-1"), thickness=2, size=14, opacity=.85)
                       .encode(x=x, y=y, tooltip=dica))
    camadas.append(alt.Chart(pd.DataFrame(pontos)).mark_circle(color=_c("chart-2"), opacity=.95, stroke="white", strokeWidth=1.5)
                   .encode(x=x, y=y, size=alt.Size("Intensidade:Q", scale=alt.Scale(domain=[0, 10], range=[40, 420]),
                                                  legend=None), tooltip=dica))
    html('<p class="dc rel-sub">Sintomas e medicamentos no período</p>')
    st.altair_chart(alt.layer(*camadas).properties(height=34 * len(ordem) + 30).configure_view(stroke=None),
                    width="stretch", theme=None)
    html(f'<div class="dc dc-legenda"><span><i style="background:{_c("chart-2")};border-radius:50%"></i>'
         f'Sintoma (maior = mais intenso)</span><span><i style="background:{_c("chart-1")};width:3px;border-radius:1px">'
         f'</i>Dose registrada</span></div>')
    st.caption(sintomas.AVISO)

    st.markdown("**Registros**")
    for i, s in enumerate(lista):
        if i == 6:
            st.caption(f"Mais {len(lista) - 6} registros no relatório em PDF.")
            break
        c1, c2 = st.columns([5, 1], vertical_alignment="top")
        meds_txt = ", ".join(s.medicamentos) or "nenhum informado"
        c1.markdown(
            f'<div class="dc"><p style="margin:0"><b style="font-size:1.1rem">{e(s.sintoma)}</b> '
            f'{status_badge(f"{s.intensidade}/10", "bad" if s.intensidade >= 7 else "wa" if s.intensidade >= 4 else "")}</p>'
            f'<p class="dc-mu" style="margin:0;font-size:.9rem">{quando(s.inicio)} · duração: {e(s.nome_duracao.lower())}'
            f' · {e(indicadores.rotulo_autor(s.registrado_por, s.registrado_via, nomes))}</p>'
            f'<p style="margin:.2rem 0 0;font-size:.9rem">Remédios em uso: {e(meds_txt)}</p>'
            + (f'<p class="dc-mu" style="margin:.2rem 0 0;font-size:.9rem">{e(s.observacao)}</p>' if s.observacao else "")
            + '</div>', unsafe_allow_html=True)
        c2.button("", icon=":material/delete:", key=f"delsin_{s.id}", help="Excluir sintoma",
                  on_click=_excluir_sintoma, args=(repo, s.id))
        with st.expander(f"Doses nas {sintomas.HORAS_CONTEXTO} horas antes ({len(s.contexto)})"):
            if not s.contexto:
                st.caption("Nenhuma dose programada nesse intervalo.")
            else:
                html('<div class="dc" style="font-size:.9rem;line-height:1.45">' +
                     "".join(f"<div>{e(c.texto)}</div>" for c in s.contexto) + "</div>")


# ---------------------------------------------------------------- injeções
def _injecoes(repo, meds, aplicacoes, nomes) -> None:
    secao("Injeções e locais de aplicação")
    if aplicacoes is None:
        st.caption("Ainda não configurado: rode o arquivo database/19_injecoes.sql no Supabase.")
        return
    agora_ = agora()
    for m in meds:
        regras = (f"Rodízio cadastrado: intervalo mínimo de {m.rotacao_dias} dias para repetir o mesmo local e lado."
                  if m.rotacao_dias else "Sem rodízio cadastrado no protocolo.")
        html(f'<p class="dc" style="margin:.6rem 0 0"><b style="font-size:1.1rem">{e(m.nome_completo)}</b><br>'
             f'<span class="dc-mu" style="font-size:.9rem">{e(regras)}</span></p>')
        sitios = injecoes.mapa(m, aplicacoes)
        locais = list(dict.fromkeys(x.local for x in sitios))
        linhas = ""
        for loc in locais:
            celulas = ""
            for lado in ("esquerdo", "direito"):
                x = next((y for y in sitios if y.local == loc and y.lado == lado), None)
                dias = x.dias(agora_) if x else None
                txt = "nunca" if dias is None else "hoje" if dias == 0 else "ontem" if dias == 1 else f"há {dias} dias"
                perto = m.rotacao_dias is not None and dias is not None and dias < m.rotacao_dias
                celulas += f'<td class="{"perto" if perto else ""}">{"⏳ " if perto else ""}{txt}</td>'
            linhas += f"<tr><th>{e(loc)}</th>{celulas}</tr>"
        html(f'<table class="dc apl-mapa"><tr><td></td><th>Esquerdo</th><th>Direito</th></tr>{linhas}</table>')
        if m.rotacao_dias:
            st.caption(f"⏳ = usado há menos de {m.rotacao_dias} dias (intervalo cadastrado).")
            if s := injecoes.usado_ha_mais_tempo(m, aplicacoes):
                st.caption(f"Local cadastrado usado há mais tempo: {s.onde}.")
        if st.button("Registrar aplicação fora do horário", icon=":material/vaccines:", width="stretch",
                     key=f"apl_avulsa_{m.id}"):
            registrar_aplicacao(repo, m)
        lista = injecoes.do_remedio(aplicacoes, m.id)
        repetidas = {a.id for a, _ in injecoes.repeticoes(m, aplicacoes)}
        if lista:
            with st.expander(f"Histórico de aplicações ({len(lista)})"):
                for a in lista[:15]:
                    c1, c2 = st.columns([5, 1], vertical_alignment="center")
                    marca = status_badge("Antes do intervalo", "wa") if a.id in repetidas else ""
                    c1.markdown(f'<div class="dc"><b>{a.aplicado_em:%d/%m %H:%M}</b> · {e(a.onde)} {marca}<br>'
                                f'<span class="dc-mu" style="font-size:.88rem">'
                                f'{e(indicadores.rotulo_autor(a.registrado_por, a.registrado_via, nomes))}'
                                f'{" · " + e(a.observacao) if a.observacao else ""}</span></div>',
                                unsafe_allow_html=True)
                    c2.button("", icon=":material/delete:", key=f"delapl_{a.id}", help="Excluir aplicação",
                              on_click=_excluir_aplicacao, args=(repo, a.id))
                if len(lista) > 15:
                    st.caption(f"Mais {len(lista) - 15} no relatório em PDF.")
    st.caption(injecoes.AVISO)
