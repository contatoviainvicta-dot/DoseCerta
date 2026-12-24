"""Janelas de cadastro: remédio (digitar ou escanear receita) e cuidador."""
from __future__ import annotations

import hashlib
from datetime import datetime, time, timedelta

import streamlit as st

from core.config import (DURACOES_SINTOMA, FUSO, HORARIOS_PADRAO, INSTRUCOES, LADOS, LOCAIS_APLICACAO,
                         MOTIVOS_RECUSA, SINTOMAS_COMUNS, UNIDADES)
from core.modelos import (DIAS_SEMANA, FREQUENCIAS, TIPOS_CONSULTA, Consulta, Dose, Medicamento, Perfil,
                          fracao_dias, frequencia_bate, texto_frequencia)
from core.tempo import agora, hoje
from core.farmacos import ALERGIAS_COMUNS, conhecida
from services import historico, injecoes, leitor_receita, seguranca, sintomas, tratamentos
from services import registros


def _hora(txt: str) -> time:
    h, m = map(int, txt.split(":"))
    return time(h, m)


def _formulario_medicamento(repo, med: Medicamento | None, prefixo: str | None = None,
                            ao_salvar=None, motivo_inicio: str = "") -> None:
    """med com id = editar; sem id = novo já preenchido (ex.: lido da receita); None = novo vazio."""
    editando = bool(med and med.id)
    p = prefixo or f"f_{med.id if editando else 'novo'}_"
    nome = st.text_input("Nome do remédio", value=med.nome if med else "", placeholder="Ex.: Losartana", key=p + "nome")
    principio = st.text_input("Princípio ativo (substância)", value=med.principio_ativo if med else "", max_chars=120,
                              placeholder="Ex.: losartana potássica", key=p + "principio",
                              help="Vem escrito na caixa, logo abaixo do nome comercial. Se tiver mais de uma "
                                   "substância, separe com +. Serve para o app conferir duplicidades, alergias "
                                   "e interações citadas em bula.")
    if not principio.strip() and nome.strip():
        if sub := conhecida(nome):
            st.caption(f"O nome já é a substância ({sub.capitalize()}): não precisa preencher.")
        else:
            st.caption("Sem o princípio ativo, o app não consegue conferir este remédio com os outros.")
    c1, c2 = st.columns(2)
    dose = c1.text_input("Dosagem", value=med.dose if med else "", placeholder="50mg", key=p + "dose")
    qtd = c2.number_input("Quantos por vez", 1, 10, value=med.qtd_por_dose if med else 1, key=p + "qtd")
    unidade = st.segmented_control("Tipo", UNIDADES, default=med.unidade if med else "comprimido",
                                   key=p + "un", width="stretch")
    inj = _campos_injecao(med, p, unidade)
    atuais = med.horarios if med else []
    vezes = st.number_input("Quantas vezes no dia?", 1, 6, value=max(1, len(atuais)), key=p + "vezes")
    horarios = []
    for i in range(int(vezes)):
        if i % 2 == 0:  # uma linha por par: no celular a ordem continua 1º, 2º, 3º...
            colunas = st.columns(2)
        padrao = atuais[i] if i < len(atuais) else HORARIOS_PADRAO[i]
        t = colunas[i % 2].time_input(f"{i + 1}º horário", value=_hora(padrao), step=300, key=p + f"h{i}")
        horarios.append(t.strftime("%H:%M"))
    opcoes = INSTRUCOES + ([med.instrucao] if med and med.instrucao and med.instrucao not in INSTRUCOES else [])
    instr = st.selectbox("Instrução", opcoes, index=opcoes.index(med.instrucao) if med and med.instrucao in opcoes else None,
                         placeholder="Escolha ou escreva", accept_new_options=True, key=p + "instr")
    inicio = st.date_input("Começa em", value=med.desde if editando and med.desde else hoje(), format="DD/MM/YYYY",
                           min_value=min(med.desde if editando and med.desde else hoje(), hoje() - timedelta(days=365)), max_value=hoje() + timedelta(days=365),
                           key=p + "inicio",
                           help="A frequência conta a partir deste dia (ex.: dias alternados, ciclos).")
    freq = _campos_frequencia(med, p, inicio)
    if inj["rotacao_dias"] and inj["locais_aplicacao"]:
        combinacoes = len(inj["locais_aplicacao"]) * 2
        por_dia = int(vezes) * fracao_dias(freq["frequencia"], freq["intervalo"], freq["dias_semana"],
                                           freq["ciclo_uso"], freq["ciclo_pausa"])
        if por_dia and inj["rotacao_dias"] * por_dia > combinacoes:
            st.warning(f"Com {combinacoes} combinações de local e lado e cerca de {por_dia:.1f} aplicações por dia, "
                       f"não dá para esperar {inj['rotacao_dias']} dias antes de repetir um local. "
                       "Confira os locais e o intervalo com o profissional de saúde.", icon=":material/info:")
    continuo = med is None or med.ate is None
    duracao = st.segmented_control("Por quanto tempo?", ["Uso contínuo", "Por alguns dias"],
                                   default="Uso contínuo" if continuo else "Por alguns dias",
                                   key=p + "dur", width="stretch") or "Uso contínuo"
    ate = None
    if duracao == "Por alguns dias":
        dias_padrao = (med.ate - inicio).days + 1 if med and med.ate and med.ate >= inicio else 7
        dias = st.number_input("Quantos dias de tratamento?", 1, 365, value=min(max(dias_padrao, 1), 365),
                               key=p + "dias")
        ate = inicio + timedelta(days=int(dias) - 1)
        st.caption(f"Começa em {inicio:%d/%m}. Último dia: **{ate:%d/%m/%Y}**. "
                   "Depois disso o remédio sai da rotina sozinho.")
    _previa(freq, inicio, ate)
    _conferir_seguranca(repo, med, nome, dose, principio)
    c3, c4 = st.columns(2)
    estoque = c3.number_input("Tenho em casa", 0, 9999, value=med.estoque if med else 30, key=p + "est")
    caixa = c4.number_input("Vêm na caixa", 1, 9999, value=med.caixa if med else 30, key=p + "cx")

    motivo = ""
    if editando:
        motivo = st.text_input("Motivo da mudança (opcional)", key=p + "motivo", max_chars=300,
                               placeholder="Ex.: o médico aumentou a dose na consulta de hoje",
                               help="Se você mudar a dose, os horários ou a duração, a mudança fica no histórico "
                                    "e aparece no relatório para o médico.")

    if st.button("Salvar remédio", type="primary", width="stretch", icon=":material/save:", key=p + "salvar"):
        if not nome.strip():
            st.error("Digite o nome do remédio.")
            return
        dados = {"nome": nome.strip(), "dose": dose.strip(), "unidade": unidade or "comprimido",
                 "qtd_por_dose": int(qtd), "horarios": sorted(set(horarios)), "instrucao": (instr or "").strip(),
                 "estoque": int(estoque), "caixa": int(caixa), "ate": ate, "desde": inicio,
                 "principio_ativo": principio.strip(), **freq, **inj}
        if freq["frequencia"] == "semanal" and not freq["dias_semana"]:
            st.error("Escolha em quais dias da semana.")
            return
        try:
            _salvar_med(repo, med.id if editando else None, dados)
        except Exception:  # arquivos database/18, 19 ou 20 ainda não rodados
            st.error("Para salvar este remédio, falta rodar no Supabase os arquivos database/18_calendario.sql "
                     "(frequências), database/19_injecoes.sql (injeções) e database/20_seguranca_medicamentos.sql "
                     "(princípio ativo).")
            return
        if editando:
            st.session_state["_aviso"] = f"{dados['nome']} atualizado"
            if mudou := historico.mudancas(med, dados):
                historico.registrar(repo, med.id, f"{dados['nome']} {dados['dose']}".strip(), "alteracao",
                                   "\n".join(mudou), motivo)
        else:
            novo = st.session_state.pop("_med_novo")
            historico.registrar(repo, str(novo["id"]), f"{dados['nome']} {dados['dose']}".strip(), "inicio",
                               historico.resumo_inicio(dados), motivo_inicio)
            st.session_state["_aviso"] = f"{dados['nome']} adicionado à rotina"
        if ao_salvar and ao_salvar():  # ainda há remédios da receita: a janela continua aberta
            st.toast(st.session_state.pop("_aviso"), icon=":material/check_circle:")
            st.rerun(scope="fragment")
        st.rerun()


