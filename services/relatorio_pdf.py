"""PDF do relatório para levar ao médico.

Página 1: resumo, adesão por remédio, adesão por semana e remédios em uso.
Página 2: sinais vitais (resumo, gráficos e lista de medidas) e anotações.
Os gráficos são desenhados direto no PDF, sem bibliotecas extras.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from fpdf import FPDF
from fpdf.fonts import FontFace

from core.config import META_GLICEMIA, META_PRESSAO
from core.modelos import Medicamento, Perfil, SinalVital
from core.tempo import agora
from services.adesao import Adesao
from services.sinais import resumir

# Cores (RGB). Séries conferidas para daltonismo: máxima laranja, mínima azul.
AZUL = (14, 94, 111)
AZUL_CLARO = (226, 239, 241)
TINTA = (19, 35, 43)
SUAVE = (70, 87, 96)
LINHA = (214, 222, 226)
VERDE = (11, 122, 87)
AMBAR = (227, 162, 26)
VERMELHO = (180, 35, 24)
SERIE_MAX = (194, 65, 12)
SERIE_MIN = (0, 129, 155)
BRANCO = (255, 255, 255)
ZEBRA = (246, 249, 250)

MAX_MEDIDAS = 30          # quantas medidas listar na tabela de sinais


def _t(texto) -> str:
    """As fontes padrão do PDF aceitam Latin-1 (acentos ok); troca o resto."""
    s = (str(texto).replace("—", "-").replace("–", "-").replace("·", "-").replace("’", "'")
         .replace("≥", ">=").replace("≤", "<=").replace("•", "-").replace("“", '"').replace("”", '"')
         .replace("‘", "'").replace("…", "..."))
    return s.encode("latin-1", "ignore").decode("latin-1").strip() if s.strip() else s


@dataclass
class Periodo:
    inicio: date
    fim: date
    dias: int


class _PDF(FPDF):
    paciente = ""

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*SUAVE)
        self.cell(0, 5, _t(f"DoseCerta - {self.paciente} - página {self.page_no()} de {{nb}}"), align="L")
        self.cell(0, 5, _t("Dados registrados pelo paciente ou cuidador"), align="R")


def _fmt(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "-"


def gerar_pdf(perfil: Perfil, meds: list[Medicamento], adesao: Adesao, sinais: list[SinalVital],
              periodo: Periodo | None = None, anotacoes: str = "") -> bytes:
    hoje_ = agora().date()
    pdf = _PDF(format="A4")
    pdf.paciente = _t(perfil.nome or "Paciente")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(14, 14, 14)
    pdf.set_title("Relatório DoseCerta")
    pdf.alias_nb_pages()
    pdf.add_page()
    largura = pdf.epw
    cab = FontFace(emphasis="BOLD", fill_color=AZUL_CLARO, color=TINTA)

    def fonte(tam=10, estilo="", cor=TINTA):
        pdf.set_fill_color(*BRANCO)         # as tabelas usam a cor atual nas linhas sem zebra
        pdf.set_font("Helvetica", estilo, tam)
        pdf.set_text_color(*cor)

    def titulo(txt, sub="", espaco=45):
        if pdf.get_y() > pdf.h - espaco:
            pdf.add_page()
        pdf.ln(5)
        fonte(12.5, "B", AZUL)
        pdf.cell(0, 7, _t(txt), new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*AZUL)
        pdf.set_line_width(0.4)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + largura, pdf.get_y())
        pdf.ln(1.5)
        if sub:
            fonte(8.5, "", SUAVE)
            pdf.multi_cell(0, 4.5, _t(sub), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        fonte()

    def texto(txt, tam=10, estilo="", cor=TINTA, h=5):
        fonte(tam, estilo, cor)
        pdf.multi_cell(0, h, _t(txt), new_x="LMARGIN", new_y="NEXT")

    # ---------- cabeçalho ----------
    pdf.set_fill_color(*AZUL)
    pdf.rect(0, 0, pdf.w, 30, style="F")
    pdf.set_xy(14, 7)
    fonte(18, "B", BRANCO)
    pdf.cell(0, 9, _t("Relatório de tratamento"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(14)
    fonte(9.5, "", BRANCO)
    linha_per = f"Período: {_fmt(periodo.inicio)} a {_fmt(periodo.fim)}  ({periodo.dias} dias)  -  " if periodo else ""
    pdf.cell(0, 5, _t(f"{linha_per}Gerado em {agora():%d/%m/%Y às %H:%M} pelo app DoseCerta"))
    pdf.set_y(35)

    fonte(9, "", SUAVE)
    pdf.cell(22, 6, "Paciente")
    fonte(12, "B")
    pdf.cell(0, 6, _t(perfil.nome or "-"), new_x="LMARGIN", new_y="NEXT")
    if perfil.tem_cuidador:
        fonte(9, "", SUAVE)
        pdf.cell(22, 5.5, "Cuidador")
        fonte(10)
        extra = " - ".join(x for x in (perfil.cuidador_relacao, perfil.cuidador_telefone) if x)
        pdf.cell(0, 5.5, _t(perfil.cuidador_nome + (f" ({extra})" if extra else "")), new_x="LMARGIN", new_y="NEXT")

    # ---------- resumo em quadros ----------
    pdf.ln(4)
    if adesao.percentual is None:
        quadros = [("Adesão", "-", "ainda sem dias completos")]
    else:
        quadros = [
            ("Adesão", f"{adesao.percentual}%", "das doses foram tomadas"),
            ("Doses tomadas", f"{adesao.tomadas} de {adesao.esperadas}", f"{adesao.dias_completos} de {len(adesao.dias)} dias completos"),
            ("Esquecidas", str(adesao.esquecidas), "doses não registradas"),
            ("Com atraso", str(adesao.atrasadas), "tomadas 1 hora ou mais depois"),
        ]
    gap = 3
    lq = (largura - gap * (len(quadros) - 1)) / len(quadros)
    y0 = pdf.get_y()
    for i, (rot, val, sub) in enumerate(quadros):
        x = pdf.l_margin + i * (lq + gap)
        pdf.set_fill_color(*AZUL_CLARO)
        pdf.rect(x, y0, lq, 22, style="F", round_corners=True, corner_radius=2)
        pdf.set_xy(x + 3, y0 + 2.5)
        fonte(8.5, "", SUAVE)
        pdf.cell(lq - 6, 4, _t(rot))
        pdf.set_xy(x + 3, y0 + 7)
        cor = TINTA
        if rot == "Adesão" and adesao.percentual is not None:
            cor = VERDE if adesao.percentual >= 80 else VERMELHO
        fonte(16, "B", cor)
        pdf.cell(lq - 6, 8, _t(val))
        pdf.set_xy(x + 3, y0 + 15.5)
        fonte(7.5, "", SUAVE)
        pdf.cell(lq - 6, 4, _t(sub))
    pdf.set_y(y0 + 24)

    # ---------- adesão por remédio ----------
    if adesao.por_remedio:
        titulo("Adesão por remédio", "Do pior para o melhor. Atraso = dose registrada 1 hora ou mais depois do horário.")
        with pdf.table(col_widths=(33, 14, 10, 15, 12, 25), headings_style=cab, line_height=5.2,
                       text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER", "LEFT"),
                       borders_layout="HORIZONTAL_LINES", cell_fill_color=ZEBRA, cell_fill_mode="ROWS", padding=1.2) as t:
            fonte(9)
            t.row([_t("Remédio"), _t("Tomadas"), "%", _t("Esquecidas"), _t("Atrasos"), _t("Horário mais esquecido")])
            for r in adesao.por_remedio:
                pior = ""
                if r.esquecidas_por_horario:
                    h, q = r.esquecidas_por_horario.most_common(1)[0]
                    pior = f"{h} ({q} {'vez' if q == 1 else 'vezes'})"
                pct = r.percentual
                linha = t.row()
                linha.cell(_t(f"{r.med.nome_completo}\n{', '.join(r.med.horarios)}"))
                linha.cell(f"{r.tomadas}/{r.esperadas}")
                linha.cell(f"{pct}%", style=FontFace(emphasis="BOLD", color=VERDE if pct >= 80 else VERMELHO))
                linha.cell(str(r.esquecidas))
                linha.cell(str(r.atrasadas))
                linha.cell(_t(pior or "-"))
        if adesao.esquecidas_por_horario:
            top = sorted(adesao.esquecidas_por_horario.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            pdf.ln(1.5)
            texto("Horários com mais esquecimentos: " + ", ".join(f"{h} ({q})" for h, q in top), 9, "", SUAVE)

    # ---------- adesão por semana (gráfico) ----------
    semanas = adesao.por_semana()
    if len(semanas) >= 2:
        titulo("Adesão por semana", "Porcentagem das doses tomadas em cada bloco de 7 dias. Linha tracejada: meta de 80%.")
        _grafico_semanas(pdf, semanas, largura)

    # ---------- remédios ----------
    titulo("Medicamentos", espaco=60)
    with pdf.table(col_widths=(32, 26, 24, 14, 22), headings_style=cab, line_height=5.2, text_align="LEFT",
                   borders_layout="HORIZONTAL_LINES", cell_fill_color=ZEBRA, cell_fill_mode="ROWS", padding=1.2) as t:
        fonte(9)
        t.row([_t("Remédio"), _t("Como tomar"), _t("Instrução"), _t("Início"), _t("Término")])
        for m in meds:
            if m.ate and m.ate < hoje_:
                fim = f"{_fmt(m.ate)}\n(concluído)"
            elif m.ate:
                fim = _fmt(m.ate)
            else:
                fim = "Uso contínuo"
            t.row([_t(m.nome_completo), _t(f"{m.por_dose}\n{', '.join(m.horarios)}"), _t(m.instrucao or "-"),
                   _t(_fmt(m.desde)), _t(fim)])
        if not meds:
            t.row(["Nenhum remédio cadastrado", "", "", "", ""])

    # ---------- sinais vitais ----------
    titulo("Sinais vitais", espaco=110, sub=f"Metas gerais usadas no app: pressão abaixo de {META_PRESSAO[0]}/{META_PRESSAO[1]} mmHg e "
                            f"glicemia entre {META_GLICEMIA[0]} e {META_GLICEMIA[1]} mg/dL.")
    resumos = [r for r in (resumir(sinais, "pressao"), resumir(sinais, "glicemia")) if r]
    if not resumos:
        texto("Nenhuma medida registrada no período.", 10, "", SUAVE)
    else:
        with pdf.table(col_widths=(20, 13, 20, 20, 20, 15), headings_style=cab, line_height=5.5,
                       text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER", "CENTER"),
                       borders_layout="HORIZONTAL_LINES", cell_fill_color=ZEBRA, cell_fill_mode="ROWS", padding=1.2) as t:
            fonte(9.5)
            t.row(["Medida", "Medidas", _t("Média"), "Menor", "Maior", "Na meta"])
            for r in resumos:
                t.row([_t(f"{r.nome} ({r.unidade})"), str(r.medidas), r.media, r.menor, r.maior, f"{r.na_meta}%"])

        pressao = sorted((s for s in sinais if s.tipo == "pressao"), key=lambda s: s.medido_em)
        glicemia = sorted((s for s in sinais if s.tipo == "glicemia"), key=lambda s: s.medido_em)
        if pressao:
            titulo("Pressão arterial (mmHg)")
            _grafico_linhas(pdf, largura, [("Máxima", SERIE_MAX, [(s.medido_em, s.valor1) for s in pressao]),
                                           ("Mínima", SERIE_MIN, [(s.medido_em, s.valor2 or 0) for s in pressao])],
                            metas=[META_PRESSAO[0], META_PRESSAO[1]])
        if glicemia:
            titulo("Glicemia (mg/dL)")
            _grafico_linhas(pdf, largura, [("Glicemia", SERIE_MIN, [(s.medido_em, s.valor1) for s in glicemia])],
                            faixa=META_GLICEMIA)

        titulo("Medidas registradas", f"As {min(len(sinais), MAX_MEDIDAS)} mais recentes."
               if len(sinais) > MAX_MEDIDAS else "")
        with pdf.table(col_widths=(25, 20, 25, 20), headings_style=cab, line_height=5, text_align="LEFT",
                       borders_layout="HORIZONTAL_LINES", cell_fill_color=ZEBRA, cell_fill_mode="ROWS", padding=1) as t:
            fonte(9)
            t.row(["Data e hora", "Medida", "Valor", "Meta"])
            for s in sinais[:MAX_MEDIDAS]:
                linha = t.row()
                linha.cell(_t(s.medido_em.strftime("%d/%m/%Y %H:%M")))
                linha.cell(_t(s.nome))
                linha.cell(_t(f"{s.valor} {s.unidade}"))
                if s.na_meta:
                    linha.cell("Na meta", style=FontFace(color=VERDE))
                else:
                    linha.cell("Fora da meta", style=FontFace(emphasis="BOLD", color=VERMELHO))

    # ---------- anotações ----------
    titulo("Anotações para a consulta")
    if anotacoes.strip():
        texto(anotacoes.strip(), 10)
        pdf.ln(3)
    if pdf.get_y() > pdf.h - 45:          # sem espaço: não abre página só para as linhas
        return bytes(pdf.output())
    fonte(8.5, "", SUAVE)
    pdf.cell(0, 5, _t("Espaço para o médico:"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.2)
    for _ in range(5):
        if pdf.get_y() > pdf.h - 24:
            break
        pdf.ln(8)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + largura, pdf.get_y())

    return bytes(pdf.output())


# ---------------------------------------------------------------- gráficos
def _grafico_semanas(pdf: FPDF, semanas: list[tuple[date, date, int]], largura: float) -> None:
    alto, eixo_x = 38, 9
    if pdf.get_y() + alto + eixo_x + 4 > pdf.h - 16:
        pdf.add_page()
    x0, y0 = pdf.l_margin + 10, pdf.get_y() + 3
    w = largura - 10
    base = y0 + alto

    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*SUAVE)
    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.15)
    for v in (0, 50, 100):
        y = base - alto * v / 100
        pdf.line(x0, y, x0 + w, y)
        pdf.set_xy(pdf.l_margin, y - 2)
        pdf.cell(9, 4, f"{v}%", align="R")
    # meta de 80%
    y80 = base - alto * 0.8
    pdf.set_draw_color(*SUAVE)
    pdf.set_dash_pattern(1.2, 1)
    pdf.line(x0, y80, x0 + w, y80)
    pdf.set_dash_pattern()

    n = len(semanas)
    passo = w / n
    barra = min(passo * 0.62, 18)
    for i, (ini, fim, pct) in enumerate(semanas):
        cx = x0 + passo * i + passo / 2
        h = max(alto * pct / 100, 0.6)
        pdf.set_fill_color(*(VERDE if pct >= 80 else AMBAR))
        pdf.rect(cx - barra / 2, base - h, barra, h, style="F", round_corners=("TOP_LEFT", "TOP_RIGHT"), corner_radius=1.2)
        pdf.set_text_color(*TINTA)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_xy(cx - passo / 2, base - h - 4.5)
        pdf.cell(passo, 4, f"{pct}%", align="C")
        pdf.set_text_color(*SUAVE)
        pdf.set_font("Helvetica", "", 7)
        pdf.set_xy(cx - passo / 2, base + 1)
        pdf.cell(passo, 3.5, f"{ini:%d/%m}", align="C")
        pdf.set_xy(cx - passo / 2, base + 4.2)
        pdf.cell(passo, 3.5, _t(f"a {fim:%d/%m}"), align="C")
    # legenda
    pdf.set_xy(pdf.l_margin, base + eixo_x)
    _legenda(pdf, [("80% ou mais", VERDE), ("Abaixo de 80%", AMBAR)])
    pdf.set_text_color(*TINTA)


def _legenda(pdf: FPDF, itens: list[tuple[str, tuple]]) -> None:
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*SUAVE)
    x, y = pdf.l_margin + 10, pdf.get_y()
    for nome, cor in itens:
        pdf.set_fill_color(*cor)
        pdf.rect(x, y + 1.2, 3, 3, style="F", round_corners=True, corner_radius=0.6)
        pdf.set_xy(x + 4, y)
        pdf.cell(pdf.get_string_width(_t(nome)) + 2, 5.5, _t(nome))
        x = pdf.get_x() + 4
    pdf.set_xy(pdf.l_margin, y + 6)


def _grafico_linhas(pdf: FPDF, largura: float, series: list[tuple[str, tuple, list[tuple[datetime, int]]]],
                    metas: list[int] | None = None, faixa: tuple[int, int] | None = None) -> None:
    alto = 46
    if pdf.get_y() + alto + 16 > pdf.h - 16:
        pdf.add_page()
    x0, y0 = pdf.l_margin + 10, pdf.get_y() + 3
    w = largura - 10 - 16          # sobra à direita para o nome das linhas
    base = y0 + alto

    valores = [v for _, _, pts in series for _, v in pts] + list(metas or []) + list(faixa or [])
    vmin, vmax = min(valores), max(valores)
    folga = max((vmax - vmin) * 0.12, 5)
    vmin, vmax = max(vmin - folga, 0), vmax + folga
    passo_y = 10 if vmax - vmin <= 80 else 20 if vmax - vmin <= 200 else 50
    vmin = (int(vmin) // passo_y) * passo_y
    vmax = -(-int(vmax) // passo_y) * passo_y

    tempos = [t for _, _, pts in series for t, _ in pts]
    t0, t1 = min(tempos), max(tempos)
    span = (t1 - t0).total_seconds() or 1

    def px(t):
        return x0 + w / 2 if t1 == t0 else x0 + w * (t - t0).total_seconds() / span

    def py(v):
        return base - alto * (v - vmin) / (vmax - vmin)

    # faixa da meta (glicemia)
    if faixa:
        with pdf.local_context(fill_opacity=0.12):
            pdf.set_fill_color(*VERDE)
            pdf.rect(x0, py(faixa[1]), w, py(faixa[0]) - py(faixa[1]), style="F")
        pdf.set_font("Helvetica", "", 6.5)
        pdf.set_text_color(*VERDE)
        pdf.set_xy(x0 + 1, py(faixa[1]) + 0.5)
        pdf.cell(30, 3.5, f"faixa da meta {faixa[0]}-{faixa[1]}")
    # grade
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*SUAVE)
    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.15)
    v = vmin
    while v <= vmax:
        pdf.line(x0, py(v), x0 + w, py(v))
        pdf.set_xy(pdf.l_margin, py(v) - 2)
        pdf.cell(9, 4, str(v), align="R")
        v += passo_y
    # linhas de meta
    for m in metas or []:
        pdf.set_draw_color(*SUAVE)
        pdf.set_dash_pattern(1.2, 1)
        pdf.line(x0, py(m), x0 + w, py(m))
        pdf.set_dash_pattern()
        pdf.set_font("Helvetica", "", 6.5)
        pdf.set_fill_color(*BRANCO)
        pdf.set_xy(x0 + w - 13, py(m) - 3.8)
        pdf.cell(12, 3.3, f"meta {m}", align="R", fill=True)
    # datas no eixo x (até 6 marcas)
    dias = sorted({t.date() for t in tempos})
    marcas = dias if len(dias) <= 6 else [dias[round(i * (len(dias) - 1) / 5)] for i in range(6)]
    pdf.set_font("Helvetica", "", 7)
    for d in marcas:
        x = px(datetime.combine(d, datetime.min.time(), t0.tzinfo).replace(hour=12)) if t1 != t0 else px(t0)
        x = min(max(x, x0), x0 + w)
        pdf.set_xy(x - 8, base + 1)
        pdf.cell(16, 4, f"{d:%d/%m}", align="C")
    # séries
    finais = []
    for nome, cor, pts in series:
        pontos = [(px(t), py(v)) for t, v in pts]
        pdf.set_draw_color(*cor)
        pdf.set_line_width(0.6)
        if len(pontos) > 1:
            pdf.polyline(pontos)
        pdf.set_fill_color(*cor)
        pdf.set_draw_color(*BRANCO)
        pdf.set_line_width(0.35)
        raio = 0.9 if len(pontos) <= 40 else 0.55
        for x, y in pontos:
            pdf.circle(x, y, raio, style="FD")
        finais.append([pontos[-1][1], nome, cor])
    # nome de cada linha na ponta direita (afasta se ficarem coladas)
    finais.sort()
    for i in range(1, len(finais)):
        if finais[i][0] - finais[i - 1][0] < 4:
            finais[i][0] = finais[i - 1][0] + 4
    pdf.set_font("Helvetica", "B", 7.5)
    for y, nome, cor in finais:
        pdf.set_text_color(*TINTA)
        pdf.set_xy(x0 + w + 1, y - 2)
        pdf.cell(15, 4, _t(nome))
    pdf.set_text_color(*TINTA)
    pdf.set_y(base + 7)
