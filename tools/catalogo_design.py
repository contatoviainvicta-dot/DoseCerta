"""Catálogo do Design System Dose Certa (só para revisar o visual; não faz parte do app).

Rodar no computador:  streamlit run tools/catalogo_design.py
Os dados mostrados aqui são de exemplo e não vão para o banco.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core.modelos import Perfil  # noqa: E402
from ui import graficos  # noqa: E402
from ui.componentes import (alert_card, cartao, confirmation_dialog, dose_card, empty_state, grade, html,  # noqa: E402
                            medication_card, metric_card, metric_grid, page_header, patient_card,
                            section_header, status_badge)
from ui.estilo import aplicar_estilo  # noqa: E402
from ui.tokens import tokens  # noqa: E402

st.set_page_config(page_title="Dose Certa · Design System", layout="wide")
paleta = st.query_params.get("paleta", "petroleo")
fonte = st.query_params.get("fonte", "padrao")
aplicar_estilo(Perfil(paleta=paleta, fonte=fonte))
graficos.ativar(paleta == "contraste")
# o catálogo mostra os componentes na largura real (a moldura do app muda na fase de layout)
html("<style>:root{--fw:1100px!important}body::after{display:none!important}"
     ".block-container{max-width:1100px!important;width:min(1100px,100%)!important;"
     "padding:2rem 1.5rem 4rem!important}</style>")

page_header("Design System", "Premium Healthcare · Teal. Exemplo de todos os componentes.", "Dose Certa")

section_header("Cores", "tokens.css", "engrenagem")
grupos = [("Marca", ["deep", "teal", "teal-ink", "aqua"]), ("Superfícies", ["bg", "surface", "soft", "line"]),
          ("Texto", ["ink", "muted"]),
          ("Semânticas", ["success", "success-ink", "warning", "warning-ink", "danger", "danger-ink", "info", "info-ink"])]
t = tokens(paleta == "contraste")
blocos = ""
for nome, chaves in grupos:
    amostras = "".join(
        f'<div style="display:flex;flex-direction:column;gap:.3rem;width:7.2rem">'
        f'<span style="height:3rem;border-radius:10px;background:var(--dc-{k});box-shadow:inset 0 0 0 1px var(--dc-line)"></span>'
        f'<b style="font-size:.78rem">{k}</b><span class="dc-mu" style="font-size:.72rem">{t["dc-" + k]}</span></div>'
        for k in chaves)
    blocos += f'<p style="margin:.6rem 0 .3rem;font-weight:600">{nome}</p><div style="display:flex;flex-wrap:wrap;gap:.6rem">{amostras}</div>'
html(f'<div class="dc dc-c">{blocos}</div>')

section_header("Tipografia", "Inter", "info")
html('<div class="dc dc-c"><p style="font-size:var(--dc-fs-display);font-weight:700;margin:0">Título da tela 30 px</p>'
     '<p style="font-size:var(--dc-fs-h2);font-weight:600;margin:.3rem 0 0">Título de seção 22 px</p>'
     '<p style="font-size:var(--dc-fs-h3);font-weight:600;margin:.3rem 0 0">Título de cartão 17 px</p>'
     '<p style="font-size:var(--dc-fs-body);margin:.3rem 0 0">Texto normal 16 px: o remédio das 8h foi registrado por Ana.</p>'
     '<p class="dc-mu" style="font-size:var(--dc-fs-small);margin:.3rem 0 0">Informação auxiliar 13 px</p></div>')

section_header("Indicadores", "metric_card", "grafico")
metric_grid([metric_card("Doses de hoje", "3 / 4", "calendario", "", progresso=75),
             metric_card("Atrasadas", 1, "alerta", "bad", "há 40 min"),
             metric_card("Estoque crítico", 2, "pacote", "wa", "menos de 3 dias"),
             metric_card("Pessoas acompanhadas", 5, "pessoas", "info")])

with grade("cat_a"):
    col1, col2 = st.columns(2, gap="medium")
with col1:
    section_header("Próximas doses", "dose_card", "relogio")
    for i, (h, n, d, est, tom) in enumerate([("18:00", "Enalapril 10 mg", "1 comprimido", "Agora", "wa"),
                                             ("20:00", "Sertralina 50 mg", "1 comprimido", "Pendente", "mu"),
                                             ("08:00", "Losartana 50 mg", "1 comprimido · em jejum", "Registrada", "ok")]):
        with cartao(f"cat_dose_{i}", "destaque" if i == 0 else ""):
            html(dose_card(h, n, d, est, tom))
            if i == 0:
                with st.container(horizontal=True):
                    st.button("Registrar dose", type="primary", icon=":material/check:", key=f"cat_tomar_{i}", width="stretch")
                    st.button("Não vou tomar", icon=":material/block:", key=f"cat_nao_{i}", width="stretch")
with col2:
    section_header("Pessoas", "patient_card", "pessoas")
    for i, (n, d, selos) in enumerate([("Rodrigo Alves", "Você", [status_badge("Em dia", "ok")]),
                                       ("Lourena Souza", "Familiar · 4 remédios", [status_badge("1 atrasada", "bad")]),
                                       ("Sarah Lima", "Cuidador(a) · 2 remédios", [status_badge("Estoque baixo", "wa")])]):
        with cartao(f"cat_pac_{i}"):
            html(patient_card(n, d, selos))

section_header("Remédios", "medication_card", "pilula")
with grade("cat_b"):
    c1, c2 = st.columns(2, gap="medium")
with c1:
    with cartao("cat_med_1"):
        html(medication_card("Metformina 850 mg", "1 comprimido · 08:00 e 20:00 · após refeição", "comprimido", "",
                             [status_badge("Em uso", "ok"), status_badge("12 dias de estoque", "info", "pacote")]))
        st.button("Editar", icon=":material/edit:", key="cat_ed1", width="stretch")
with c2:
    with cartao("cat_med_2", "wa"):
        html(medication_card("Insulina NPH", "10 UI · 22:00", "seringa", "wa",
                             [status_badge("Estoque para 2 dias", "wa", "pacote")]))
        st.button("Repor estoque", icon=":material/add_shopping_cart:", key="cat_rep", width="stretch")

section_header("Avisos", "alert_card", "sino")
alert_card("Dose atrasada", "Enalapril 10 mg estava marcado para 14:00.", "bad")
alert_card("Estoque acabando", "Insulina NPH dá para mais 2 dias.", "wa")
alert_card("Tudo registrado hoje", "As 4 doses do dia têm registro.", "ok")
alert_card("Para conferir com o médico", "Dois remédios com a mesma substância. Isto é só um aviso.", "info")

section_header("Selos", "status_badge")
html('<div class="dc" style="display:flex;flex-wrap:wrap;gap:.4rem">' + "".join(
    status_badge(tx, tom) for tx, tom in [("Registrada", "ok"), ("Pendente", "mu"), ("Agora", "wa"), ("Atrasada", "bad"),
                                          ("Informação", "info"), ("Familiar", "brand")]) + "</div>")

section_header("Botões e campos")
with cartao("cat_form"):
    st.text_input("Nome do remédio", placeholder="Ex.: Losartana 50 mg")
    st.selectbox("Unidade", ["comprimido", "cápsula", "dose"])
    with st.container(horizontal=True):
        st.button("Salvar", type="primary", width="stretch", icon=":material/check:")
        st.button("Cancelar", width="stretch")
        st.button("Ver detalhes", type="tertiary")
    confirmation_dialog("Remover remédio", "O remédio sai da lista. O histórico de doses continua guardado.",
                        lambda: None, chave="cat_rem", confirmar="Remover", perigo=True, icone=":material/delete:")

section_header("Estado vazio", "empty_state")
with cartao("cat_vazio"):
    empty_state("Nenhum remédio ainda", "Toque em Adicionar remédio para começar. Dá para tirar foto da receita.", "pilula")

section_header("Gráfico", "tema Altair do Design System", "grafico")
dados = pd.DataFrame({"Dia": list(range(1, 15)) * 2, "Adesão (%)": [92, 88, 100, 75, 90, 100, 85, 95, 100, 80, 70, 100, 95, 90]
                      + [60, 70, 80, 75, 90, 85, 80, 70, 95, 100, 90, 85, 80, 95], "Remédio": ["Losartana"] * 14 + ["Insulina"] * 14})
with cartao("cat_graf"):
    st.altair_chart(alt.Chart(dados).mark_line(point=True).encode(x="Dia:O", y="Adesão (%):Q", color="Remédio:N")
                    .properties(height=220), theme=None, width="stretch")
st.caption("Dados de exemplo, só para mostrar o visual.")