CAMPOS_FREQ = ("frequencia", "intervalo", "dias_semana", "dia_mes", "ciclo_uso", "ciclo_pausa")


def _conferir_seguranca(repo, med: Medicamento | None, nome: str, dose: str, principio: str) -> None:
    """Antes de salvar: confere o remédio digitado com os outros da lista e com as alergias."""
    if not nome.strip():
        return
    atual = Medicamento(id=med.id if med and med.id else "_novo", nome=nome.strip(), dose=dose.strip(),
                        principio_ativo=principio.strip())
    try:
        outros = [Medicamento.de_dict(m) for m in repo.listar_medicamentos() if str(m["id"]) != atual.id]
        alergias = list(repo.obter_perfil().get("alergias") or [])
        with st.spinner("Conferindo com os outros remédios..."):
            res = seguranca.carregar(repo, outros + [atual], alergias)
    except Exception:
        return
    meus = [s for s in res.sinais if atual.id in s.chave and not s.conferido]
    if not meus:
        return
    linhas = "\n".join(f"- **{s.titulo}:** {s.texto}" for s in meus)
    st.warning(f"Pontos para conferir com o médico ou farmacêutico:\n\n{linhas}\n\n"
               "Você pode salvar mesmo assim. Os detalhes ficam em **Remédios › Segurança dos medicamentos**.",
               icon=":material/health_and_safety:")


