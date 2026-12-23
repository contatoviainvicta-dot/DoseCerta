"""Tela Rede de Apoio: cuidador, alertas, aparência e dados."""
from __future__ import annotations

import streamlit as st

from core.config import NOMES_FONTE, NOMES_PALETA
from core.modelos import Perfil
from data import modo_demonstracao
from services import autorizador as az
from services.alertas import link_whatsapp, telefone_internacional
from services.exemplo import carregar_exemplo
from ui.componentes import chip, e, html, svg, titulo_tela
from ui.dialogos import editar_cuidador
from services.autenticacao import SENHA_MINIMA, ErroConta, desconectar_outros, trocar_senha
from ui.sessao import conta_ativa, sair, token_atual, usuario_atual
from views import auditoria, compartilhar, onboarding, organizacao, plataforma, telegram


def _salvar(repo, campo: str, chave: str) -> None:
    valor = st.session_state.get(chave)
    if valor is not None:
        repo.salvar_perfil(**{campo: valor.strip() if isinstance(valor, str) else valor})


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Rede de cuidados", "Quem cuida junto com você",
                f'<span class="dc-prem">{svg("estrela", 18)}Premium</span>')
    ativa = conta_ativa()
    propria = ativa.get("propria", True)
    if not propria:
        st.info(f"Você está acompanhando **{ativa['nome']}**. As mudanças desta tela valem para a conta dela. "
                "Para voltar aos seus remédios, escolha **Minha conta** no topo.", icon=":material/group:")

    if az.pode(repo, az.GERENCIAR_CUIDADORES):        # contato do cuidador: só quem gerencia cuidadores
        with st.container(key="card_cuidador"):
            html('<p class="dc dc-mu"><b>Cuidador conectado</b></p>')
            if perfil.tem_cuidador:
                iniciais = "".join(p[0] for p in (perfil.cuidador_nome or "").split()[:2]).upper()
                ativo = perfil.alerta_cuidador
                html(f'<div class="dc" style="display:flex;gap:.9rem;align-items:center"><div class="dc-avatar" aria-hidden="true">{e(iniciais)}</div>'
                     f'<div><p style="font-weight:700;font-size:1.3rem;line-height:1.2">{e(perfil.cuidador_nome)}</p>'
                     f'<p class="dc-mu">{e(perfil.cuidador_relacao or "Cuidador")}{" · " + e(perfil.cuidador_telefone) if perfil.cuidador_telefone else ""}</p>'
                     f'<div style="margin-top:.35rem">{chip("Recebe alertas" if ativo else "Alertas pausados", "ok" if ativo else "")}</div></div></div>')
                regra = (f"Se uma dose atrasar mais de 1 hora, o DoseCerta mostra um botão para avisar "
                         f"{perfil.cuidador_primeiro_nome} pelo WhatsApp." if ativo
                         else f"Os alertas para {perfil.cuidador_primeiro_nome} estão desligados.")
                html(f'<div class="dc dc-aviso ok" style="font-weight:400;color:var(--ink)">{svg("sino")}<p>{e(regra)}</p></div>')
                c1, c2 = st.columns(2)
                tel = telefone_internacional(perfil.cuidador_telefone)
                if tel:
                    c1.link_button("Ligar", type="primary", width="stretch", url=f"tel:+{tel}", icon=":material/call:")
                (c2 if tel else c1).link_button("Mensagem", width="stretch",
                                                url=link_whatsapp(perfil.cuidador_telefone, f"Olá, {perfil.cuidador_primeiro_nome}!"))
                if st.button("Editar cuidador", width="stretch", icon=":material/edit:", key="cuid_editar"):
                    editar_cuidador(repo, perfil)
            else:
                st.write("Cadastre um familiar ou cuidador para avisá-lo quando uma dose atrasar ou um remédio estiver acabando.")
                if st.button("Cadastrar cuidador", type="primary", width="stretch", key="cuid_novo"):
                    editar_cuidador(repo, perfil)

    if propria:
        telegram.render(repo, perfil)

    with st.container(key="card_alertas"):
        st.subheader("Alertas e lembretes")
        for campo, rotulo, ajuda in [
            *([("alerta_cuidador", "Avisar cuidador", "Se uma dose atrasar mais de 1 hora")]
              if az.pode(repo, az.GERENCIAR_CUIDADORES) else []),
            ("alerta_sonoro", "Alerta sonoro insistente", "Toca de novo a cada 5 min até confirmar"),
            ("lembrete_agua", "Lembrete de hidratação", "Um copo de água a cada 2 horas, das 8h às 20h. "
             "Mostra o contador de copos na tela Hoje e, com o Telegram conectado, avisa por lá também"),
        ]:
            st.toggle(rotulo, value=getattr(perfil, campo), key=f"tg_{campo}", on_change=_salvar, args=(repo, campo, f"tg_{campo}"))
            st.caption(ajuda)
        st.caption("No app, os lembretes tocam enquanto o DoseCerta estiver aberto. Pelo Telegram, chegam mesmo com o app fechado.")

    with st.container(key="card_aparencia"):
        st.subheader("Aparência")
        st.segmented_control("Tamanho do texto", list(NOMES_FONTE), format_func=NOMES_FONTE.get, default=perfil.fonte,
                             key="sg_fonte", width="stretch", on_change=_salvar, args=(repo, "fonte", "sg_fonte"))
        st.segmented_control("Cores", list(NOMES_PALETA), format_func=NOMES_PALETA.get, default=perfil.paleta,
                             key="sg_paleta", width="stretch", on_change=_salvar, args=(repo, "paleta", "sg_paleta"))
        st.text_input("Seu nome", value=perfil.nome, key="tx_nome", on_change=_salvar, args=(repo, "nome", "tx_nome"))

    compartilhar.render(ativa)
    if propria and not modo_demonstracao():
        organizacao.cartao()
        plataforma.cartao()
    if propria:
        onboarding.cartao_rever((usuario_atual() or {}).get("id", ""))

    if not propria:
        _sua_conta(repo)
        return

    with st.container(key="card_dados"):
        st.subheader("Seus dados")
        if modo_demonstracao():
            st.warning("Modo demonstração: o Supabase não está configurado, então os dados somem ao fechar a página.")
        else:
            st.caption("Guardados no seu banco Supabase.")
        c1, c2 = st.columns(2)
        with c1.popover("Carregar exemplo", width="stretch"):
            st.write("Seus dados atuais serão trocados por dados de exemplo.")
            if st.button("Carregar", type="primary", width="stretch", key="conf_exemplo"):
                carregar_exemplo(repo, perfil.nome)
                st.session_state["aba"] = "hoje"
                st.rerun()
        with c2.popover("Apagar tudo", width="stretch"):
            st.write("Remédios, histórico, sinais vitais e cuidador desta conta serão apagados. "
                     "Não dá para desfazer.")
            with st.container(key="perigo_apagar"):
                if st.button("Apagar tudo", width="stretch", key="conf_apagar"):
                    repo.apagar_tudo()
                    st.session_state["aba"] = "hoje"
                    st.rerun()

    _sua_conta(repo)


