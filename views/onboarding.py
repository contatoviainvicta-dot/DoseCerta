"""Onboarding: configuração inicial guiada, uma decisão por tela (pensado para o celular).

Reaproveita o que já existe: cadastro de remédio (ui/dialogos), alergias, convite (views/compartilhar),
Telegram (views/telegram) e aceite de código. O progresso é da CONTA LOGADA (services/onboarding).
"""
from __future__ import annotations

import streamlit as st

from core.config import NOMES_FONTE, NOMES_PALETA
from core.modelos import Medicamento, Perfil
from core.onboarding import ETAPAS, PERFIS, Estado
from core.tempo import hoje
from data import modo_demonstracao, obter_repositorio
from services import onboarding as servico
from services.autorizador import DESCRICAO, AcessoNegado
from services.contexto import VerificacaoIndisponivel
from services.exemplo import carregar_exemplo
from ui.componentes import barra, chip, e, html, svg
from ui.dialogos import editar_alergias, novo_medicamento
from ui.sessao import sair, usuario_atual
from views import compartilhar, telegram

TEXTO = {   # título e orientação de cada etapa
    "boas_vindas": ("Bem-vindo ao DoseCerta", "Leva uns 3 minutos. Dá para parar e continuar depois."),
    "perfil": ("Como você vai usar o DoseCerta?", "Isso só organiza as próximas telas. Dá para mudar depois."),
    "identificacao": ("Sobre você", "Como as pessoas vão ver você no app."),
    "tratamento": ("Seus remédios", "Cadastre um de cada vez. Dá para tirar foto da receita."),
    "rotina": ("Sua rotina", "Os horários vêm dos remédios. Escolha como quer ser lembrado."),
    "rede": ("Rede de cuidado", "Convide alguém para acompanhar seus remédios pelo celular dele."),
    "telegram": ("Lembretes no Telegram", "Opcional: os lembretes chegam mesmo com o app fechado."),
    "objetivo": ("O que você quer fazer?", "Dá para fazer os dois: comece por um e o outro fica para depois."),
    "codigo": ("Use o código que você recebeu", "A pessoa (ou a instituição) gera o código no app e envia para você."),
    "permissoes": ("O que você pode fazer", "Quem decide é a pessoa acompanhada. Só ela pode mudar isso."),
    "central": ("Central de cuidados", "Todas as pessoas que você acompanha, numa tela só."),
    "conclusao": ("Tudo pronto!", "Veja o resumo. Dá para voltar aqui quando quiser, em Rede."),
}


# ---------- ações (callbacks): a conta é sempre a logada, lida no servidor ----------
def _uid() -> str:
    return (usuario_atual() or {}).get("id", "")


def _fazer(acao, *args) -> None:
    st.session_state.pop("_onb_ok", None)      # o app relê o progresso no próximo clique
    try:
        acao(obter_repositorio(), _uid(), *args)
    except VerificacaoIndisponivel as erro:
        st.session_state["_aviso_erro"] = str(erro)
    except (ValueError, AcessoNegado) as erro:
        st.session_state["_aviso_erro"] = str(erro) or "Não foi possível continuar."


def _salvar_campo(repo, campo: str, chave: str) -> None:
    valor = st.session_state.get(chave)
    if valor is not None:
        repo.salvar_perfil(**{campo: valor.strip() if isinstance(valor, str) else valor})


def _identificar(repo, estado: Estado, perfil: Perfil) -> None:
    nome = (st.session_state.get("onb_nome") or "").strip()
    if not nome:
        st.session_state["_aviso_erro"] = "Digite como podemos te chamar."
        return
    campos = {"nome": nome[:60]}
    if estado.perfil == "paciente" and not perfil.iniciado_em:
        campos["iniciado_em"] = hoje()        # começo do acompanhamento das doses (relatórios contam daqui)
    repo.salvar_perfil(**campos)
    _fazer(servico.avancar, estado)


def _exemplo(repo, estado: Estado, nome: str) -> None:
    carregar_exemplo(repo, nome)
    _fazer(servico.avancar, estado)


