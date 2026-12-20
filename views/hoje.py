"""Tela Hoje: rotina do dia, progresso e marcar doses."""
from __future__ import annotations

from datetime import datetime, time, timedelta

import streamlit as st

from core.config import FUSO
from core.modelos import Dose, Medicamento, Perfil, SinalVital
from core.tempo import agora, data_extenso, hoje, saudacao
from services import alertas_inteligentes, injecoes, seguranca
from services.adesao import calcular
from services.agenda import TURNOS, atrasadas, carregar_recusas, doses_do_dia, mapa_tomadas, resumo, turno_de
from services.alertas import link_whatsapp, msg_atraso
from services.estoque import analisar
from services.exemplo import carregar_exemplo
from ui.componentes import barra, chip, e, html, svg
from ui.dialogos import novo_medicamento, recusar_dose, registrar_aplicacao, registrar_sintoma
from ui.sessao import sair
from views import agua, compartilhar, consultas

_ICONE_TURNO = {"Manhã": "manha", "Tarde": "tarde", "Noite": "noite"}


def _alternar_fonte(repo, perfil: Perfil) -> None:
    repo.salvar_perfil(fonte="padrao" if perfil.fonte == "grande" else "grande")


def _alternar_dose(repo, dose: Dose) -> None:
    dia = hoje()
    if dose.tomada:
        repo.desmarcar_dose(dose.med.id, dia, dose.horario)
        if dose.med.injetavel:
            try:
                repo.excluir_aplicacao_da_dose(dose.med.id, dia, dose.horario)
            except Exception:  # arquivo database/19_injecoes.sql ainda não rodado
                pass
        return
    repo.marcar_dose(dose.med.id, dia, dose.horario)
    m = dose.med
    depois = Medicamento(**{**m.__dict__, "estoque": max(m.estoque - m.qtd_por_dose, 0)})
    info = analisar(depois)
    if info.nivel == "critico":
        st.session_state["_aviso"] = f"{m.nome}: {info.texto.split(' · ')[-1].lower()}"


def _boas_vindas(repo) -> None:
    with st.container(key="topo"):
        html(f'<div class="dc dc-top"><p><b>{saudacao()}!</b></p><h1>Bem-vindo ao DoseCerta</h1>'
             f'<p class="data">{data_extenso(hoje())}</p></div>')
    with st.container(key="card_inicio"):
        st.subheader("Vamos começar")
        st.write("O DoseCerta lembra seus remédios, controla as caixas e avisa quem cuida de você.")
        nome = st.text_input("Como podemos te chamar?", key="ini_nome", placeholder="Seu nome")
        if st.button("Começar", type="primary", width="stretch", key="ini_comecar"):
            repo.salvar_perfil(nome=nome.strip(), iniciado_em=hoje())
            st.session_state["_abrir_cadastro"] = True
            st.rerun()
        if st.button("Ver com dados de exemplo", width="stretch", key="ini_exemplo"):
            carregar_exemplo(repo, nome.strip())
            st.rerun()
    with st.expander("Vou acompanhar outra pessoa (tenho um código)"):
        st.caption("Peça à pessoa um código de convite: ela gera no app dela, em Rede › Conta compartilhada.")
        compartilhar.form_codigo("inicio")
    st.button("Sair da conta", type="tertiary", width="stretch", icon=":material/logout:", key="ini_sair",
              on_click=sair)


