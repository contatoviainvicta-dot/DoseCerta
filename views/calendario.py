"""Tela Calendário do tratamento: doses, consultas, exames, vacinas, reposição e medições por dia."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import streamlit as st

from core.config import FUSO
from core.modelos import DIAS_SEMANA, Consulta, Medicamento, Perfil, SinalVital
from core.tempo import agora, hoje
from services import calendario, injecoes, sintomas
from services.agenda import carregar_recusas, mapa_tomadas
from ui.componentes import chip, e, html, titulo_tela
from ui.dialogos import nova_consulta

CABECALHO = ["D", "S", "T", "Q", "Q", "S", "S"]


def _mudar_mes(delta: int) -> None:
    mes = st.session_state.get("cal_mes") or hoje().replace(day=1)
    ano, m = divmod(mes.month - 1 + delta, 12)
    st.session_state["cal_mes"] = date(mes.year + ano, m + 1, 1)


def _ir_hoje() -> None:
    st.session_state["cal_mes"] = hoje().replace(day=1)
    st.session_state["cal_dia"] = hoje()


def _escolher(d: date) -> None:
    st.session_state["cal_dia"] = d
    if d.replace(day=1) != st.session_state.get("cal_mes"):
        st.session_state["cal_mes"] = d.replace(day=1)


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Agenda", "Remédios, consultas, exames, vacinas e medições de cada dia")
    dia_hoje = hoje()
    mes = st.session_state.setdefault("cal_mes", dia_hoje.replace(day=1))
    escolhido = st.session_state.setdefault("cal_dia", dia_hoje)
    semanas = calendario.grade(mes.year, mes.month)
    ini, fim = semanas[0][0], semanas[-1][-1]

    meds = [Medicamento.de_dict(m) for m in repo.medicamentos_desde(ini)]
    ativos = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    linhas = repo.doses_no_periodo(ini, fim)
    try:
        consultas = [Consulta.de_dict(c) for c in repo.listar_consultas(ini) if str(c["data"])[:10] <= fim.isoformat()]
    except Exception:  # arquivo database/11_consultas.sql ainda não rodado
        consultas = []
    sinais = [SinalVital.de_dict(s) for s in repo.listar_sinais(datetime.combine(ini, datetime.min.time(), FUSO))]
    dias = calendario.montar(meds, ativos, mapa_tomadas(linhas), carregar_recusas(repo, ini, fim), consultas, sinais,
                             ini, fim, dia_hoje, agora(),
                             sintomas.listar(repo, datetime.combine(ini, datetime.min.time(), FUSO)) or [])

    with st.container(key="card_calendario"):
        with st.container(key="cal_topo", horizontal=True, vertical_alignment="center"):
            st.button("", icon=":material/chevron_left:", key="cal_ant", help="Mês anterior", on_click=_mudar_mes,
                      args=(-1,))
            html(f'<p class="dc cal-mes">{calendario.titulo_mes(mes.year, mes.month)}</p>')
            st.button("", icon=":material/chevron_right:", key="cal_prox", help="Próximo mês", on_click=_mudar_mes,
                      args=(1,))
        html('<div class="dc cal-cab">' + "".join(f"<span>{d}</span>" for d in CABECALHO) + "</div>")
        for semana in semanas:
            with st.container(key=f"cal_sem_{semana[0].isoformat()}", horizontal=True, gap=None):
                for d in semana:
                    info = dias[d]
                    estado = ("sel" if d == escolhido else "hoje" if d == dia_hoje else
                              info.situacao(dia_hoje, perfil.iniciado_em) or "x")
                    fora = "f" if d.month != mes.month else "m"
                    icones = "".join(info.icones[:2]) + ("+" if len(info.icones) > 2 else "")
                    st.button(f"{d.day}\n\n{icones or '·'}", key=f"cald_{estado}_{fora}_{d.isoformat()}",
                              on_click=_escolher, args=(d,))
        if escolhido != dia_hoje or mes != dia_hoje.replace(day=1):
            st.button("Voltar para hoje", icon=":material/today:", type="tertiary", width="stretch", key="cal_hoje",
                      on_click=_ir_hoje)
        with st.expander("O que significa cada símbolo"):
            html('<div class="dc" style="font-size:.92rem;line-height:1.7">' +
                 "".join(f"<div>{i} {e(t)}</div>" for i, t in calendario.LEGENDA) +
                 '<div><span class="cal-amostra ok"></span> Dia que passou com todas as doses registradas</div>'
                 '<div><span class="cal-amostra falta"></span> Dia que passou com dose sem registro</div></div>')

    info = dias.get(escolhido)
    if info is None:          # dia escolhido fora da grade (mudou de mês): mostra o 1º dia do mês
        info = dias[mes]
    apl = []
    if any(m.injetavel for m in meds):
        apl = [a for a in (injecoes.listar(repo, datetime.combine(ini, datetime.min.time(), FUSO)) or [])
               if a.data == info.data]
    with st.container(key="card_cal_dia"):
        _detalhe(repo, info, dia_hoje, apl, {m.id: m.nome_completo for m in meds})

    with st.container(key="card_cal_trat"):
        _tratamentos(meds, dia_hoje)


def _detalhe(repo, info: calendario.DiaCalendario, dia_hoje: date, aplicacoes: list | None = None,
             nomes_med: dict | None = None) -> None:
    locais = {(a.medicamento_id, a.horario): a.onde for a in aplicacoes or [] if a.horario}
    d = info.data
    rotulo = "Hoje" if d == dia_hoje else "Amanhã" if d == dia_hoje + timedelta(days=1) else \
        "Ontem" if d == dia_hoje - timedelta(days=1) else ""
    st.subheader(calendario.titulo_dia(d))
    if rotulo:
        st.caption(rotulo)

    if info.compromissos:
        st.markdown("**Compromissos**")
        for c in info.compromissos:
            extra = " · ".join(x for x in (c.local, c.observacao) if x)
            html(f'<div class="dc cal-item">{calendario.ICONES.get(c.tipo, "🩺")} <div><b>{e(c.nome_tipo)}'
                 f'{" às " + c.hora if c.hora else ""}</b> · {e(c.titulo)}'
                 + (f'<br><span class="dc-mu">{e(extra)}</span>' if extra else "") + "</div></div>")

    if info.doses:
        st.markdown(f"**Remédios ({len(info.doses)} {'dose' if len(info.doses) == 1 else 'doses'})**")
        for x in info.doses:
            if x.tomada:
                situacao = chip(f"Registrada às {x.tomado_em.astimezone(FUSO):%H:%M}", "ok")
            elif x.recusada:
                situacao = chip(f"Não administrada: {x.recusa}", "mu")
            elif d < dia_hoje or (d == dia_hoje and x.status == "atrasada"):
                situacao = chip("Sem registro", "bad")
            else:
                situacao = chip("Programada", "")
            freq = "" if x.med.diario else f'<br><span class="dc-mu">{e(x.med.texto_frequencia)}</span>'
            if (x.med.id, x.horario) in locais:
                freq += f'<br><span class="dc-mu">Local: {e(locais[(x.med.id, x.horario)])}</span>'
            html(f'<div class="dc cal-item"><b class="cal-hora">{x.horario}</b><div><b>{e(x.med.nome_completo)}</b> · '
                 f'{e(x.med.por_dose)}{freq}<div style="margin-top:.15rem">{situacao}</div></div></div>')
    if info.sem_dose:
        nomes = "; ".join(f"{m.nome_completo} ({calendario.situacao_ciclo(m, d) or m.texto_frequencia.lower()})"
                          for m in info.sem_dose)
        st.caption(f"Sem dose neste dia: {nomes}.")

    for titulo, lista, texto in (
            ("Início de tratamento", info.inicios, lambda m: f"▶️ {m.nome_completo} · {m.texto_frequencia.lower()}"),
            ("Último dia de tratamento", info.fins, lambda m: f"🏁 {m.nome_completo}"),
            ("Reposição", info.estoque_acaba,
             lambda m: f"📦 {m.nome_completo}: pela previsão, o estoque acaba neste dia. Compre antes.")):
        if lista:
            st.markdown(f"**{titulo}**")
            for m in lista:
                html(f'<div class="dc cal-item"><div>{e(texto(m))}</div></div>')

    avulsas = [a for a in aplicacoes or [] if not a.horario]
    if avulsas:
        st.markdown("**Aplicações fora do horário**")
        for a in avulsas:
            html(f'<div class="dc cal-item"><b class="cal-hora">{a.aplicado_em:%H:%M}</b><div><b>{e((nomes_med or {}).get(a.medicamento_id, ""))}</b> · {e(a.onde)}</div></div>')

    if info.sintomas:
        st.markdown("**Sintomas registrados**")
        for x in info.sintomas:
            html(f'<div class="dc cal-item"><b class="cal-hora">{x.inicio:%H:%M}</b><div>🤒 <b>{e(x.sintoma)}</b> · '
                 f'intensidade {x.intensidade}/10 · {e(x.nome_duracao.lower())}</div></div>')

    if info.medicoes:
        st.markdown("**Medições**")
        for s in info.medicoes:
            ref = "" if s.na_meta is None else chip("Na referência", "ok") if s.na_meta else chip("Fora da referência", "bad")
            html(f'<div class="dc cal-item"><b class="cal-hora">{s.medido_em.astimezone(FUSO):%H:%M}</b>'
                 f'<div>{e(s.nome)}: <b>{e(s.valor)}</b> {e(s.unidade)} {ref}</div></div>')

    if info.vazio:
        st.write("Nada programado neste dia.")
    if d >= dia_hoje and st.button("Marcar consulta, exame ou vacina", icon=":material/event:", width="stretch",
                                   key="cal_nova_consulta"):
        nova_consulta(repo)


def _tratamentos(meds: list[Medicamento], dia_hoje: date) -> None:
    st.subheader("Tratamentos e frequências")
    atuais = [m for m in meds if m.horarios and not (m.ate and m.ate < dia_hoje)]
    if not atuais:
        st.caption("Nenhum remédio cadastrado.")
        return
    for m in sorted(atuais, key=lambda m: m.nome):
        periodo = (f"de {m.desde:%d/%m/%Y} " if m.desde else "") + (f"até {m.ate:%d/%m/%Y}" if m.ate else "· uso contínuo")
        prox = ""
        if not m.programado_em(dia_hoje):
            p = m.proximo_dia(dia_hoje)
            prox = f"Próxima dose: {DIAS_SEMANA[p.weekday()]} {p:%d/%m}" if p else "Sem mais doses programadas"
        ciclo = calendario.situacao_ciclo(m, dia_hoje)
        extra = " · ".join(x for x in (ciclo.capitalize() if ciclo else "", prox) if x)
        html(f'<div class="dc cal-item"><div><b>{e(m.nome_completo)}</b> · {e(m.texto_frequencia)}'
             f'<br><span class="dc-mu">{", ".join(m.horarios)} · {e(periodo)}</span>'
             + (f'<br><span style="font-size:.92rem">{e(extra)}</span>' if extra else "") + "</div></div>")
    st.caption("Para mudar a frequência ou as datas, edite o remédio na tela Remédios.")
