"""Janelas de cadastro: remédio (digitar ou escanear receita) e cuidador."""
from __future__ import annotations

from datetime import time

import streamlit as st

from core.config import HORARIOS_PADRAO, INSTRUCOES, UNIDADES
from core.modelos import Medicamento, Perfil
from core.tempo import hoje


def _hora(txt: str) -> time:
    h, m = map(int, txt.split(":"))
    return time(h, m)


def _formulario_medicamento(repo, med: Medicamento | None) -> None:
    p = f"f_{med.id if med else 'novo'}_"
    nome = st.text_input("Nome do remédio", value=med.nome if med else "", placeholder="Ex.: Losartana", key=p + "nome")
    c1, c2 = st.columns(2)
    dose = c1.text_input("Dosagem", value=med.dose if med else "", placeholder="50mg", key=p + "dose")
    qtd = c2.number_input("Quantos por vez", 1, 10, value=med.qtd_por_dose if med else 1, key=p + "qtd")
    unidade = st.segmented_control("Tipo", UNIDADES, default=med.unidade if med else "comprimido",
                                   key=p + "un", width="stretch")
    atuais = med.horarios if med else []
    vezes = st.number_input("Quantas vezes por dia?", 1, 6, value=max(1, len(atuais)), key=p + "vezes")
    horarios = []
    colunas = st.columns(2)
    for i in range(int(vezes)):
        padrao = atuais[i] if i < len(atuais) else HORARIOS_PADRAO[i]
        t = colunas[i % 2].time_input(f"{i + 1}º horário", value=_hora(padrao), step=300, key=p + f"h{i}")
        horarios.append(t.strftime("%H:%M"))
    opcoes = INSTRUCOES + ([med.instrucao] if med and med.instrucao and med.instrucao not in INSTRUCOES else [])
    instr = st.selectbox("Instrução", opcoes, index=opcoes.index(med.instrucao) if med and med.instrucao in opcoes else None,
                         placeholder="Escolha ou escreva", accept_new_options=True, key=p + "instr")
    c3, c4 = st.columns(2)
    estoque = c3.number_input("Tenho em casa", 0, 9999, value=med.estoque if med else 30, key=p + "est")
    caixa = c4.number_input("Vêm na caixa", 1, 9999, value=med.caixa if med else 30, key=p + "cx")

    if st.button("Salvar remédio", type="primary", width="stretch", icon=":material/save:", key=p + "salvar"):
        if not nome.strip():
            st.error("Digite o nome do remédio.")
            return
        dados = {"nome": nome.strip(), "dose": dose.strip(), "unidade": unidade or "comprimido",
                 "qtd_por_dose": int(qtd), "horarios": sorted(set(horarios)), "instrucao": (instr or "").strip(),
                 "estoque": int(estoque), "caixa": int(caixa)}
        if med:
            repo.atualizar_medicamento(med.id, dados)
            st.session_state["_aviso"] = f"{dados['nome']} atualizado"
        else:
            repo.criar_medicamento({**dados, "desde": hoje()})
            st.session_state["_aviso"] = f"{dados['nome']} adicionado à rotina"
        st.rerun()


@st.dialog("Adicionar remédio")
def novo_medicamento(repo) -> None:
    modo = st.segmented_control("Como você quer adicionar?", ["Escanear receita", "Digitar"],
                                default="Digitar", key="modo_cadastro", width="stretch")
    if modo == "Escanear receita":
        foto = st.camera_input("Fotografe a receita", key="cam_receita") or \
            st.file_uploader("Ou envie uma foto da receita", type=["jpg", "jpeg", "png", "webp"], key="up_receita")
        if foto:
            st.image(foto, caption="Receita", width="stretch")
            st.info("Confira a receita na foto e preencha os campos abaixo. A leitura automática ainda não está disponível.")
    _formulario_medicamento(repo, None)


@st.dialog("Editar remédio")
def editar_medicamento(repo, med: Medicamento) -> None:
    _formulario_medicamento(repo, med)
    st.divider()
    with st.container(key="perigo_excluir"):
        if st.toggle(f"Quero excluir {med.nome}", key=f"conf_exc_{med.id}"):
            if st.button("Excluir remédio", icon=":material/delete:", width="stretch", key=f"exc_{med.id}"):
                repo.excluir_medicamento(med.id)
                st.session_state["_aviso"] = f"{med.nome} excluído"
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
