"""Tela Estoque: quanto resta de cada caixa."""
from __future__ import annotations

import streamlit as st

from core.modelos import Medicamento, Perfil
from core.tempo import hoje
from services.alertas import link_compra, link_whatsapp, msg_estoque
from services.estoque import ordenar_por_urgencia
from ui.componentes import aviso, barra, e, html, selo, titulo_tela
from ui.dialogos import editar_cuidador, editar_medicamento, novo_medicamento

_COR = {"ok": "var(--ok)", "atencao": "var(--amber)", "critico": "var(--bad)"}


def _repor(repo, m: Medicamento) -> None:
    repo.repor_estoque(m.id, m.caixa)
    st.session_state["_aviso"] = f"Nova caixa de {m.nome} adicionada"


def render(repo, perfil: Perfil) -> None:
    titulo_tela("Estoque", "Caixas dos remédios de uso contínuo")
    meds = [Medicamento.de_dict(m) for m in repo.listar_medicamentos()]
    if not meds:
        st.info("Nenhum remédio cadastrado.")
        if st.button("Adicionar remédio", type="primary", width="stretch", key="est_add"):
            novo_medicamento(repo)
        return

    itens = ordenar_por_urgencia(meds)
    n = sum(info.alerta for _, info in itens)
    if n:
        aviso("1 remédio precisa de reposição" if n == 1 else f"{n} remédios precisam de reposição")
    else:
        aviso("Todos os remédios com estoque para mais de 10 dias", "ok", "check")

    for m, info in itens:
        with st.container(key=f"est_{info.nivel}_{m.id.replace('-', '')}"):
            html(f'<div class="dc"><p class="dc-nome" style="margin-top:0!important">{e(m.nome_completo)}</p>'
                 f'<p class="dc-mu" style="margin-bottom:.7rem">{m.estoque} de {m.caixa} na caixa · {m.uso_diario} por dia'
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
            c3.button("Nova caixa", icon=":material/add:", width="stretch", key=f"repor_{m.id}", on_click=_repor, args=(repo, m))
            if c4.button("Editar", icon=":material/edit:", width="stretch", key=f"editar_{m.id}"):
                editar_medicamento(repo, m)