def _escolha_atual(med: Medicamento | None) -> str:
    if not med or med.frequencia == "diaria":
        return "diaria"
    if med.frequencia == "intervalo":
        return {1: "diaria", 2: "alternados", 15: "quinzenal"}.get(med.intervalo, "intervalo")
    return med.frequencia


def _campos_frequencia(med: Medicamento | None, p: str, inicio) -> dict:
    """Pergunta a frequência da prescrição e devolve os campos para salvar."""
    escolha = st.selectbox("Com que frequência?", list(FREQUENCIAS), format_func=FREQUENCIAS.get,
                           index=list(FREQUENCIAS).index(_escolha_atual(med)), key=p + "freq")
    f = {"frequencia": "diaria", "intervalo": 1, "dias_semana": [], "dia_mes": None, "ciclo_uso": None,
         "ciclo_pausa": None}
    if escolha in ("alternados", "quinzenal"):
        f.update(frequencia="intervalo", intervalo=2 if escolha == "alternados" else 15)
    elif escolha == "intervalo":
        padrao = med.intervalo if med and med.frequencia == "intervalo" and med.intervalo > 1 else 3
        n = st.number_input("A cada quantos dias?", 2, 90, value=padrao, key=p + "intervalo")
        f.update(frequencia="intervalo", intervalo=int(n))
    elif escolha == "semanal":
        padrao = med.dias_semana if med and med.frequencia == "semanal" and med.dias_semana else [inicio.weekday()]
        dias = st.pills("Em quais dias?", list(range(7)), format_func=lambda d: DIAS_SEMANA[d], selection_mode="multi",
                        default=padrao, key=p + "semana")
        f.update(frequencia="semanal", dias_semana=sorted(dias or []))
    elif escolha == "mensal":
        padrao = med.dia_mes if med and med.dia_mes else inicio.day
        d = st.number_input("Em que dia do mês?", 1, 31, value=padrao, key=p + "diames",
                            help="Nos meses que não têm esse dia (ex.: 31), a dose fica no último dia do mês.")
        f.update(frequencia="mensal", dia_mes=int(d))
    elif escolha == "ciclo":
        c1, c2 = st.columns(2)
        uso = c1.number_input("Dias tomando", 1, 365, value=med.ciclo_uso if med and med.ciclo_uso else 21,
                              key=p + "ciclo_uso")
        pausa = c2.number_input("Dias de pausa", 1, 365, value=med.ciclo_pausa if med and med.ciclo_pausa else 7,
                                key=p + "ciclo_pausa")
        f.update(frequencia="ciclo", ciclo_uso=int(uso), ciclo_pausa=int(pausa))
        st.caption("O ciclo recomeça sozinho depois da pausa, a partir do dia de início.")
    return f


def _previa(freq: dict, inicio, ate) -> None:
    """Mostra os próximos dias com dose, para conferir com a receita."""
    if freq["frequencia"] == "diaria":
        return
    dias, d = [], max(inicio, hoje())
    while len(dias) < 5 and (d - hoje()).days < 400 and not (ate and d > ate):
        if frequencia_bate(freq["frequencia"], d, inicio, freq["intervalo"], freq["dias_semana"], freq["dia_mes"],
                           freq["ciclo_uso"], freq["ciclo_pausa"]):
            dias.append(f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m}")
        d += timedelta(days=1)
    txt = texto_frequencia(freq["frequencia"], freq["intervalo"], freq["dias_semana"], freq["dia_mes"],
                           freq["ciclo_uso"], freq["ciclo_pausa"])
    st.info(f"**{txt}.** Próximos dias com dose: " + (", ".join(dias) if dias else "nenhum no período"),
            icon=":material/event_repeat:")


CAMPOS_INJ = ("injetavel", "locais_aplicacao", "rotacao_dias")


