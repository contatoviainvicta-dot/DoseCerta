"""DoseCerta — ponto de entrada.  Rode com:  streamlit run app.py"""
import hmac

import streamlit as st

st.set_page_config(page_title="DoseCerta", page_icon=":material/medication:", layout="centered",
                   initial_sidebar_state="collapsed")

from core.config import segredo  # noqa: E402
from core.modelos import Medicamento, Perfil  # noqa: E402
from data import obter_repositorio  # noqa: E402
from services.estoque import precisam_reposicao  # noqa: E402
from ui.estilo import aplicar_estilo  # noqa: E402
from ui.vigia import vigia  # noqa: E402
from views import estoque, hoje, rede, relatorios  # noqa: E402

ABAS = {
    "hoje": ("Hoje", ":material/today:", hoje.render),
    "estoque": ("Estoque", ":material/inventory_2:", estoque.render),
    "relatorios": ("Relatórios", ":material/monitoring:", relatorios.render),
    "rede": ("Rede", ":material/diversity_3:", rede.render),
}


def senha_ok() -> bool:
    senha = segredo("APP_SENHA")
    if not senha or st.session_state.get("_autenticado"):
        return True
    aplicar_estilo(Perfil())
    st.title("DoseCerta")
    with st.form("entrar", border=False):
        tentativa = st.text_input("Senha", type="password")
        if st.form_submit_button("Entrar", type="primary", width="stretch"):
            if hmac.compare_digest(tentativa.encode(), str(senha).encode()):
                st.session_state["_autenticado"] = True
                st.rerun()
            st.error("Senha incorreta.")
    return False


def ir_para(aba: str) -> None:
    st.session_state["aba"] = aba
    st.query_params["aba"] = aba


def main() -> None:
    if not senha_ok():
        st.stop()

    repo = obter_repositorio()
    try:
        perfil = Perfil.de_dict(repo.obter_perfil())
    except Exception as erro:  # banco fora do ar ou tabelas não criadas
        aplicar_estilo(Perfil())
        st.error("Não consegui acessar o banco de dados. Confira os Secrets e se os arquivos da pasta "
                 "database/ foram executados no Supabase.")
        st.caption(type(erro).__name__)
        st.stop()

    aplicar_estilo(perfil)
    if "aba" not in st.session_state:
        st.session_state["aba"] = st.query_params.get("aba", "hoje")
    aba = st.session_state["aba"] if st.session_state["aba"] in ABAS else "hoje"
    if not perfil.iniciado_em:
        aba = "hoje"

    if aviso := st.session_state.pop("_aviso", None):
        st.toast(aviso, icon=":material/check_circle:")

    ABAS[aba][2](repo, perfil)

    if perfil.iniciado_em:
        n = len(precisam_reposicao([Medicamento.de_dict(m) for m in repo.listar_medicamentos()]))
        with st.container(key="nav", horizontal=True):
            for chave, (titulo, icone, _) in ABAS.items():
                rotulo = f"{titulo} ({n})" if chave == "estoque" and n else titulo
                st.button(rotulo, icon=icone, key=f"nav_{chave}", type="primary" if chave == aba else "secondary",
                          on_click=ir_para, args=(chave,))
        vigia(repo)


main()
