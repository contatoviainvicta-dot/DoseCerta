"""Histórico de acessos (fase 5): a lista mostrada na conta do paciente e no painel da instituição."""
from __future__ import annotations

import streamlit as st

from core.config import FUSO
from core.tempo import agora
from data import obter_repositorio
from services import auditoria
from services.autenticacao import ErroConta
from ui.componentes import chip, e, html
from ui.sessao import usuario_atual


def _lista(registros: list[auditoria.Registro]) -> None:
    if not registros:
        st.caption(f"Nada nos últimos {auditoria.DIAS} dias.")
        return
    hoje = agora().astimezone(FUSO).date()
    for r in registros[:60]:
        q = r.quando.astimezone(FUSO)
        dia = "hoje" if q.date() == hoje else q.strftime("%d/%m")
        selo = chip(auditoria.ROTULO_RESULTADO[r.resultado], auditoria.TOM[r.resultado]) if r.resultado != "permitido" else ""
        html(f'<p class="dc" style="margin:.35rem 0;line-height:1.35"><span class="dc-mu" style="font-size:.85rem">'
             f'{e(dia)} {q:%H:%M}</span> · <b>{e(r.quem)}</b> {e(r.texto)} {selo}</p>')
    if len(registros) > 60:
        st.caption(f"Mostrando os 60 mais recentes de {len(registros)}.")


def da_conta() -> None:
    """Para o próprio usuário: o que outras pessoas fizeram ou tentaram na conta dele."""
    eu = (usuario_atual() or {}).get("id")
    with st.expander("Atividade de outras pessoas na sua conta"):
        try:
            registros = auditoria.da_conta(obter_repositorio(), eu, eu)
        except ErroConta as erro:
            st.caption(str(erro))
            return
        except Exception:   # arquivo database/24 ainda não rodado
            st.caption("Ainda não configurado: rode o arquivo database/24_auditoria.sql no Supabase.")
            return
        _lista(registros)
        st.caption("Mostra quem acompanha sua conta, mudanças de permissão e tentativas bloqueadas. "
                   "Doses e registros de saúde ficam em Dados › Quem registrou.")


def da_instituicao(org_id: str) -> None:
    with st.expander("Atividade da instituição"):
        try:
            registros = auditoria.da_instituicao(obter_repositorio(), (usuario_atual() or {}).get("id"), org_id)
        except ErroConta as erro:
            st.caption(str(erro))
            return
        _lista(registros)
        st.caption("Ações de administração e tentativas bloqueadas. Nenhum dado de saúde aparece aqui.")