def _salvar_med(repo, med_id: str | None, dados: dict) -> None:
    """Salva o remédio. Sem os arquivos 18/19 no Supabase, salva sem os campos novos que estiverem no padrão."""
    def gravar(d):
        if med_id:
            repo.atualizar_medicamento(med_id, d)
        else:
            st.session_state["_med_novo"] = repo.criar_medicamento(d)
    try:
        gravar(dados)
    except Exception:
        fora = (CAMPOS_FREQ if dados.get("frequencia") == "diaria" else ()) + \
               (CAMPOS_INJ if not dados.get("injetavel") else ()) + \
               (("principio_ativo",) if not dados.get("principio_ativo") else ())
        if not fora:
            raise
        gravar({k: v for k, v in dados.items() if k not in fora})


def _campos_injecao(med: Medicamento | None, p: str, unidade: str | None) -> dict:
    """Injetável: locais usados e, se o protocolo pedir, o intervalo do rodízio."""
    f = {"injetavel": False, "locais_aplicacao": [], "rotacao_dias": None}
    if not st.toggle("É injeção (caneta, seringa ou ampola)", value=med.injetavel if med else unidade == "aplicação",
                     key=p + "inj", help="Ao marcar a dose, o app pergunta o local e o lado da aplicação."):
        return f
    atuais = med.locais_aplicacao if med else []
    opcoes = list(dict.fromkeys(LOCAIS_APLICACAO + atuais))
    locais = st.multiselect("Locais de aplicação indicados", opcoes, default=atuais or LOCAIS_APLICACAO[:3],
                            accept_new_options=True, key=p + "locais", placeholder="Escolha ou escreva",
                            help="Use os locais da orientação do medicamento e do profissional de saúde.")
    rod = st.toggle("O protocolo pede rodízio de locais", value=bool(med and med.rotacao_dias), key=p + "rod")
    dias = None
    if rod:
        dias = int(st.number_input("Intervalo mínimo para repetir o mesmo local e lado (dias)", 1, 90,
                                   value=med.rotacao_dias if med and med.rotacao_dias else 7, key=p + "rod_dias"))
        st.caption("O app avisa se uma aplicação repetir o mesmo local e lado antes desse intervalo. "
                   "Siga sempre a orientação do medicamento e do profissional de saúde.")
    return {"injetavel": True, "locais_aplicacao": [x.strip()[:40] for x in locais if x.strip()][:12],
            "rotacao_dias": dias}


def _rotulo(r: leitor_receita.RemedioLido) -> str:
    partes = [f"{r.nome} {r.dose}".strip()]
    partes.append(", ".join(r.horarios) if r.horarios else "sem horário fixo")
    return " · ".join(partes)