def _sua_conta(repo) -> None:
    with st.container(key="card_conta"):
        st.subheader("Sua conta")
        usuario = usuario_atual() or {}
        html(f'<p class="dc dc-mu">Você entrou como <b style="color:var(--ink)">{e(usuario.get("email", ""))}</b></p>')
        if not modo_demonstracao():
            auditoria.da_conta()
        with st.popover("Trocar senha", width="stretch", icon=":material/key:"):
            with st.form("form_trocar_senha", border=False, clear_on_submit=True):
                atual = st.text_input("Senha atual", type="password", autocomplete="current-password")
                nova = st.text_input(f"Senha nova (mínimo {SENHA_MINIMA} caracteres)", type="password",
                                     autocomplete="new-password")
                confirmacao = st.text_input("Repita a senha nova", type="password", autocomplete="new-password")
                if st.form_submit_button("Salvar senha nova", type="primary", width="stretch"):
                    try:
                        trocar_senha(repo, usuario.get("email", ""), atual, nova, confirmacao, token_atual())
                    except ErroConta as erro:
                        st.error(str(erro))
                    else:
                        st.success("Senha trocada. Os outros aparelhos foram desconectados.")
        if st.button("Desconectar outros aparelhos", width="stretch", icon=":material/devices:", key="desc_outros",
                     help="Use se entrou no celular ou computador de outra pessoa"):
            desconectar_outros(repo, usuario.get("id", ""), token_atual())
            st.toast("Pronto: só este aparelho continua conectado.", icon=":material/check_circle:")
        st.button("Sair da conta", width="stretch", icon=":material/logout:", key="sair", on_click=sair)
        st.caption("Este aparelho continua conectado por 30 dias." if token_atual()
                   else "Para entrar de novo, use o mesmo e-mail e senha.")
