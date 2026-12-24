"""Tela Hoje: rotina do dia, progresso e marcar doses."""
from __future__ import annotations

from datetime import datetime, time

import streamlit as st

from core.config import FUSO
from core.modelos import Dose, Medicamento, Perfil
from core.tempo import agora, data_extenso, hoje, minutos, saudacao
from services import alertas_inteligentes, injecoes, painel, registros
from services import autorizador as az
from services.agenda import TURNOS, atrasadas, carregar_recusas, doses_do_dia, mapa_tomadas, resumo, turno_de
from services.indicadores import JANELA_MIN
from services.alertas import link_whatsapp, msg_atraso
from services.estoque import analisar, precisam_reposicao
from services.exemplo import carregar_exemplo
from ui.componentes import (chip, e, empty_state, grade, html, largura_ampla, metric_card, metric_grid, secao,
                            status_badge, svg)
from ui import estados as est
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
    if aviso := registros.registrar_dose(repo, dose.med.id, dia, dose.horario):   # outra pessoa registrou antes
        st.session_state["_aviso_info"] = aviso
        return
    m = dose.med
    depois = Medicamento(**{**m.__dict__, "estoque": max(m.estoque - m.qtd_por_dose, 0)})
    info = analisar(depois)
    if info.nivel == "critico":
        st.session_state["_aviso"] = f"{m.nome}: {info.texto.split(' · ')[-1].lower()}"


def _ir_perfil() -> None:
    st.session_state["aba"] = "rede"
    st.query_params["aba"] = "rede"