def _leitura_da_receita() -> tuple[Medicamento | None, str | None, object]:
    """Foto → leitura → escolha do remédio. Devolve o remédio para preencher o formulário."""
    if not leitor_receita.disponivel():
        st.info("A leitura automática de receitas ainda não foi configurada neste app. "
                "Use a opção **Digitar**.")
        return None, None, None

    leituras = st.session_state.setdefault("_rx_leituras", {})   # código da foto -> Leitura
    salvos = st.session_state.setdefault("_rx_salvos", set())     # (código, nº do remédio)
    atual = st.session_state.get("_rx_atual")

    if atual in leituras and not st.session_state.get("_rx_nova"):
        if st.button("Ler outra receita", icon=":material/photo_camera:", width="stretch", key="rx_outra"):
            st.session_state["_rx_nova"] = True
            st.rerun(scope="fragment")
    else:
        foto = st.camera_input("Fotografe a receita", key="cam_receita") or \
            st.file_uploader("Ou envie uma foto ou PDF da receita", type=["jpg", "jpeg", "png", "webp", "pdf"],
                             key="up_receita")
        if not foto:
            st.caption("Dica: receita inteira na foto, de perto, com boa luz e sem reflexo.")
            return None, None, None
        dados = foto.getvalue()
        codigo = hashlib.sha1(dados).hexdigest()[:12]
        if codigo not in leituras:
            if foto.type != "application/pdf":
                st.image(dados, width="stretch")
            if not st.button("Ler receita", type="primary", width="stretch", icon=":material/document_scanner:",
                             key="rx_ler"):
                return None, None, None
            with st.spinner("Lendo a receita... pode levar uns 30 segundos."):
                try:
                    leituras[codigo] = leitor_receita.ler_receita(dados, foto.type)
                except leitor_receita.ErroLeitura as erro:
                    st.error(str(erro))
                    return None, None, None
        st.session_state["_rx_atual"] = codigo
        st.session_state.pop("_rx_nova", None)
        st.rerun(scope="fragment")  # some a foto, aparece a lista de remédios

    leitura = leituras[atual]
    n = len(leitura.remedios)
    feitos = sum((atual, i) in salvos for i in range(n))
    st.success(f"Encontrei {n} remédio{'s' if n > 1 else ''} na receita"
               + (f" ({feitos} já cadastrado{'s' if feitos > 1 else ''})." if feitos else "."))
    if leitura.observacao:
        st.warning(leitura.observacao)

    pendentes = [i for i in range(n) if (atual, i) not in salvos]
    i = st.radio("Qual você quer cadastrar agora?", range(n), index=pendentes[0] if pendentes else 0,
                 format_func=lambda k: ("✓ " if (atual, k) in salvos else "") + _rotulo(leitura.remedios[k]),
                 key=f"rx_escolha_{atual}_{feitos}")
    r = leitura.remedios[i]
    if (atual, i) in salvos:
        st.info(f"{r.nome} já foi cadastrado. Escolha outro da lista.")
        return None, None, None
    if r.incerto:
        st.warning("Parte deste remédio não ficou legível. Confira cada campo com a receita na mão.")
    else:
        st.caption("Confira cada campo com a receita antes de salvar.")
    if r.duracao:
        st.caption(f"Duração na receita: {r.duracao}")
    if not r.horarios:
        st.caption("A receita não diz horários fixos: escolha os horários abaixo.")

    def marcar_salvo() -> bool:
        salvos.add((atual, i))
        return any((atual, k) not in salvos for k in range(n))

    base = Medicamento(id="", nome=r.nome, dose=r.dose, unidade=r.unidade, qtd_por_dose=r.qtd_por_dose,
                       horarios=r.horarios or ["08:00"], instrucao=r.instrucao, estoque=30, caixa=30,
                       principio_ativo=r.principio_ativo)
    return base, f"f_rx{atual}_{i}_", marcar_salvo


@st.dialog("Adicionar remédio")
def novo_medicamento(repo) -> None:
    modo = st.segmented_control("Como você quer adicionar?", ["Foto da receita", "Digitar"],
                                default="Foto da receita" if leitor_receita.disponivel() else "Digitar",
                                key="modo_cadastro", width="stretch") or "Digitar"
    if modo == "Foto da receita":
        base, prefixo, ao_salvar = _leitura_da_receita()
        if base is None:
            return
        st.divider()
        _formulario_medicamento(repo, base, prefixo, ao_salvar)
        return
    _formulario_medicamento(repo, None)


@st.dialog("Editar remédio")
def editar_medicamento(repo, med: Medicamento) -> None:
    _formulario_medicamento(repo, med)
    alteracoes = historico.listar(repo, med_id=med.id)
    if alteracoes:
        with st.expander(f"Histórico de alterações ({len(alteracoes)})"):
            for a in alteracoes:
                st.markdown(f"**{a.registrado_em:%d/%m/%Y %H:%M} · {a.nome_tipo}**  \n"
                            + a.mudancas.replace("\n", "  \n")
                            + (f"  \n*Motivo: {a.motivo}*" if a.motivo else ""))
    st.divider()
    with st.container(key="perigo_excluir"):
        if st.toggle(f"Quero excluir {med.nome}", key=f"conf_exc_{med.id}"):
            motivo = st.text_input("Motivo (opcional)", key=f"exc_motivo_{med.id}", max_chars=300,
                                   placeholder="Ex.: o médico suspendeu")
            if st.button("Excluir remédio", icon=":material/delete:", width="stretch", key=f"exc_{med.id}"):
                repo.excluir_medicamento(med.id)
                historico.registrar(repo, med.id, med.nome_completo, "exclusao", "Remédio retirado da rotina", motivo)
                st.session_state["_aviso"] = f"{med.nome} excluído"
                st.rerun()


@st.dialog("Repetir tratamento")
def repetir_tratamento(repo, med: Medicamento) -> None:
    st.caption(f"Confira as informações. O novo tratamento de {med.nome} começa hoje. "
               "\"Tenho em casa\" já vem com o que sobrou da última vez.")
    _formulario_medicamento(repo, tratamentos.modelo_repeticao(med, hoje()), prefixo=f"f_rep_{med.id}_",
                            motivo_inicio="Repetição de um tratamento já concluído")