def _concluir(estado: Estado, destino: str = "hoje") -> None:
    _fazer(servico.concluir, estado)
    st.session_state["aba"] = destino
    st.query_params["aba"] = destino
    st.session_state["_aviso"] = "Configuração concluída. Bom uso do DoseCerta!"


# ---------- moldura de cada etapa ----------
def _cabecalho(estado: Estado) -> None:
    n, total = estado.progresso
    titulo, texto = TEXTO[estado.etapa_atual]
    pct = round(100 * n / total)
    html(f'<div class="dc dc-titulo" style="margin:.2rem 0 .8rem"><div class="dc-row"><span class="dc-mu" '
         f'style="font-size:.9rem">Etapa {n} de {total}</span><span class="dc-mu" style="font-size:.9rem">'
         f'{e(ETAPAS[estado.etapa_atual][0])}</span></div>{barra(pct, fina=True, rotulo=f"Etapa {n} de {total}")}'
         f'<h1 style="margin:.8rem 0 .25rem">{e(titulo)}</h1><p class="dc-mu" style="margin:0">{e(texto)}</p></div>')
    if st.session_state.get("_onb_etapa_vista") != estado.etapa_atual:    # mudou de etapa: volta ao topo
        st.session_state["_onb_etapa_vista"] = estado.etapa_atual
        st.html("<script>(window.parent.document.querySelector('[data-testid=stMain]')||document.body)"
                ".scrollTo(0,0)</script>", unsafe_allow_javascript=True, width=1)


def _rodape(estado: Estado, continuar: str = "Continuar", acao=None, args=(), pode_pular: bool | None = None,
            pode_voltar: bool = True) -> None:
    opcional = not ETAPAS[estado.etapa_atual][1] if pode_pular is None else pode_pular
    with st.container(key="onb_rodape"):
        st.button(continuar, type="primary", width="stretch", key="onb_continuar", icon=":material/arrow_forward:",
                  icon_position="right", on_click=acao or _fazer, args=args or (servico.avancar, estado))
        with st.container(horizontal=True):
            if pode_voltar and estado.etapa_atual != "boas_vindas":
                st.button("Voltar", width="stretch", key="onb_voltar", icon=":material/arrow_back:",
                          on_click=_fazer, args=(servico.voltar, estado))
            if opcional:
                st.button("Pular", width="stretch", key="onb_pular", icon=":material/skip_next:",
                          on_click=lambda: _fazer(servico.avancar, estado, True))
        if estado.obrigatorias_feitas and estado.etapa_atual != "conclusao":
            st.button("Continuar depois", type="tertiary", width="stretch", key="onb_depois",
                      icon=":material/schedule:", on_click=_fazer, args=(servico.adiar, estado),
                      help="Você já pode usar o app. O Início mostra como voltar para cá.")


# ---------- etapas ----------
def _boas_vindas(estado: Estado) -> None:
    itens = [("sino", "Lembra a hora de cada remédio, no app e no Telegram."),
             ("capsula", "Conta as caixas e avisa antes de acabar."),
             ("coracao", "Família e cuidadores acompanham pelo celular deles, com a sua permissão.")]
    with st.container(key="card_onb_boas_vindas"):
        html("".join(f'<div class="dc" style="display:flex;gap:.75rem;align-items:center;margin:.35rem 0">'
                     f'<span class="dc-onb-ico">{svg(i, 22, 2.2)}</span><p style="margin:0">{e(t)}</p></div>'
                     for i, t in itens))
    if st.session_state.get("_convite"):
        st.info("Você recebeu um convite. Ele aparece para você confirmar durante a configuração: na etapa "
                "**Código de convite** (familiar ou profissional) ou **Rede de cuidado** (paciente).",
                icon=":material/mail:")
    _rodape(estado, "Começar")
    st.button("Sair da conta", type="tertiary", width="stretch", icon=":material/logout:", key="onb_sair",
              on_click=sair)