def _iniciais(nome: str) -> str:
    partes = [p for p in (nome or "").split() if p[:1].isalpha()]
    return ((partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")) if partes else "").upper() or "Eu"


def _cabecalho(repo, perfil: Perfil | None, dia, sub: str) -> None:
    """Saudação compacta: data, nome, frase e os botões de texto (Aa) e perfil."""
    nome = perfil.nome if perfil and perfil.nome else ""
    with st.container(key="topo", horizontal=True):
        html(f'<div class="dc dc-ola"><p class="data">{e(data_extenso(dia))}</p>'
             f'<h1>{saudacao()}{", " + e(nome.split()[0]) if nome else ""}!</h1><p class="sub">{e(sub)}</p></div>')
        if perfil:
            st.button("Aa", key="aa", help="Aumentar ou diminuir o tamanho do texto",
                      on_click=_alternar_fonte, args=(repo, perfil))
            st.button(_iniciais(nome), key="avatar", help="Perfil, cuidadores e conta", on_click=_ir_perfil)


def _boas_vindas(repo) -> None:
    _cabecalho(repo, None, hoje(), "Bem-vindo ao DoseCerta")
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


# ---------- situação de cada dose (só apresentação: registro não é o mesmo que ingestão) ----------
def _diferenca_min(d: Dose) -> int:
    t = d.tomado_em.astimezone(FUSO)
    return t.hour * 60 + t.minute - minutos(d.horario)


def situacao(d: Dose) -> tuple[str, str, str, str]:
    """(rótulo do selo, tom, texto do registro, tom do registro). Tons: ok | wa | bad | info | mu."""
    if d.tomada:
        hora = d.tomado_em.astimezone(FUSO).strftime("%H:%M")
        dif = _diferenca_min(d)
        if dif > JANELA_MIN:
            return "Registrada com atraso", "wa", f"Registrado às {hora}", "wa"
        if dif < -JANELA_MIN:
            return "Registrada antes", "info", f"Registrado às {hora}", "info"
        return "Registrada no horário", "ok", f"Registrado às {hora}", "ok"
    if d.recusada:
        return est.NAO_TOMADA, "mu", "Avisaram que não será tomada", "mu"
    if d.status == "atrasada":
        return est.ATRASADA, "bad", "Passou do horário sem registro", "bad"
    if d.status == "agora":
        return est.NA_HORA, "wa", "Aguardando registro", "wa"
    return est.PROGRAMADA, "mu", "Aguardando o horário", "mu"


MAX_ALERTAS = 3   # o resto fica em "Ver mais", para a rotina aparecer logo


def _relativo(minutos_: int) -> str:
    h, m = divmod(abs(minutos_), 60)
    return f"{h} h {m:02d} min" if h and m else f"{h} h" if h else f"{m} min"


def estado_proxima(d: Dose) -> tuple[str, str, str]:
    """Faixa de estado do cartão "Próxima medicação": (rótulo, tom, complemento)."""
    if d.tomada:
        return est.REGISTRADA, "ok", f"às {d.tomado_em.astimezone(FUSO):%H:%M}"
    agora_ = agora().astimezone(FUSO)
    dif = minutos(d.horario) - (agora_.hour * 60 + agora_.minute)
    if d.status == "atrasada":
        return est.ATRASADA, "bad", f"há {_relativo(dif)}"
    if d.status == "agora":
        return est.NA_HORA, "wa", "está na hora" if dif >= -1 else f"desde as {d.horario}"
    return est.PROGRAMADA, "info", f"em {_relativo(dif)}"


_ICONE_UNIDADE = {"comprimido": "comprimido", "cápsula": "capsula", "dose": "gota", "aplicação": "seringa"}


def _icone_med(d: Dose, tom: str) -> str:
    nome = "seringa" if d.med.injetavel else _ICONE_UNIDADE.get(d.med.unidade, "pilula")
    return f'<div class="dc-ico {tom if tom != "info" else ""}">{svg(nome, 24, 2)}</div>'


def _detalhe(d: Dose) -> str:
    partes = [d.med.por_dose]
    if d.med.instrucao:
        partes.append(d.med.instrucao)
    return " · ".join(partes)


def _corpo_dose(d: Dose, aplicacao=None, faixa: str = "") -> None:
    rotulo, tom, registro, tom_reg = situacao(d)
    prazo = d.med.texto_prazo(hoje())
    extra = ""
    if prazo:
        extra += f'<p class="dc-nota">{chip(prazo, "wa" if prazo.startswith("Último") else "")}</p>'
    if d.recusada:
        extra += f'<p class="dc-nota">Motivo informado: {e(d.recusa)}</p>'
    if aplicacao:
        extra += f'<p class="dc-nota">Local da aplicação: <b>{e(aplicacao.onde)}</b></p>'
    html(f'<div class="dc">{faixa}<div class="dc-med">{_icone_med(d, tom)}<div class="txt">'
         f'<p class="nome">{e(d.med.nome_completo)}</p><p class="det">{e(_detalhe(d))}</p>'
         + ("" if faixa else f'<p class="st">{status_badge(rotulo, tom)}</p>') + '</div></div>'
         f'<div class="dc-horas"><span>Programado <b>{d.horario}</b></span>'
         + ("" if faixa else f'<span class="reg {tom_reg}">{e(registro)}</span>') + f'</div>{extra}</div>')


def _proxima_aberta(doses: list[Dose]) -> Dose | None:
    """A dose em destaque: a primeira atrasada ou na hora; senão, a primeira ainda por vir."""
    abertas = [d for d in doses if not d.tomada and not d.recusada]
    urgentes = [d for d in abertas if d.status in ("atrasada", "agora")]
    return (urgentes or abertas or [None])[0]


def _proxima(repo, doses: list[Dose], aplicacoes: dict) -> None:
    if not doses:
        return
    abertas = [d for d in doses if not d.tomada and not d.recusada]
    secao("Próxima medicação")
    registradas = sorted((d for d in doses if d.tomada), key=lambda d: d.tomado_em)
    if not abertas and registradas:   # tudo feito: mostra a última dose registrada
        d = registradas[-1]
        with st.container(key="prox_tomada"):
            _corpo_dose(d, aplicacoes.get((d.med.id, d.horario)), _faixa(d))
            html('<p class="dc dc-nota-ok">Todas as doses de hoje foram registradas. Nada pendente até amanhã.</p>')
        return
    if not abertas:
        with st.container(key="card_proxima_ok"):
            html(f'<div class="dc dc-vazio"><div class="dc-ico ok">{svg("ok_circulo", 26)}</div>'
                 f'<p style="margin:0;font-weight:700">Todas as doses de hoje foram registradas</p>'
                 f'<p class="dc-mu" style="margin:.2rem 0 0;font-size:.92rem">Nada pendente até amanhã.</p></div>')
        return
    d = _proxima_aberta(doses)
    with st.container(key=f"prox_{d.status}"):
        _corpo_dose(d, aplicacoes.get((d.med.id, d.horario)), _faixa(d))
        _acoes(repo, d, aplicacoes.get((d.med.id, d.horario)), prefixo="px_")


def _faixa(d: Dose) -> str:
    rotulo, tom, texto = estado_proxima(d)
    return f'<div class="dc-estado {tom}"><span class="pt"></span><b>{e(rotulo)}</b><span class="tx">{e(texto)}</span></div>'


def _resumo_dia(doses: list[Dose]) -> None:
    registradas = [d for d in doses if d.tomada]
    pendentes = [d for d in doses if not d.tomada and not d.recusada]
    atrasos = sum(d.status == "atrasada" for d in pendentes) + sum(_diferenca_min(d) > JANELA_MIN for d in registradas)
    antecipadas = sum(_diferenca_min(d) < -JANELA_MIN for d in registradas)
    tiles = [("ok", "ok_circulo", len(registradas), "Registradas"), ("info", "relogio", len(pendentes), "A registrar"),
             ("bad", "alerta", atrasos, "Atrasadas"), ("wa", "adiantado", antecipadas, "Antecipadas")]
    secao("Resumo do dia", "Hoje")
    h = JANELA_MIN // 60
    html('<div class="dc dc-resumo">' + "".join(
        f'<div class="dc-tile {t}"><div class="t-ico">{svg(i, 18, 2.2)}</div><p class="v">{v}</p><p class="l">{rot}</p></div>'
        for t, i, v, rot in tiles) +
        f'</div><p class="dc dc-legenda-resumo">Atrasadas: passaram do horário sem registro ou foram registradas mais de '
        f'{h} hora depois. Antecipadas: registradas mais de {h} hora antes. '
        f'Registrar a dose não confirma que o remédio foi ingerido.</p>')


def _indicadores(doses: list[Dose], meds: list[Medicamento], feitas: int, total: int, pct: int, faltam: int,
                 msg: str, late: list[Dose]) -> None:
    """Quatro números do dia, só com dados reais. "Registrada" não quer dizer que o remédio foi ingerido."""
    prox = _proxima_aberta(doses)
    if prox:
        rotulo, tom, quando = estado_proxima(prox)
        proxima = metric_card("Próxima dose", prox.horario, "relogio", tom if tom in ("bad", "wa") else "",
                              f"{prox.med.nome_completo} · {quando}")
    else:
        proxima = metric_card("Próxima dose", "Nenhuma", "ok_circulo", "ok", "Nada pendente hoje")
    repor = len(precisam_reposicao(meds))
    metric_grid([
        metric_card("Doses registradas", f"{feitas} de {total}", "calendario", "ok" if not faltam else "", msg,
                    progresso=pct),
        proxima,
        metric_card("Atrasadas", len(late), "alerta", "bad" if late else "ok",
                    "Passaram do horário sem registro" if late else "Nenhuma dose atrasada"),
        metric_card("Para repor", repor, "pacote", "wa" if repor else "ok",
                    "Remédios com estoque baixo" if repor else "Estoque em dia"),
    ])


def render(repo, perfil: Perfil) -> None:
    if not perfil.iniciado_em:
        _boas_vindas(repo)
        return

    dia = hoje()
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    doses = doses_do_dia(meds, mapa_tomadas(repo.doses_no_periodo(dia, dia)), dia,
                         recusas=carregar_recusas(repo, dia, dia))
    feitas, total, pct = resumo(doses)
    recusadas = sum(d.recusada for d in doses)
    faltam = total - feitas - recusadas
    msg = ("Cadastre seu primeiro remédio no botão Remédio." if not total
           else "Nenhuma dose pendente hoje." if not faltam and feitas < total
           else "Muito bem! Todas as doses de hoje foram registradas." if not faltam
           else "Falta 1 dose hoje. Você está quase lá!" if faltam == 1 else f"Faltam {faltam} doses hoje.")

    largura_ampla()
    _cabecalho(repo, perfil, dia, "Vamos cuidar da sua saúde hoje?")
    late = atrasadas(doses)
    if total:
        _indicadores(doses, meds, feitas, total, pct, faltam, msg, late)
    else:
        with st.container(key="card_sem_doses"):
            empty_state("Nenhuma dose para hoje", "Seus remédios não têm dose marcada para hoje." if meds
                        else "Ainda não há remédios cadastrados nesta conta.", "calendario")

    consultas.aviso_hoje(repo)

    aplicacoes = {}
    if any(d.med.injetavel for d in doses):
        inicio_dia = datetime.combine(dia, time.min, FUSO)
        aplicacoes = {(a.medicamento_id, a.horario): a for a in (injecoes.listar(repo, inicio_dia) or [])
                      if a.data == dia and a.horario}

    # computador: duas colunas por linha; celular: tudo em uma coluna, na mesma ordem de antes
    with grade("hoje_topo"):
        principal, lateral = st.columns([3, 2], gap="medium")
    with principal:
        _proxima(repo, doses, aplicacoes)
    with lateral:
        _alertas(repo, perfil, meds, doses, dia)
        if late:
            if perfil.tem_cuidador and perfil.alerta_cuidador:
                st.link_button(f"Avisar {perfil.cuidador_primeiro_nome} no WhatsApp", type="primary", width="stretch",
                               url=link_whatsapp(perfil.cuidador_telefone, msg_atraso(perfil, late)), icon=":material/chat:")

    pode_meds = az.pode(repo, az.GERENCIAR_MEDICAMENTOS)
    with grade("hoje_rotina"):
        principal, lateral = st.columns([3, 2], gap="medium")
    with principal:
        if doses:
            secao("Minha rotina", f"{feitas} de {total} registradas")
        for turno, _ in TURNOS:
            lista = sorted((d for d in doses if turno_de(d.horario) == turno), key=lambda d: minutos(d.horario))
            if not lista:
                continue
            html(f'<div class="dc dc-turno"><span class="tico">{svg(_ICONE_TURNO[turno], 18, 2.2)}</span><h3>{turno}</h3>'
                 f'<span>{sum(d.tomada for d in lista)} de {len(lista)}</span></div>')
            for d in lista:
                _cartao_dose(repo, d, aplicacoes.get((d.med.id, d.horario)))
        if doses:
            with st.expander("O que quer dizer cada estado", icon=":material/help:"):
                html(est.legenda_html())
        if total and pode_meds and st.button("Adicionar remédio", icon=":material/add:", width="stretch", key="add_remedio"):
            novo_medicamento(repo)
    with lateral:
        if doses:
            _resumo_dia(doses)

        agua.cartao(repo, perfil)

        if total and az.pode(repo, az.REGISTRAR_SINTOMAS) and st.button("Registrar um sintoma", icon=":material/sick:", width="stretch", key="hoje_sintoma",
                               help="Tontura, náusea, dor de cabeça… fica no diário de sintomas (tela Dados)"):
            registrar_sintoma(repo)

    if not total and pode_meds:
        st.write("")
        if st.button("Adicionar meu primeiro remédio", type="primary", width="stretch", icon=":material/add:", key="primeiro"):
            novo_medicamento(repo)

    if st.session_state.pop("_abrir_cadastro", False) and pode_meds:
        novo_medicamento(repo)


def _cartao_dose(repo, d: Dose, aplicacao=None) -> None:
    with st.container(key=f"dose_{d.status}_{d.chave}"):
        _corpo_dose(d, aplicacao)
        _acoes(repo, d, aplicacao)


def _acoes(repo, d: Dose, aplicacao=None, prefixo: str = "") -> None:
    """Botões do cartão. Mesmas ações de antes; só muda a aparência."""
    if not az.pode(repo, az.REGISTRAR_DOSES):
        return
    if d.recusada:
        st.button("Desfazer", type="tertiary", width="stretch", icon=":material/undo:", key=f"{prefixo}desrec_{d.chave}",
                  help="Volta a dose para pendente", on_click=_desfazer_recusa, args=(repo, d))
        return
    if d.med.injetavel:
        _botoes_injecao(repo, d, aplicacao, prefixo)
        return
    if d.tomada:
        st.button("Desfazer registro", type="tertiary", width="stretch", icon=":material/undo:",
                  key=f"{prefixo}ok_{d.chave}", on_click=_alternar_dose, args=(repo, d),
                  help="Use se marcou por engano")
        return
    with st.container(key=f"acoes_{prefixo}{d.chave}", horizontal=True):
        st.button("Registrar", type="primary", width="stretch", icon=":material/check:",
                  key=f"{prefixo}tomar_{d.chave}", on_click=_alternar_dose, args=(repo, d))
        if st.button("Não vou tomar", type="secondary", width="stretch", key=f"{prefixo}recusar_{d.chave}"):
            recusar_dose(repo, d)


def _desfazer_recusa(repo, d: Dose) -> None:
    repo.desfazer_recusa(d.med.id, hoje(), d.horario)


def _alertas(repo, perfil: Perfil, meds: list[Medicamento], doses: list[Dose], dia) -> None:
    """Quadro de alertas informativos (doses pendentes, atrasos recorrentes, remédio acabando, pressão)."""
    lista = painel.calcular_alertas(repo, perfil, meds, doses, dia)
    if not lista:
        return
    icones = {"pendentes": "relogio", "recorrente": "alerta", "estoque": "pilula", "termino": "calendario",
              "pressao": "coracao", "rodizio": "alerta", "seguranca": "alerta"}

    def linhas(itens) -> str:
        return "".join(f'<div class="dc-alerta {a.nivel}"><span class="ai">{svg(icones.get(a.tipo, "alerta"), 18, 2.2)}</span>'
                       f'<div><p class="t">{e(a.titulo)}</p><p class="d">{e(a.detalhe)}</p></div></div>' for a in itens)

    contagem = "".join(chip(f"{n} {alertas_inteligentes.NOMES_NIVEL[nv]}", nv)
                       for nv in ("bad", "wa", "info") if (n := sum(a.nivel == nv for a in lista)))
    visiveis, resto = lista[:MAX_ALERTAS], lista[MAX_ALERTAS:]
    with st.container(key=f"card_avisos_{lista[0].nivel}"):   # a faixa do cartão segue o alerta mais importante
        html(f'<div class="dc dc-alertas"><div class="dc-row cab"><h3>Alertas</h3><span class="cont">{contagem}</span></div>'
             f'{linhas(visiveis)}</div>')
        if resto:
            with st.expander(f"Ver mais {len(resto)} {'alerta' if len(resto) == 1 else 'alertas'}"):
                html(f'<div class="dc dc-alertas">{linhas(resto)}</div>')
        html(f'<p class="dc dc-aviso-alerta">{e(alertas_inteligentes.AVISO)}</p>')


def _botoes_injecao(repo, d: Dose, aplicacao, prefixo: str = "") -> None:
    if d.tomada:
        if not aplicacao and st.button("Informar o local da aplicação", type="secondary", width="stretch",
                                       icon=":material/add_location:", key=f"{prefixo}apl_local_{d.chave}"):
            registrar_aplicacao(repo, d.med, d.horario, tomada=True)
        st.button("Desfazer registro", type="tertiary", width="stretch", icon=":material/undo:",
                  key=f"{prefixo}ok_{d.chave}", on_click=_alternar_dose, args=(repo, d), help="Use se marcou por engano")
        return
    with st.container(key=f"acoes_{prefixo}{d.chave}", horizontal=True):
        if st.button("Registrar", type="primary", width="stretch", icon=":material/vaccines:",
                     key=f"{prefixo}aplicar_{d.chave}"):
            registrar_aplicacao(repo, d.med, d.horario)
        if st.button("Não vou tomar", type="secondary", width="stretch", key=f"{prefixo}recusar_{d.chave}"):
            recusar_dose(repo, d)