def _form_consulta(repo, c: Consulta | None) -> None:
    p = f"cons_{c.id if c else 'nova'}_"
    tipos = list(TIPOS_CONSULTA)
    tipo = st.segmented_control("Tipo", tipos, format_func=TIPOS_CONSULTA.get, default=c.tipo if c else "consulta",
                                key=p + "tipo", width="stretch") or "consulta"
    exemplo = {"exame": "Ex.: Exame de sangue", "retorno": "Ex.: Retorno com Dr. Paulo",
               "vacina": "Ex.: Vacina da gripe (2ª dose)"}.get(tipo, "Ex.: Cardiologista, Dr. Paulo")
    titulo = st.text_input("Com quem, qual exame ou vacina", value=c.titulo if c else "", placeholder=exemplo, key=p + "titulo")
    data = st.date_input("Dia", value=c.data if c else hoje() + timedelta(days=7), min_value=hoje(),
                         format="DD/MM/YYYY", key=p + "data")
    sabe_hora = st.toggle("Sei o horário", value=bool(c.hora) if c else True, key=p + "sabe")
    hora = None
    if sabe_hora:
        hora = st.time_input("Horário", value=_hora(c.hora) if c and c.hora else time(9, 0), step=300,
                             key=p + "hora").strftime("%H:%M")
    local = st.text_input("Local (opcional)", value=c.local if c else "", placeholder="Ex.: Hospital Santa Luzia",
                          key=p + "local")
    obs = st.text_area("Observação (opcional)", value=c.observacao if c else "", max_chars=300,
                       placeholder="Ex.: ir em jejum de 8 horas, levar os exames anteriores", key=p + "obs")
    st.caption("Com o Telegram conectado, o aviso chega na véspera (a partir das 18h) e no dia, 2 horas antes.")
    if st.button("Salvar", type="primary", width="stretch", icon=":material/save:", key=p + "salvar"):
        if not titulo.strip():
            st.error("Diga com quem é a consulta, qual é o exame ou a vacina.")
            return
        repo.salvar_consulta(c.id if c else None, {"tipo": tipo, "titulo": titulo.strip(), "data": data, "hora": hora,
                                                   "local": local.strip(), "observacao": obs.strip()})
        st.session_state["_aviso"] = (f"{TIPOS_CONSULTA[tipo]} {'salvo' if tipo in ('exame', 'retorno') else 'salva'} "
                                      f"para {data:%d/%m}")
        st.rerun()


@st.dialog("Nova consulta, exame ou vacina")
def nova_consulta(repo) -> None:
    _form_consulta(repo, None)


@st.dialog("Editar compromisso")
def editar_consulta(repo, c: Consulta) -> None:
    _form_consulta(repo, c)
    st.divider()
    with st.container(key="perigo_excluir_consulta"):
        if st.toggle("Quero apagar este compromisso", key=f"conf_exc_cons_{c.id}"):
            if st.button("Apagar", icon=":material/delete:", width="stretch", key=f"exc_cons_{c.id}"):
                repo.excluir_consulta(c.id)
                st.session_state["_aviso"] = "Compromisso apagado"
                st.rerun()


@st.dialog("Não vou tomar esta dose")
def recusar_dose(repo, dose: Dose) -> None:
    st.markdown(f"**{dose.med.nome_completo}** · {dose.horario}")
    st.caption("A dose fica registrada como não tomada, com o motivo. O lembrete para e o motivo aparece "
               "no relatório para o médico.")
    motivo = st.radio("Por quê?", MOTIVOS_RECUSA, index=None, key="rec_motivo")
    obs = st.text_input("Quer explicar? (opcional)", key="rec_obs", max_chars=300,
                        placeholder="Ex.: enjoo forte depois do café")
    if st.button("Registrar que não vou tomar", type="primary", width="stretch", key="rec_salvar"):
        if not motivo:
            st.error("Escolha o motivo.")
            return
        if motivo == "Outro motivo" and not obs.strip():
            st.error("Conte qual foi o motivo.")
            return
        try:
            repo.recusar_dose(dose.med.id, hoje(), dose.horario, motivo, obs.strip())
        except Exception:  # arquivo database/14_recusas_sinais.sql ainda não rodado
            st.error("Ainda não dá para registrar: falta rodar o arquivo database/14_recusas_sinais.sql no Supabase.")
            return
        st.session_state["_aviso"] = "Registrado: dose marcada como não tomada"
        for k in ("rec_motivo", "rec_obs"):
            st.session_state.pop(k, None)
        st.rerun()


SINTOMA_CHAVES = ("sin_nome", "sin_outro", "sin_int", "sin_data", "sin_hora", "sin_dur", "sin_meds", "sin_obs")