def _perfil(estado: Estado) -> None:
    icones = {"paciente": "pilula", "familiar": "coracao", "profissional": "estrela"}
    for chave, (titulo, texto) in PERFIS.items():
        escolhido = estado.perfil == chave
        with st.container(key=f"card_onb_perfil_{chave}"):
            html(f'<div class="dc" style="display:flex;gap:.75rem;align-items:flex-start">'
                 f'<span class="dc-onb-ico">{svg(icones[chave], 22, 2.2)}</span><div><p style="margin:0;font-weight:700;'
                 f'font-size:1.1rem">{e(titulo)} {chip("escolhido", "ok") if escolhido else ""}</p>'
                 f'<p class="dc-mu" style="margin:.15rem 0 0">{e(texto)}</p></div></div>')
            st.button("Escolher" if not escolhido else "Continuar com este", width="stretch",
                      type="primary" if escolhido else "secondary", key=f"onb_perfil_{chave}",
                      on_click=_fazer, args=(servico.escolher_perfil, estado, chave))
    st.caption("A escolha não libera dados de ninguém: quem acompanha só vê o que o paciente permitir.")
    with st.container(horizontal=True):
        st.button("Voltar", width="stretch", key="onb_voltar", icon=":material/arrow_back:",
                  on_click=_fazer, args=(servico.voltar, estado))


def _identificacao(estado: Estado, repo, perfil: Perfil) -> None:
    with st.container(key="card_onb_identificacao"):
        st.text_input("Como podemos te chamar?", value=perfil.nome, key="onb_nome", max_chars=60,
                      placeholder="Seu nome")
        if estado.perfil == "paciente":
            st.segmented_control("Tamanho do texto", list(NOMES_FONTE), format_func=NOMES_FONTE.get,
                                 default=perfil.fonte, key="onb_fonte", width="stretch",
                                 on_change=_salvar_campo, args=(repo, "fonte", "onb_fonte"))
            st.segmented_control("Cores", list(NOMES_PALETA), format_func=NOMES_PALETA.get, default=perfil.paleta,
                                 key="onb_paleta", width="stretch",
                                 on_change=_salvar_campo, args=(repo, "paleta", "onb_paleta"))
            rot = f"Alergias: {', '.join(perfil.alergias)}" if perfil.alergias else "Tenho alergia a algum remédio (opcional)"
            if st.button(rot, width="stretch", key="onb_alergias", icon=":material/warning:"):
                editar_alergias(repo, perfil)
    _rodape(estado, acao=_identificar, args=(repo, estado, perfil))


def _tratamento(estado: Estado, repo, perfil: Perfil) -> None:
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    with st.container(key="card_onb_tratamento"):
        if meds:
            html("".join(f'<p class="dc" style="margin:.3rem 0"><b>{e(m.nome_completo)}</b><br>'
                         f'<span class="dc-mu" style="font-size:.9rem">{e(", ".join(m.horarios))}</span></p>'
                         for m in meds))
        else:
            st.write("Nenhum remédio ainda.")
        if st.button("Adicionar remédio" if not meds else "Adicionar outro remédio", width="stretch",
                     type="secondary" if meds else "primary", key="onb_add_med", icon=":material/add:"):
            novo_medicamento(repo)
    if not meds:
        st.button("Só quero conhecer o app (dados de exemplo)", type="tertiary", width="stretch", key="onb_exemplo",
                  on_click=_exemplo, args=(repo, estado, perfil.nome))
    _rodape(estado, "Continuar" if meds else "Cadastro depois",
            args=(servico.avancar, estado, not meds), pode_pular=False)


def _rotina(estado: Estado, repo, perfil: Perfil) -> None:
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    with st.container(key="card_onb_rotina"):
        if meds:
            horas = sorted({h for m in meds for h in m.horarios})
            html('<p class="dc" style="margin:0 0 .3rem"><b>Horários do dia</b></p><p class="dc">'
                 + " ".join(chip(h) for h in horas) + "</p>")
            st.caption("Para mudar um horário, toque no remédio na tela Estoque.")
        else:
            st.caption("Quando você cadastrar remédios, os horários aparecem aqui.")
        for campo, rotulo, ajuda in (
                ("alerta_sonoro", "Alerta sonoro insistente", "Toca de novo a cada 5 min até você confirmar"),
                ("lembrete_agua", "Lembrete de beber água", "Um copo a cada 2 horas, das 8h às 20h")):
            st.toggle(rotulo, value=getattr(perfil, campo), key=f"onb_{campo}",
                      on_change=_salvar_campo, args=(repo, campo, f"onb_{campo}"))
            st.caption(ajuda)
    _rodape(estado)