def render(repo, perfil: Perfil) -> None:
    if not perfil.iniciado_em:
        _boas_vindas(repo)
        return

    dia = hoje()
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    doses = doses_do_dia(meds, mapa_tomadas(repo.doses_no_periodo(dia, dia)), dia,
                         recusas=carregar_recusas(repo, dia, dia))
    feitas, total, pct = resumo(doses)
    faltam = total - feitas - sum(d.recusada for d in doses)
    msg = ("Cadastre seu primeiro remédio no botão Remédio." if not total
           else "Nenhuma dose pendente hoje." if not faltam and feitas < total
           else "Parabéns! Todas as doses de hoje foram tomadas." if not faltam
           else "Falta 1 dose hoje. Você está quase lá!" if faltam == 1 else f"Faltam {faltam} doses hoje.")

    with st.container(key="topo"):
        html(f'<div class="dc dc-top"><p><b>{saudacao()}{"," if perfil.nome else ""}</b></p>'
             f'<h1>{e(perfil.nome or "Bem-vindo")}</h1><p class="data">{data_extenso(dia)}</p>'
             f'<div class="dc-prog"><div class="dc-row"><p class="dc-mu"><b>Progresso de hoje</b></p>{chip(f"{pct}%", "ok")}</div>'
             f'<p class="dc-big">{feitas} de {total} doses tomadas</p>{barra(pct, rotulo="Doses tomadas hoje")}'
             f'<p class="dc-mu" style="margin-top:.6rem">{e(msg)}</p></div></div>')
        st.button("Aa", key="aa", help="Alternar tamanho do texto", on_click=_alternar_fonte, args=(repo, perfil))

    consultas.aviso_hoje(repo)

    late = atrasadas(doses)
    _alertas(repo, perfil, meds, doses, dia)
    if late:
        if perfil.tem_cuidador and perfil.alerta_cuidador:
            st.link_button(f"Avisar {perfil.cuidador_primeiro_nome} no WhatsApp", type="primary", width="stretch",
                           url=link_whatsapp(perfil.cuidador_telefone, msg_atraso(perfil, late)), icon=":material/chat:")

    aplicacoes = {}
    if any(d.med.injetavel for d in doses):
        inicio_dia = datetime.combine(dia, time.min, FUSO)
        aplicacoes = {(a.medicamento_id, a.horario): a for a in (injecoes.listar(repo, inicio_dia) or [])
                      if a.data == dia and a.horario}

    for turno, _ in TURNOS:
        lista = [d for d in doses if turno_de(d.horario) == turno]
        if not lista:
            continue
        html(f'<div class="dc dc-turno">{svg(_ICONE_TURNO[turno], 30)}<h2>{turno}</h2>'
             f'<span class="dc-mu"><b>{sum(d.tomada for d in lista)} de {len(lista)}</b></span></div>')
        for d in lista:
            _cartao_dose(repo, d, aplicacoes.get((d.med.id, d.horario)))

    agua.cartao(repo, perfil)

    if total and st.button("Registrar um sintoma", icon=":material/sick:", width="stretch", key="hoje_sintoma",
                           help="Tontura, náusea, dor de cabeça… fica no diário de sintomas (tela Relatórios)"):
        registrar_sintoma(repo)

    if not total:
        st.write("")
        if st.button("Adicionar meu primeiro remédio", type="primary", width="stretch", icon=":material/add:", key="primeiro"):
            novo_medicamento(repo)

    if st.button("Remédio", icon=":material/add:", type="primary", key="fab", help="Adicionar remédio"):
        novo_medicamento(repo)
    if st.session_state.pop("_abrir_cadastro", False):
        novo_medicamento(repo)


def _cartao_dose(repo, d: Dose, aplicacao=None) -> None:
    rotulo = {"tomada": (f"Tomado às {d.tomado_em.strftime('%H:%M')}" if d.tomado_em else "Tomado", "ok"),
              "recusada": ("Não tomada", ""),
              "atrasada": ("Atrasada", "bad"), "agora": ("Hora de tomar", "wa"), "pendente": ("Pendente", "")}[d.status]
    instr = f" · <b>{e(d.med.instrucao)}</b>" if d.med.instrucao else ""
    prazo = d.med.texto_prazo(hoje())
    prazo = f'<div style="margin-top:.45rem">{chip(prazo, "wa" if prazo.startswith("Último") else "")}</div>' if prazo else ""
    with st.container(key=f"dose_{d.status}_{d.chave}"):
        html(f'<div class="dc"><div class="dc-row"><span class="dc-hora">{d.horario}</span>{chip(*rotulo)}</div>'
             f'<p class="dc-nome">{e(d.med.nome_completo)}</p><p class="dc-mu">{e(d.med.por_dose)}{instr}</p>{prazo}</div>')
        if d.recusada:
            html(f'<p class="dc dc-mu" style="margin:0 0 .4rem;font-size:.9rem">Motivo: {e(d.recusa)}</p>')
            st.button("Desfazer", width="stretch", icon=":material/undo:", key=f"desrec_{d.chave}", help="Volta a dose para pendente",
                      on_click=_desfazer_recusa, args=(repo, d))
            return
        if d.med.injetavel:
            _botoes_injecao(repo, d, aplicacao)
            return
        st.button("Tomado" if d.tomada else "Marcar como tomado", type="primary", width="stretch",
                  icon=":material/check:" if d.tomada else ":material/medication:",
                  key=f"{'ok' if d.tomada else 'tomar'}_{d.chave}", on_click=_alternar_dose, args=(repo, d),
                  help="Toque de novo para desfazer" if d.tomada else None)
        if not d.tomada:
            if st.button("Não vou tomar", type="tertiary", width="stretch", icon=":material/block:",
                         key=f"recusar_{d.chave}"):
                recusar_dose(repo, d)


