"""Cartão "Lembretes no Telegram" da tela Rede: conectar paciente e cuidador."""
from __future__ import annotations

import secrets

import streamlit as st

from core.modelos import Perfil
from services.alertas import link_whatsapp
from ui.componentes import chip, e, html


def _nome_do_robo(repo) -> str | None:
    try:
        return (repo.obter_config("telegram_bot") or "").lstrip("@").strip() or None
    except Exception:  # arquivo database/05_telegram.sql ainda não foi rodado
        return None


def _codigo(repo, perfil: Perfil, campo: str, letra: str) -> str:
    """Código de uso único que vai no link; o robô troca ele pelo número do chat."""
    atual = getattr(perfil, campo)
    if atual:
        return atual
    novo = letra + secrets.token_hex(8)
    repo.salvar_perfil(**{campo: novo})
    return novo


def _desconectar(repo, campo: str) -> None:
    repo.salvar_perfil(**{campo: None})
    st.session_state["_aviso"] = "Telegram desconectado"


def _salvar_toggle(repo) -> None:
    repo.salvar_perfil(lembrete_telegram=bool(st.session_state.get("tg_lembrete_telegram")))


def render(repo, perfil: Perfil) -> None:
    with st.container(key="card_telegram"):
        st.subheader("Lembretes no Telegram")
        robo = _nome_do_robo(repo)
        if not robo:
            st.caption("Ainda não configurado. O passo a passo está no arquivo database/05_telegram.sql.")
            return

        # ---- paciente ----
        if perfil.telegram_chat_id:
            html(f'<div class="dc">{chip("Conectado", "ok")}</div>')
            st.toggle("Receber lembretes no Telegram", value=perfil.lembrete_telegram, key="tg_lembrete_telegram",
                      on_change=_salvar_toggle, args=(repo,))
            st.caption("Chega na hora de cada dose, com o botão \"Tomei\". Repete depois de 30 minutos. "
                       "No Telegram, envie **/hoje** para ver as doses do dia, **/compras** para a lista de compras "
                       "e **/agua** para marcar um copo de água.")
            st.button("Desconectar meu Telegram", width="stretch", key="tg_desc", icon=":material/link_off:",
                      on_click=_desconectar, args=(repo, "telegram_chat_id"))
        else:
            st.write("Receba o lembrete no celular **mesmo com o app fechado** e marque a dose com um toque.")
            codigo = _codigo(repo, perfil, "telegram_codigo", "p")
            st.link_button("Conectar meu Telegram", url=f"https://t.me/{robo}?start={codigo}", type="primary",
                           width="stretch", icon=":material/send:")
            st.caption("Toque no botão acima e, no Telegram, em **Iniciar**. A confirmação chega lá em até "
                       "1 minuto. Depois volte aqui e toque em **Atualizar**.")
            st.button("Atualizar", width="stretch", key="tg_atualizar", icon=":material/refresh:")

        # ---- cuidador ----
        if not perfil.tem_cuidador:
            return
        st.divider()
        quem = e(perfil.cuidador_primeiro_nome)
        if perfil.cuidador_telegram_chat_id:
            html(f'<p class="dc"><b>{quem}</b> recebe no Telegram os avisos de dose atrasada e de remédio acabando.</p>')
            st.button(f"Desconectar {perfil.cuidador_primeiro_nome}", width="stretch", key="tg_desc_cuid",
                      icon=":material/link_off:", on_click=_desconectar, args=(repo, "cuidador_telegram_chat_id"))
        else:
            html(f'<p class="dc"><b>{quem}</b> também pode receber no Telegram um aviso quando uma dose atrasar '
                 f'mais de 1 hora.</p>')
            link = f"https://t.me/{robo}?start={_codigo(repo, perfil, 'cuidador_telegram_codigo', 'c')}"
            convite = (f"Olá, {perfil.cuidador_primeiro_nome}! Para receber os avisos do remédio de "
                       f"{perfil.nome or 'quem você cuida'} pelo Telegram, toque neste link e depois em Iniciar: {link}")
            st.link_button(f"Enviar convite para {perfil.cuidador_primeiro_nome} (WhatsApp)", width="stretch",
                           url=link_whatsapp(perfil.cuidador_telefone, convite), icon=":material/share:")
            st.caption("Ou copie o link e mande como preferir:")
            st.code(link, language=None)
