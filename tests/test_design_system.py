"""Design System (redesign, Fase 1): tokens, contraste, componentes e carregamento do CSS."""
import re
from pathlib import Path

import pytest

from ui import componentes as c
from ui.estilo import ARQUIVOS, PASTA_CSS, css_base
from ui.tokens import SERIES, cor, tokens

RAIZ = Path(__file__).resolve().parents[1]
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")


def _lum(h):
    h = h.lstrip("#")
    canais = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    canais = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in canais]
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def contraste(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


# ---------- tokens ----------
def test_paleta_teal_pedida():
    t = tokens()
    assert t["dc-deep"] == "#075B60" and t["dc-teal"] == "#0D8588" and t["dc-aqua"] == "#19AAA3"
    assert t["dc-bg"] == "#F4F8FA" and t["dc-surface"] == "#FFFFFF" and t["dc-soft"] == "#E5F1F1"
    assert t["dc-ink"] == "#172B30"
    assert (t["dc-success"], t["dc-warning"], t["dc-danger"], t["dc-info"]) == ("#168653", "#D88A19", "#D94747", "#3478C8")


@pytest.mark.parametrize("contraste_alto", [False, True])
@pytest.mark.parametrize("texto,fundos", [
    ("ink", ["bg", "surface", "soft"]),
    ("muted", ["bg", "surface"]),
    ("teal-ink", ["bg", "surface", "soft"]),
    ("success-ink", ["success-soft", "surface"]),
    ("warning-ink", ["warning-soft", "surface"]),
    ("danger-ink", ["danger-soft", "surface"]),
    ("info-ink", ["info-soft", "surface"]),
])
def test_texto_legivel(texto, fundos, contraste_alto):
    """Todo par texto/fundo usado pelos componentes passa de 4,5:1 (WCAG AA), nas duas paletas."""
    for f in fundos:
        r = contraste(cor(texto, contraste_alto), cor(f, contraste_alto))
        assert r >= 4.5, f"{texto} sobre {f}: {r:.2f}"


@pytest.mark.parametrize("contraste_alto", [False, True])
@pytest.mark.parametrize("fundo", ["teal-ink", "deep", "danger-ink"])
def test_texto_branco_em_botao(fundo, contraste_alto):
    assert contraste("#FFFFFF", cor(fundo, contraste_alto)) >= 4.5


def test_topo_com_texto_branco_legivel():
    for h in HEX.findall(tokens()["dc-hero"]):
        assert contraste("#FFFFFF", h) >= 4.5, h


def test_alto_contraste_mais_forte_que_padrao():
    for nome in ("ink", "muted", "teal-ink"):
        assert contraste(cor(nome, True), "#FFFFFF") >= contraste(cor(nome), "#FFFFFF")


def test_nomes_antigos_continuam_definidos():
    """Telas ainda não reformuladas usam --p, --ok, --bad...: continuam apontando para os tokens."""
    css = (PASTA_CSS / "tokens.css").read_text()
    for antigo in ("p", "ps", "ok", "oks", "bg", "card", "ink", "mu", "line", "wa", "was", "bad", "bads", "amber",
                   "bw", "sh", "grad", "r", "r-sm", "nav-h"):
        assert re.search(rf"--{re.escape(antigo)}:var\(--dc-", css), antigo


def test_cores_so_nos_tokens():
    """Nenhum código de cor fora de tokens.css e tokens-contraste.css."""
    for nome in ARQUIVOS:
        if nome.startswith("tokens"):
            continue
        assert not HEX.findall((PASTA_CSS / nome).read_text()), nome
    for py in ("ui/componentes.py", "ui/estilo.py", "ui/graficos.py", "app.py"):
        assert not HEX.findall((RAIZ / py).read_text()), py


def test_variaveis_usadas_existem():
    css = re.sub(r"/\*.*?\*/", "", css_base(), flags=re.S)
    definidas = set(re.findall(r"--([a-z0-9-]+)\s*:", css))
    usadas = set(re.findall(r"var\(--([a-z0-9-]+)", css))
    assert usadas - definidas == set()


# ---------- carregamento ----------
def test_css_carrega_tudo_e_contraste_vem_depois_dos_tokens():
    padrao, alto = css_base(False), css_base(True)
    assert "Inter" in padrao and ".dc-metric" in padrao and ".st-key-nav" in padrao
    assert alto.index("--dc-teal:#0D8588") < alto.index("--dc-teal:#00535A")
    assert "#00535A" not in padrao
    assert "%(" not in padrao  # nada sobrou do modelo antigo


def test_aplicar_estilo_respeita_perfil(monkeypatch):
    from core.modelos import Perfil
    from ui import estilo
    saida = []
    monkeypatch.setattr(estilo.st, "html", saida.append)
    estilo.aplicar_estilo(Perfil(paleta="contraste", fonte="grande"))
    estilo.aplicar_estilo(Perfil())
    assert "html{font-size:21px}" in saida[0] and "#00535A" in saida[0]
    assert "html{font-size:17px}" in saida[1] and "#00535A" not in saida[1]


# ---------- componentes ----------
def test_componentes_escapam_texto():
    ruim = '<script>alert(1)</script>'
    for h in (c.status_badge(ruim), c.metric_card(ruim, ruim, dica=ruim), c.dose_card(ruim, ruim, ruim, ruim),
              c.medication_card(ruim, ruim), c.patient_card(ruim, ruim)):
        assert "<script>" not in h and "&lt;script&gt;" in h


def test_estado_tem_icone_e_texto():
    """Cor nunca é a única informação: o selo leva ícone e palavra."""
    for tom in ("ok", "wa", "bad", "info", "mu"):
        h = c.status_badge("Registrada", tom)
        assert "<svg" in h and "Registrada" in h and f"dc-status {tom}" in h


def test_tom_desconhecido_nao_vaza_classe():
    assert 'class="dc-status "' in c.status_badge("x", 'x" onclick="y')


def test_metric_progresso_limitado():
    assert "100%" in c.metric_card("a", 1, progresso=180)
    assert "0%" in c.metric_card("a", 1, progresso=-5)


@pytest.mark.parametrize("nome,esperado", [("Maria da Silva", "MS"), ("ana", "A"), ("", "?"), ("  ", "?"),
                                           ("José  Carlos  Souza", "JS"), ("1234", "?")])
def test_iniciais(nome, esperado):
    assert c.iniciais(nome) == esperado


def test_html_dos_componentes(monkeypatch):
    saida = []
    monkeypatch.setattr(c, "html", saida.append)
    c.page_header("Hoje", "terça", "Olá")
    c.section_header("Doses", "3 de 4", "relogio")
    c.alert_card("Atrasada", "Enalapril", "bad")
    c.empty_state("Nada aqui", "Comece", "pilula")
    assert "<h1>Hoje</h1>" in saida[0] and "<h2>Doses</h2>" in saida[1]
    assert 'role="alert"' in saida[2] and "dc-empty" in saida[3]


def test_icones_novos_validos():
    for nome in ("inicio", "pacote", "pessoas", "grafico", "predio", "engrenagem", "escudo", "info", "caixa_vazia"):
        assert nome in c.ICONES and "<svg" in c.svg(nome)


# ---------- gráficos ----------
def test_tema_graficos_usa_tokens():
    from ui import graficos
    cfg = graficos.configuracao()["config"]
    assert cfg["range"]["category"] == [cor(n) for n in SERIES]
    assert cfg["axis"]["labelColor"] == cor("muted")
    assert graficos.configuracao(True)["config"]["range"]["category"][0] == cor("chart-1", True)


# ---------- layout e navegação (redesign, etapa 2) ----------
@pytest.mark.parametrize("contraste_alto", [False, True])
def test_menu_lateral_legivel(contraste_alto):
    fundo = cor("deep", contraste_alto)
    assert contraste(cor("on-deep-muted", contraste_alto), fundo) >= 4.5
    for f in ("deep-active", "deep-hover"):
        assert contraste("#FFFFFF", cor(f, contraste_alto)) >= 4.5


def test_navegacao_e_um_conteiner_so():
    app = (RAIZ / "app.py").read_text()
    assert app.count('key="nav"') == 1
    assert "st.sidebar" not in app
    views = "".join(p.read_text() for p in (RAIZ / "views").glob("*.py"))
    assert "st.sidebar" not in views


def test_layout_por_tamanho_de_tela():
    css = (PASTA_CSS / "layout.css").read_text()
    assert "@media (min-width:768px)" in css and "@media (min-width:1100px)" in css
    assert "body::after" not in css          # a moldura de "aparelho" saiu
    assert "600px" not in css_base()


def test_nav_selo(monkeypatch):
    saida = []
    monkeypatch.setattr(c, "html", saida.append)
    c.nav_selo("estoque", 3, "3 precisam de reposição")
    c.nav_selo('x"}body{', 1, "x")           # nome inválido: nada
    assert len(saida) == 1 and 'content:"3"' in saida[0] and "3 precisam de reposição" in saida[0]


def test_conta_no_menu_escapa(monkeypatch):
    saida = []
    monkeypatch.setattr(c, "html", saida.append)
    c.nav_conta("<b>Ana</b>", "Sua conta")
    assert "<b>" not in saida[0] and "&lt;b&gt;" in saida[0]


def test_legendas_opacas():
    """O Streamlit deixa st.caption 40% transparente; o tema deixa opaca para manter o contraste."""
    assert 'stCaptionContainer"]{opacity:1!important}' in css_base()


def test_icone_remedio_por_unidade_e_injetavel():
    from types import SimpleNamespace as N
    from ui.componentes import ICONES, icone_remedio
    assert icone_remedio(N(injetavel=True, unidade="comprimido")) == "seringa"
    assert icone_remedio(N(injetavel=False, unidade="cápsula")) == "capsula"
    assert icone_remedio(N(injetavel=False, unidade="xarope")) == "pilula"
    for u in ("comprimido", "cápsula", "dose", "aplicação", "outra"):
        assert icone_remedio(N(injetavel=False, unidade=u)) in ICONES


def test_metric_card_mostra_zero():
    from ui.componentes import metric_card
    assert '<p class="vl">0</p>' in metric_card("Atrasadas", 0, "alerta")
    assert '<p class="vl"></p>' in metric_card("Sem valor", None)
