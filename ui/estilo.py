"""Design System Dose Certa (Premium Healthcare · Teal): carrega o CSS de assets/css.

Só a camada visual mora aqui. Os valores (cores, fonte, espaços, raios, sombras) ficam em
assets/css/tokens.css; as telas usam as variáveis e os componentes de ui/componentes.py.
Do perfil vêm só duas escolhas do paciente: a paleta (Padrão ou Alto contraste) e o tamanho do texto.
"""
from functools import lru_cache
from pathlib import Path

import streamlit as st

from core.config import TAMANHOS_FONTE
from core.modelos import Perfil

PASTA_CSS = Path(__file__).resolve().parents[1] / "assets" / "css"
# ordem importa: tokens primeiro; depois base, componentes, layout, telas e ajustes por tamanho de tela
ARQUIVOS = ("tokens.css", "base.css", "components.css", "ds.css", "layout.css", "screens.css", "responsive.css")
CONTRASTE = "tokens-contraste.css"


@lru_cache(maxsize=4)
def css_base(contraste: bool = False) -> str:
    """Todo o CSS do app, lido uma vez por processo."""
    nomes = list(ARQUIVOS)
    if contraste:
        nomes.insert(1, CONTRASTE)     # troca só os valores; os nomes das variáveis são os mesmos
    return "\n".join((PASTA_CSS / n).read_text(encoding="utf-8") for n in nomes)


def aplicar_estilo(perfil: Perfil) -> None:
    css = css_base(perfil.paleta == "contraste")
    tamanho = TAMANHOS_FONTE.get(perfil.fonte, 17)
    st.html(f"<style>{css}\nhtml{{font-size:{tamanho}px}}</style>")

