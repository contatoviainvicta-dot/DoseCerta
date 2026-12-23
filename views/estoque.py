"""Tela Estoque: quanto resta de cada caixa."""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core.modelos import Medicamento, Perfil, plural
from core.tempo import hoje, para_datetime
from services.alertas import link_compra, link_whatsapp, msg_estoque
from services.compras import PERIODOS_COMPRA, ItemCompra, montar_lista, texto_telegram
from services import seguranca
from services import autorizador as az
from services.bulas import AVISO_FONTE, FONTE
from services.estoque import ordenar_por_urgencia
from services.telegram_envio import enviar_mensagem
from services.tratamentos import DIAS_HISTORICO, concluidos, periodo
from ui.componentes import aviso, barra, e, html, selo, titulo_tela
from ui.dialogos import editar_alergias, editar_cuidador, editar_medicamento, novo_medicamento, repetir_tratamento

_COR = {"ok": "var(--ok)", "atencao": "var(--amber)", "critico": "var(--bad)"}


def _repor(repo, m: Medicamento) -> None:
    repo.repor_estoque(m.id, m.caixa)
    st.session_state["_aviso"] = f"Nova caixa de {m.nome} adicionada"


def _token_telegram(repo) -> str | None:
    try:
        return repo.obter_config("telegram_token")
    except Exception:  # arquivo database/05_telegram.sql ainda não rodado
        return None


def _enviar(repo, chat_id: int, texto: str, quem: str) -> None:
    token = _token_telegram(repo)
    if token and enviar_mensagem(token, chat_id, texto):
        st.session_state["_aviso"] = f"Lista enviada para o Telegram {quem}"
    else:
        st.session_state["_erro_compras"] = "Não consegui enviar pelo Telegram agora. Tente de novo em instantes."


def _comprei(repo, itens: list[ItemCompra]) -> None:
    for i in itens:
        repo.repor_estoque(i.med.id, i.unidades)
    st.session_state["_aviso"] = "Estoque atualizado com as caixas compradas"


def _lista_compras(repo, perfil: Perfil, meds: list[Medicamento]) -> None:
    with st.container(key="card_compras"):
        st.subheader("Lista de compras")
        dias = st.segmented_control("Comprar para quantos dias?", PERIODOS_COMPRA, default=30, key="dias_compra",
                                    format_func=lambda d: f"{d} dias", width="stretch") or 30
        dia = hoje()
        itens = montar_lista(meds, dias, dia)
        if not itens:
            html(f'<div class="dc">{selo(f"Nada para comprar nos próximos {dias} dias", "ok")}</div>')
            return
        for i in itens:
            html(f'<div class="dc" style="margin:.35rem 0"><p style="margin:0"><b>{e(i.med.nome_completo)}</b>: '
                 f'{e(i.texto_caixas)}</p><p class="dc-mu" style="margin:0;font-size:.9rem">{e(i.texto_estoque)}</p></div>')
        if erro := st.session_state.pop("_erro_compras", None):
            st.error(erro)

        texto = texto_telegram(perfil, itens, dias, dia)
        token = _token_telegram(repo)
        enviou = False
        if token and perfil.telegram_chat_id:
            st.button("Enviar para meu Telegram", type="primary", width="stretch", icon=":material/send:",
                      key="compras_eu", on_click=_enviar, args=(repo, perfil.telegram_chat_id, texto, "do paciente"))
            enviou = True
        if token and perfil.cuidador_telegram_chat_id:
            quem = perfil.cuidador_primeiro_nome or "do cuidador"
            st.button(f"Enviar para {quem}" if perfil.cuidador_primeiro_nome else "Enviar para o cuidador",
                      type="secondary" if enviou else "primary", width="stretch", icon=":material/send:",
                      key="compras_cuidador", on_click=_enviar,
                      args=(repo, perfil.cuidador_telegram_chat_id, texto, f"de {quem}" if perfil.cuidador_primeiro_nome else "do cuidador"))
            enviou = True
        if not enviou:
            st.caption("Para receber a lista no Telegram, conecte o seu Telegram ou o do cuidador "
                       "na tela **Rede**, no cartão *Lembretes no Telegram*.")
        with st.popover("Já comprei", width="stretch", icon=":material/shopping_cart_checkout:"):
            st.write("Somar ao estoque:")
            for i in itens:
                st.markdown(f"- {i.med.nome_completo}: + {plural(i.unidades, i.med.unidade)}")
            if az.pode(repo, az.GERENCIAR_ESTOQUE):
                st.button("Confirmar compra", type="primary", width="stretch", key="compras_ok",
                          on_click=_comprei, args=(repo, itens))