def _rede(estado: Estado) -> None:
    if pendente := st.session_state.get("_convite"):    # ex.: código de paciente de uma instituição
        compartilhar.cartao_convite(pendente)
    with st.container(key="card_onb_rede"):
        compartilhar.bloco_convite(usuario_atual() or {})
        st.caption("Você pode convidar mais pessoas e ajustar o que cada uma pode fazer em Rede › Conta compartilhada.")
    _rodape(estado)


def _telegram(estado: Estado, repo, perfil: Perfil) -> None:
    if modo_demonstracao():
        st.info("No modo demonstração o Telegram não funciona. Você pode conectar depois, em Rede.")
    else:
        telegram.render(repo, perfil)
    _rodape(estado)


def _acompanhados() -> list[dict]:
    """Quem a conta logada acompanha, com papel e permissões conferidos no banco (só leitura)."""
    return servico.acompanhados(obter_repositorio(), _uid())


def _virar_paciente(repo, estado: Estado, perfil: Perfil) -> None:
    if not perfil.iniciado_em:
        repo.salvar_perfil(iniciado_em=hoje())     # começo do acompanhamento das doses (relatórios contam daqui)
    _fazer(servico.virar_paciente, estado)


def _objetivo(estado: Estado, repo, perfil: Perfil) -> None:
    opcoes = [("acompanhar", "coracao", "Acompanhar uma pessoa", "Tenho (ou vou receber) um código de convite."),
              ("meus", "pilula", "Cuidar dos meus remédios", "Lembretes e controle das caixas na minha conta.")]
    for chave, icone, titulo, texto in opcoes:
        with st.container(key=f"card_onb_objetivo_{chave}"):
            html(f'<div class="dc" style="display:flex;gap:.75rem;align-items:flex-start">'
                 f'<span class="dc-onb-ico">{svg(icone, 22, 2.2)}</span><div><p style="margin:0;font-weight:700;'
                 f'font-size:1.1rem">{e(titulo)}</p><p class="dc-mu" style="margin:.15rem 0 0">{e(texto)}</p></div></div>')
            if chave == "acompanhar":
                st.button("Escolher", width="stretch", type="primary", key="onb_obj_acompanhar",
                          on_click=_fazer, args=(servico.avancar, estado))
            else:
                st.button("Escolher", width="stretch", key="onb_obj_meus",
                          on_click=_virar_paciente, args=(repo, estado, perfil))
    st.caption("Escolheu cuidar dos seus remédios? Você ainda pode usar um código depois, em Rede › Conta compartilhada.")
    st.button("Voltar", width="stretch", key="onb_voltar", icon=":material/arrow_back:",
              on_click=_fazer, args=(servico.voltar, estado))


def _codigo(estado: Estado) -> None:
    pessoas = _acompanhados() if estado.perfil == "familiar" else []
    with st.container(key="card_onb_codigo"):
        if pessoas:
            html('<p class="dc" style="margin:0 0 .3rem"><b>Você já acompanha</b></p><p class="dc">'
                 + " ".join(chip(x["nome"], "ok") for x in pessoas) + "</p>")
        if pendente := st.session_state.get("_convite"):    # veio pelo link: confirma antes de aceitar
            compartilhar.cartao_convite(pendente)
        else:
            if pessoas:
                st.caption("Vai acompanhar mais alguém? Digite o outro código.")
            compartilhar.form_codigo("onboarding")
    if estado.perfil == "familiar":
        if pessoas:
            _rodape(estado, pode_pular=False)
        else:
            st.button("Ainda não tenho código", type="primary", width="stretch", key="onb_sem_codigo",
                      icon=":material/schedule:", on_click=_fazer, args=(servico.pular_ate, estado, "conclusao"),
                      help="Quando receber o código, use em Rede › Conta compartilhada.")
            st.button("Voltar", width="stretch", key="onb_voltar", icon=":material/arrow_back:",
                      on_click=_fazer, args=(servico.voltar, estado))
        return
    _rodape(estado, "Já usei o código" if estado.etapa_atual == "codigo" else "Continuar")
    st.button("Ainda não tenho código", type="tertiary", width="stretch", key="onb_sem_codigo",
              on_click=lambda: _fazer(servico.avancar, estado, True))