def _desfazer_recusa(repo, d: Dose) -> None:
    repo.desfazer_recusa(d.med.id, hoje(), d.horario)


def _alertas(repo, perfil: Perfil, meds: list[Medicamento], doses: list[Dose], dia) -> None:
    """Quadro de alertas informativos (doses pendentes, atrasos recorrentes, remédio acabando, pressão)."""
    try:
        ini = dia - timedelta(days=alertas_inteligentes.DIAS_RECORRENCIA)
        linhas = repo.doses_no_periodo(ini, dia)
        semana = calcular([Medicamento.de_dict(m) for m in repo.medicamentos_desde(ini)], mapa_tomadas(linhas), dia,
                          perfil.iniciado_em, n_dias=alertas_inteligentes.DIAS_RECORRENCIA,
                          recusas=carregar_recusas(repo, ini, dia))
        sinais = [SinalVital.de_dict(x) for x in
                  repo.listar_sinais(agora() - timedelta(days=alertas_inteligentes.DIAS_PRESSAO + 1))]
        aplicacoes = []
        if any(m.injetavel and m.rotacao_dias for m in meds):
            aplicacoes = injecoes.listar(repo, agora() - timedelta(days=100)) or []
        try:  # só com o que já está guardado: a tela Hoje não espera a internet
            conferir = seguranca.carregar(repo, meds, perfil.alergias, buscar=False).pendentes
        except Exception:
            conferir = []
        lista = alertas_inteligentes.calcular(doses, semana.registros, meds, sinais, dia, agora(), aplicacoes, conferir)
    except Exception:  # um alerta nunca pode derrubar a tela Hoje
        lista = alertas_inteligentes.calcular(doses, [], meds, [], dia, agora())
    if not lista:
        return
    icones = {"pendentes": "relogio", "recorrente": "alerta", "estoque": "pilula", "termino": "calendario",
              "pressao": "coracao", "rodizio": "alerta", "seguranca": "alerta"}
    with st.container(key="card_alertas"):
        html(f'<div class="dc"><div class="dc-row"><h3 style="margin:0">Alertas</h3>{chip(str(len(lista)), "bad")}</div>' +
             "".join(f'<div class="dc-alerta {a.nivel}">{svg(icones.get(a.tipo, "alerta"), 24, 2.2)}'
                     f'<div><p><b>{e(a.titulo)}</b></p><p class="dc-mu">{e(a.detalhe)}</p></div></div>' for a in lista) +
             f'<p class="dc-mu" style="font-size:.82rem;margin:.6rem 0 0">{e(alertas_inteligentes.AVISO)}</p></div>')


def _botoes_injecao(repo, d: Dose, aplicacao) -> None:
    if d.tomada:
        if aplicacao:
            html(f'<p class="dc dc-mu" style="margin:0 0 .4rem;font-size:.9rem">Local: <b>{e(aplicacao.onde)}</b></p>')
        elif st.button("Informar o local da aplicação", type="tertiary", width="stretch", icon=":material/add_location:",
                       key=f"apl_local_{d.chave}"):
            registrar_aplicacao(repo, d.med, d.horario, tomada=True)
        st.button("Aplicado", type="primary", width="stretch", icon=":material/check:", key=f"ok_{d.chave}",
                  on_click=_alternar_dose, args=(repo, d), help="Toque de novo para desfazer")
        return
    if st.button("Registrar aplicação", type="primary", width="stretch", icon=":material/vaccines:",
                 key=f"aplicar_{d.chave}"):
        registrar_aplicacao(repo, d.med, d.horario)
    if st.button("Não vou tomar", type="tertiary", width="stretch", icon=":material/block:", key=f"recusar_{d.chave}"):
        recusar_dose(repo, d)