def _conferir(repo, chave: str, campo: str) -> None:
    try:
        repo.conferir_sinal(chave, (st.session_state.get(campo) or "").strip())
        st.session_state["_aviso"] = "Marcado como conferido"
    except Exception:  # arquivo database/20 ainda não rodado
        st.session_state["_erro_seg"] = ("Para marcar como conferido, falta rodar no Supabase o arquivo "
                                         "database/20_seguranca_medicamentos.sql.")


def _desfazer(repo, chave: str) -> None:
    repo.desfazer_conferencia(chave)
    st.session_state["_aviso"] = "Voltou para a lista de pontos a conferir"


def _trechos(s: seguranca.Sinal) -> None:
    if not s.trechos:
        return
    with st.expander("O que diz a bula oficial (em inglês)"):
        for t in s.trechos:
            st.markdown(f"**{t.fonte}**" + (f" · [abrir bula]({t.link})" if t.link else ""))
            st.markdown(f"> {t.texto}")


def _seguranca(repo, perfil: Perfil, meds: list[Medicamento]) -> None:
    with st.container(key="card_seguranca"):
        st.subheader("Segurança dos medicamentos")
        st.markdown("**Alergias:** " + (", ".join(perfil.alergias) if perfil.alergias else "nenhuma cadastrada"))
        if st.button("Editar alergias" if perfil.alergias else "Cadastrar alergias", icon=":material/edit:",
                     type="tertiary", key="seg_alergias"):
            editar_alergias(repo, perfil)
        with st.spinner("Conferindo os remédios..."):
            res = seguranca.carregar(repo, meds, perfil.alergias)
        if erro := st.session_state.pop("_erro_seg", None):
            st.error(erro)
        n = len(res.pendentes)
        if n:
            html(f'<div class="dc">{selo("1 ponto para conferir com o profissional" if n == 1 else f"{n} pontos para conferir com o profissional", "atencao")}</div>')
        else:
            html(f'<div class="dc">{selo("Nenhum ponto para conferir agora", "ok")}</div>')
        for i, s in enumerate(res.pendentes):
            with st.container(key=f"seg_item_{i}"):
                st.markdown(f"{s.icone} **{s.titulo}**")
                st.markdown(s.texto)
                _trechos(s)
                with st.popover("Já conferi com o profissional", icon=":material/task_alt:", width="stretch"):
                    campo = f"seg_obs_{i}"
                    st.text_input("Observação (opcional)", key=campo, max_chars=300,
                                  placeholder="Ex.: Dra. Ana disse para manter, consulta de 10/01")
                    st.button("Marcar como conferido", type="primary", width="stretch", key=f"seg_ok_{i}",
                              on_click=_conferir, args=(repo, s.chave, campo))
        if res.conferidos:
            with st.expander(f"Já conferidos ({len(res.conferidos)})"):
                for i, s in enumerate(res.conferidos):
                    quando = para_datetime(s.conferido["conferido_em"])
                    obs = s.conferido.get("observacao") or ""
                    st.markdown(f"{s.icone} **{s.titulo}:** {', '.join(s.meds)}  \n"
                                f"Conferido em {quando:%d/%m/%Y}" + (f": {obs}" if obs else ""))
                    st.button("Desfazer", type="tertiary", key=f"seg_desf_{i}", icon=":material/undo:",
                              on_click=_desfazer, args=(repo, s.chave))

        notas = []
        if res.sem_principio:
            notas.append("Sem princípio ativo informado (não conferidos): "
                         + ", ".join(m.nome_completo for m in res.sem_principio)
                         + ". Toque em **Editar** no remédio para preencher.")
        if res.sem_bula:
            notas.append("Sem bula na base da FDA (ex.: remédios não vendidos nos EUA), interações não conferidas: "
                         + ", ".join(res.sem_bula) + ".")
        if res.falhas:
            notas.append("Não consegui consultar a base de bulas agora para: " + ", ".join(res.falhas)
                         + ". Abra esta tela de novo mais tarde.")
        for nota in notas:
            st.caption(nota)
        st.caption(f"Interações e grupos: {FONTE}, em inglês. A lista não é completa: não aparecer nenhum ponto "
                   "não garante que não exista interação. " + AVISO_FONTE + " " + seguranca.AVISO)