def _permissoes(estado: Estado) -> None:
    pessoas = _acompanhados()
    if not pessoas:
        st.info("Você ainda não acompanha ninguém. Quando alguém liberar o acesso, aparece aqui o que você pode fazer.")
    for i, x in enumerate(pessoas):
        with st.container(key=f"card_onb_perm_{i}"):
            pode = [texto for p, texto in DESCRICAO.items() if p in x["permissoes"]]   # ordem fixa
            html(f'<p class="dc" style="margin:0"><b>{e(x["nome"])}</b> · {e(compartilhar._papel_nome(x["papel"]))}</p>'
                 + (f'<p class="dc" style="margin:.4rem 0 0">{" ".join(chip(t) for t in pode)}</p>' if pode else
                    '<p class="dc dc-mu" style="margin:.4rem 0 0">Por enquanto, nenhuma ação liberada.</p>'))
    if pessoas:
        st.caption("Alguma coisa que você precisa fazer não está aqui? Peça para a pessoa liberar em "
                   "Rede › Conta compartilhada, no celular dela.")
    _rodape(estado)


def _central(estado: Estado) -> None:
    pessoas = _acompanhados()
    passos = [("dashboard", "Toque em **Central** no topo da tela para ver todo mundo junto: doses do dia, atrasos, "
                            "estoque e consultas."),
              ("swap_horiz", "Para abrir uma pessoa, escolha o nome no topo ou toque em **Abrir** na Central."),
              ("history", "Tudo o que você registra fica com o seu nome, para a família saber quem fez o quê.")]
    with st.container(key="card_onb_central"):
        for icone, texto in passos:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f":material/{icone}:")
                st.markdown(texto)
        if pessoas:
            html('<p class="dc" style="margin:.4rem 0 0">' + " ".join(chip(x["nome"]) for x in pessoas) + "</p>")
    _rodape(estado)


def _conclusao(estado: Estado, perfil: Perfil) -> None:
    feitas = [ETAPAS[x][0] for x in estado.roteiro if not ETAPAS[x][1] and x in estado.concluidas]
    depois = [x for x in estado.pendentes]
    with st.container(key="card_onb_conclusao"):
        html(f'<p class="dc" style="margin:0"><b>{e(perfil.nome or "Sua conta")}</b> · '
             f'{e(PERFIS[estado.perfil][0])}</p>')
        if feitas:
            html('<p class="dc" style="margin:.5rem 0 0">' + " ".join(chip(f, "ok") for f in feitas) + "</p>")
        pessoas = _acompanhados() if estado.perfil == "familiar" else []
        if estado.perfil == "familiar":
            html('<p class="dc" style="margin:.5rem 0 0">' + (
                "Você acompanha: " + ", ".join(e(x["nome"]) for x in pessoas) if pessoas else
                "Você ainda não acompanha ninguém. Quando receber o código, use em Rede › Conta compartilhada.")
                + "</p>")
            if not pessoas:      # sem ninguém, rever permissões ou a Central não ajuda: só o código
                depois = [x for x in depois if x == "codigo"]
        if depois:
            st.caption("Ficou para depois. Dá para fazer agora ou mais tarde, em Rede › Configuração inicial:")
            for x in depois:
                st.button(f"Fazer agora: {ETAPAS[x][0]}", width="stretch", key=f"onb_ir_{x}",
                          icon=":material/undo:", on_click=_fazer, args=(servico.retomar, estado, x))
    if pessoas:                     # familiar: termina na Central, com todos que acompanha
        st.button("Abrir a Central", type="primary", width="stretch", key="onb_concluir", icon=":material/dashboard:",
                  on_click=_concluir, args=(estado, "central"))
    else:
        st.button("Ir para o Início", type="primary", width="stretch", key="onb_concluir", icon=":material/home:",
                  on_click=_concluir, args=(estado,))
    st.button("Voltar", width="stretch", key="onb_voltar", icon=":material/arrow_back:",
              on_click=_fazer, args=(servico.voltar, estado))