@st.dialog("Registrar sintoma")
def registrar_sintoma(repo) -> None:
    st.caption("Anote o que sentiu. O registro aparece no relatório ao lado dos remédios e dos horários das doses, "
               "sem afirmar que um remédio causou o sintoma.")
    escolha = st.pills("O que você sentiu?", SINTOMAS_COMUNS + ["Outro"], key="sin_nome")
    outro = ""
    if escolha == "Outro":
        outro = st.text_input("Qual sintoma?", key="sin_outro", max_chars=60, placeholder="Ex.: coceira, falta de ar")
    intensidade = st.slider("Intensidade", 0, 10, 5, key="sin_int",
                            help="0 = quase não incomoda · 10 = o pior possível")
    st.caption("0 = quase não incomoda · 10 = o pior possível")
    c1, c2 = st.columns(2)
    agora_ = agora()
    dia = c1.date_input("Dia", value=agora_.date(), max_value=agora_.date(), format="DD/MM/YYYY", key="sin_data")
    hora = c2.time_input("Horário", value=agora_.time().replace(second=0, microsecond=0), step=300, key="sin_hora")
    duracao = st.pills("Quanto tempo durou?", list(DURACOES_SINTOMA), format_func=DURACOES_SINTOMA.get, key="sin_dur")
    meds = [Medicamento.de_dict(m) for m in repo.medicamentos_desde(dia)]
    em_uso = sintomas.em_uso(meds, dia)
    escolhidos = st.multiselect("Remédios em uso nesse dia", em_uso, default=em_uso, key=f"sin_meds_{dia}",
                                placeholder="Nenhum remédio") if em_uso else []
    if em_uso:
        st.caption("Os remédios da rotina nesse dia já vêm marcados. Tire algum se a pessoa não estava usando.")
    obs = st.text_area("Observações (opcional)", key="sin_obs", max_chars=500,
                       placeholder="Ex.: começou depois de levantar rápido da cama")
    if st.button("Salvar sintoma", type="primary", width="stretch", key="sin_salvar"):
        nome = (outro.strip() if escolha == "Outro" else escolha or "").strip()
        if not nome:
            st.error("Escolha ou escreva o sintoma.")
            return
        inicio = datetime.combine(dia, hora, FUSO)
        if inicio > agora_ + timedelta(minutes=5):
            st.error("O horário não pode ser no futuro.")
            return
        try:
            repo.criar_sintoma(sintomas.dados(nome, intensidade, inicio, duracao or "", obs, escolhidos))
        except Exception:  # arquivo database/17_sintomas.sql ainda não rodado
            st.error("Ainda não dá para salvar: falta rodar o arquivo database/17_sintomas.sql no Supabase.")
            return
        st.session_state["_aviso"] = f"Sintoma registrado: {nome}"
        for k in list(st.session_state):
            if k.startswith(SINTOMA_CHAVES):
                st.session_state.pop(k, None)
        st.rerun()


APL_CHAVES = ("apl_local", "apl_outro", "apl_lado", "apl_data", "apl_hora", "apl_obs")
SEM_LADO = "Sem lado"