def _concluidos(repo, ativos: list[Medicamento]) -> None:
    try:
        terminados = [Medicamento.de_dict(m) for m in repo.tratamentos_concluidos(hoje() - timedelta(days=DIAS_HISTORICO))]
    except Exception:  # coluna "ate" ainda não criada (arquivo 06)
        return
    lista = concluidos(terminados, ativos)
    if not lista:
        return
    with st.container(key="card_concluidos"):
        st.subheader("Tratamentos concluídos")
        st.caption("Remédios com prazo que já terminaram. Se o médico mandar repetir, é só tocar em Repetir.")
        for m in lista:
            html(f'<div class="dc" style="margin-top:.6rem"><p style="margin:0"><b>{e(m.nome_completo)}</b></p>'
                 f'<p class="dc-mu" style="margin:0;font-size:.9rem">{e(periodo(m))}</p></div>')
            if az.pode(repo, az.GERENCIAR_MEDICAMENTOS) and st.button(
                    f"Repetir {m.nome}", icon=":material/replay:", width="stretch", key=f"repetir_{m.id}"):
                repetir_tratamento(repo, m)


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Remédios e estoque", "Caixas, reposição e segurança dos medicamentos")
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    if not meds:
        st.info("Nenhum remédio cadastrado.")
        if az.pode(repo, az.GERENCIAR_MEDICAMENTOS) and st.button("Adicionar remédio", type="primary",
                                                                  width="stretch", key="est_add"):
            novo_medicamento(repo)
        _concluidos(repo, meds)
        return

    itens = ordenar_por_urgencia(meds)
    n = sum(info.alerta for _, info in itens)
    if n:
        aviso("1 remédio precisa de reposição" if n == 1 else f"{n} remédios precisam de reposição")
    else:
        aviso("Todos os remédios com estoque para mais de 10 dias", "ok", "check")

    _seguranca(repo, perfil, meds)
    _lista_compras(repo, perfil, meds)

    for m, info in itens:
        with st.container(key=f"est_{info.nivel}_{m.id.replace('-', '')}"):
            html(f'<div class="dc"><p class="dc-nome" style="margin-top:0!important">{e(m.nome_completo)}</p>'
                 f'<p class="dc-mu" style="margin-bottom:.7rem">{m.estoque} de {m.caixa} na caixa · {_uso(m)}'
                 f'{" · " + e(m.texto_prazo(hoje())) if m.ate else ""}</p>'
                 f'{barra(info.percentual, _COR[info.nivel], fina=True, rotulo="Estoque")}'
                 f'<div style="margin-top:.7rem">{selo(info.texto, info.nivel)}</div></div>')
            if info.alerta:
                c1, c2 = st.columns(2)
                with c1:
                    if perfil.tem_cuidador:
                        st.link_button("Avisar cuidador", width="stretch",
                                       url=link_whatsapp(perfil.cuidador_telefone, msg_estoque(perfil, m, info.dias)))
                    elif st.button("Avisar cuidador", width="stretch", key=f"cuid_{m.id}"):
                        editar_cuidador(repo, perfil)
                with c2:
                    st.link_button("Comprar", type="primary", width="stretch", url=link_compra(m))
            c3, c4 = st.columns(2)
            if az.pode(repo, az.GERENCIAR_ESTOQUE):
                c3.button("Nova caixa", icon=":material/add:", width="stretch", key=f"repor_{m.id}", on_click=_repor,
                          args=(repo, m))
            if az.pode(repo, az.GERENCIAR_MEDICAMENTOS) and c4.button("Editar", icon=":material/edit:",
                                                                      width="stretch", key=f"editar_{m.id}"):
                editar_medicamento(repo, m)

    _concluidos(repo, meds)


def _uso(m) -> str:
    """Quanto usa: por dia (todos os dias) ou por dia de dose + a frequência."""
    if m.diario:
        return f"{m.uso_no_dia} por dia"
    return f"{m.uso_no_dia} por dia de dose · {m.texto_frequencia.lower()}"