def render(estado: Estado, repo, perfil: Perfil) -> None:
    """`repo` e `perfil` são sempre da conta logada (nunca de um paciente acompanhado)."""
    if erro := st.session_state.pop("_aviso_erro", None):
        st.error(erro, icon=":material/error:")
    _cabecalho(estado)
    etapa = estado.etapa_atual
    if etapa == "boas_vindas":
        _boas_vindas(estado)
    elif etapa == "perfil" or not estado.perfil:
        _perfil(estado)
    elif etapa == "identificacao":
        _identificacao(estado, repo, perfil)
    elif etapa == "tratamento":
        _tratamento(estado, repo, perfil)
    elif etapa == "rotina":
        _rotina(estado, repo, perfil)
    elif etapa == "rede":
        _rede(estado)
    elif etapa == "telegram":
        _telegram(estado, repo, perfil)
    elif etapa == "objetivo":
        _objetivo(estado, repo, perfil)
    elif etapa == "codigo":
        _codigo(estado)
    elif etapa == "permissoes":
        _permissoes(estado)
    elif etapa == "central":
        _central(estado)
    else:
        _conclusao(estado, perfil)


def cartao_continuar(estado: Estado) -> None:
    """No Início: quem tocou em 'Continuar depois' vê como voltar para a configuração."""
    n, total = estado.progresso
    with st.container(key="card_onb_continuar"):
        html(f'<p class="dc" style="margin:0"><b>Continue a configuração</b> · etapa {n} de {total}<br>'
             f'<span class="dc-mu" style="font-size:.9rem">Falta: {e(", ".join(ETAPAS[x][0] for x in estado.pendentes) or "concluir")}'
             f'</span></p>')
        st.button("Continuar configuração", width="stretch", key="onb_retomar", icon=":material/play_arrow:",
                  on_click=_fazer, args=(servico.retomar, estado))


def inicio_sem_tratamento(estado: Estado, contas: list[dict]) -> None:
    """Início da conta de quem só acompanha outras pessoas (sem remédios próprios)."""
    from ui.sessao import trocar_conta
    outras = [c for c in contas if not c.get("propria")]
    with st.container(key="card_onb_acompanhante"):
        st.subheader("Sua conta")
        st.write("Você não tem remédios cadastrados na sua conta.")
        for c in outras:
            st.button(f"Abrir {c['nome']}", width="stretch", key=f"onb_abrir_{c['id'][:8]}",
                      icon=":material/arrow_forward:", on_click=trocar_conta, args=(c["id"],))
        if not outras:
            st.caption("Quando alguém liberar o acesso, a pessoa aparece aqui e no topo da tela.")
    with st.expander("Usar um código de convite", icon=":material/key:"):
        compartilhar.form_codigo("acompanhante")
    st.button("Quero cadastrar meus remédios também", width="stretch", key="onb_virar_paciente",
              icon=":material/medication:", on_click=_fazer, args=(servico.retomar, estado, "perfil"))


def cartao_rever(usuario_id: str) -> None:
    """Na Rede (conta própria): reabrir a configuração inicial para fazer o que ficou para depois."""
    try:
        estado = servico.carregar(obter_repositorio(), usuario_id, True, True)
    except VerificacaoIndisponivel:
        return
    if estado is None:                  # arquivo database/31 ainda não rodado
        return
    with st.container(key="card_onb_rever"):
        st.subheader("Configuração inicial")
        if estado.origem == "legado":
            st.caption("Rever o passo a passo do começo: perfil, remédios, rotina, rede e Telegram.")
        elif estado.pendentes:
            st.caption("Ficou para depois: " + ", ".join(ETAPAS[x][0] for x in estado.pendentes) + ".")
        else:
            st.caption("Tudo feito. Dá para rever quando quiser.")
        alvo = estado.pendentes[0] if estado.pendentes and estado.origem != "legado" else "perfil"
        st.button("Abrir configuração inicial", width="stretch", key="onb_rever", icon=":material/tune:",
                  on_click=_fazer, args=(servico.retomar, estado, alvo))