@st.dialog("Registrar aplicação")
def registrar_aplicacao(repo, med: Medicamento, horario: str | None = None, tomada: bool = False) -> None:
    """Aplicação de um injetável: local e lado. Com horário, também marca a dose do dia (se ainda não marcada)."""
    st.markdown(f"**{med.nome_completo}**" + (f" · dose das {horario}" if horario else ""))
    agora_ = agora()
    historico_apl = injecoes.listar(repo, agora_ - timedelta(days=120), med.id)
    if historico_apl is None:
        st.error("Para guardar o local da aplicação, falta rodar o arquivo database/19_injecoes.sql no Supabase.")
        if horario and not tomada and st.button("Registrar só a dose", type="primary", width="stretch",
                                                key="apl_so_dose"):
            repo.marcar_dose(med.id, hoje(), horario)
            st.rerun()
        return
    ultimas = injecoes.do_remedio(historico_apl, med.id)[:3]
    if ultimas:
        st.caption("Últimas aplicações: " + "; ".join(f"{a.aplicado_em:%d/%m} {a.onde}" for a in ultimas))
    if med.rotacao_dias and (s := injecoes.usado_ha_mais_tempo(med, historico_apl)):
        ha = "nunca usado" if s.ultima is None else f"última vez em {s.ultima:%d/%m}"
        st.caption(f"Entre os locais cadastrados, o usado há mais tempo é **{s.onde}** ({ha}).")

    escolha = st.pills("Local", injecoes.locais_do(med) + ["Outro"], key="apl_local")
    local = st.text_input("Qual local?", key="apl_outro", max_chars=40) if escolha == "Outro" else (escolha or "")
    lado_txt = st.segmented_control("Lado", list(LADOS.values()) + [SEM_LADO], key="apl_lado", width="stretch")
    lado = next((k for k, v in LADOS.items() if v == lado_txt), "")
    c1, c2 = st.columns(2)
    dia = c1.date_input("Dia", value=agora_.date(), max_value=agora_.date(), format="DD/MM/YYYY", key="apl_data",
                        disabled=bool(horario))
    hora = c2.time_input("Horário", value=agora_.time().replace(second=0, microsecond=0), step=300, key="apl_hora")
    quando = datetime.combine(dia, hora, FUSO)
    if local.strip() and lado_txt and (ant := injecoes.conflito(med, historico_apl, local, lado, quando)):
        st.warning(injecoes.texto_conflito(med, ant, quando) + " Confira a orientação recebida.", icon=":material/sync_problem:")
    obs = st.text_input("Observação (opcional)", key="apl_obs", max_chars=300,
                        placeholder="Ex.: pequeno hematoma no local anterior")
    st.caption(injecoes.AVISO)
    if st.button("Registrar aplicação", type="primary", width="stretch", icon=":material/vaccines:", key="apl_salvar"):
        if not local.strip():
            st.error("Escolha o local da aplicação.")
            return
        if not lado_txt:
            st.error("Escolha o lado (ou \"Sem lado\").")
            return
        if quando > agora_ + timedelta(minutes=5):
            st.error("O horário não pode ser no futuro.")
            return
        if horario and not tomada:
            if aviso := registros.registrar_dose(repo, med.id, hoje(), horario, quando):
                st.warning(aviso + " A aplicação não foi registrada de novo: confira antes de aplicar.",
                           icon=":material/group:")
                return
        repo.registrar_aplicacao(injecoes.dados(med.id, quando, local, lado, obs, horario))
        st.session_state["_aviso"] = f"Aplicação registrada: {injecoes.nome_local(local.strip(), lado)}"
        for k in APL_CHAVES:
            st.session_state.pop(k, None)
        st.rerun()


@st.dialog("Alergias")
def editar_alergias(repo, perfil: Perfil) -> None:
    st.caption("Alergias a remédios ou substâncias que um profissional já confirmou ou que você já teve. "
               "O app confere a lista de remédios com elas e mostra o que vale conferir.")
    opcoes = list(dict.fromkeys(ALERGIAS_COMUNS + perfil.alergias))
    escolha = st.multiselect("Alergias", opcoes, default=perfil.alergias, accept_new_options=True, max_selections=20,
                             placeholder="Escolha ou escreva", key="alg_lista")
    if st.button("Salvar", type="primary", width="stretch", icon=":material/save:", key="alg_salvar"):
        lista = list(dict.fromkeys(a.strip()[:60] for a in escolha if a.strip()))
        try:
            repo.salvar_perfil(alergias=lista)
        except Exception:  # arquivo database/20 ainda não rodado
            st.error("Para guardar alergias, falta rodar no Supabase o arquivo database/20_seguranca_medicamentos.sql.")
            return
        st.session_state["_aviso"] = "Alergias salvas" if lista else "Lista de alergias apagada"
        st.rerun()


@st.dialog("Cuidador")
def editar_cuidador(repo, perfil: Perfil) -> None:
    nome = st.text_input("Nome", value=perfil.cuidador_nome or "", key="cuid_nome")
    relacao = st.text_input("Parentesco ou função", value=perfil.cuidador_relacao or "", placeholder="Ex.: Filha", key="cuid_rel")
    tel = st.text_input("Celular com DDD (WhatsApp)", value=perfil.cuidador_telefone or "",
                        placeholder="(61) 99999-0000", key="cuid_tel")
    if st.button("Salvar", type="primary", width="stretch", key="cuid_salvar"):
        if not nome.strip():
            st.error("Digite o nome do cuidador.")
            return
        repo.salvar_perfil(cuidador_nome=nome.strip(), cuidador_relacao=relacao.strip(), cuidador_telefone=tel.strip())
        st.session_state["_aviso"] = f"{nome.strip()} cadastrado como cuidador"
        st.rerun()
    if perfil.tem_cuidador:
        with st.container(key="perigo_cuid"):
            if st.button("Remover cuidador", width="stretch", key="cuid_rem"):
                repo.salvar_perfil(cuidador_nome=None, cuidador_relacao=None, cuidador_telefone=None)
                st.session_state["_aviso"] = "Cuidador removido"
                st.rerun()
