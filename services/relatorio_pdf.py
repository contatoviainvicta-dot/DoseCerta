"""PDF do relatório para levar ao médico."""
from __future__ import annotations

from fpdf import FPDF
from fpdf.fonts import FontFace

from core.modelos import Medicamento, Perfil, SinalVital
from core.tempo import agora, data_curta
from services.adesao import Adesao

AZUL = (14, 94, 111)


def _t(texto) -> str:
    """As fontes padrão do PDF aceitam Latin-1 (acentos ok); troca o resto."""
    s = str(texto).replace("—", "-").replace("–", "-").replace("·", "-").replace("’", "'")
    return s.encode("latin-1", "replace").decode("latin-1")


def gerar_pdf(perfil: Perfil, meds: list[Medicamento], adesao: Adesao, sinais: list[SinalVital]) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_title("Relatório DoseCerta")

    def titulo(txt, tam=13):
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", tam)
        pdf.set_text_color(*AZUL)
        pdf.cell(0, 8, _t(txt), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 11)

    def linha(txt):
        pdf.multi_cell(0, 6, _t(txt), new_x="LMARGIN", new_y="NEXT")

    titulo("Relatório de tratamento - DoseCerta", 18)
    linha(f"Paciente: {perfil.nome or '-'}")
    linha(f"Gerado em {agora().strftime('%d/%m/%Y %H:%M')}")
    if adesao.dias:
        linha(f"Período: {data_curta(adesao.dias[0].data)} a {data_curta(adesao.dias[-1].data)}")

    titulo("Adesão ao tratamento")
    if adesao.percentual is None:
        linha("Ainda sem dias completos registrados.")
    else:
        linha(f"{adesao.percentual}% das doses tomadas - {adesao.dias_completos} de {len(adesao.dias)} dias "
              f"completos - {adesao.esquecidas} doses esquecidas")
        if adesao.esquecidas_por_remedio:
            linha("Doses esquecidas por remédio: " +
                  ", ".join(f"{n} ({q})" for n, q in sorted(adesao.esquecidas_por_remedio.items())))

    cab = FontFace(emphasis="BOLD", fill_color=(226, 239, 241))
    titulo("Medicamentos em uso")
    with pdf.table(col_widths=(38, 22, 40), headings_style=cab, line_height=6, text_align="LEFT") as t:
        t.row([_t("Remédio"), _t("Horários"), _t("Instrução")])
        for m in meds:
            t.row([_t(f"{m.nome_completo}\n{m.por_dose} por dose"), _t(", ".join(m.horarios)), _t(m.instrucao or "-")])
        if not meds:
            t.row(["Nenhum", "", ""])

    titulo("Sinais vitais (últimos 30 dias)")
    with pdf.table(col_widths=(30, 25, 45), headings_style=cab, line_height=6, text_align="LEFT") as t:
        t.row(["Data", "Medida", "Valor"])
        for s in sinais:
            t.row([_t(s.medido_em.strftime("%d/%m %H:%M")), _t(s.nome),
                   _t(f"{s.valor} {s.unidade}" + ("" if s.na_meta else " (fora da meta)"))])
        if not sinais:
            t.row(["Sem registros", "", ""])

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 9)
    linha("Informações registradas pelo paciente ou cuidador no aplicativo DoseCerta.")
    return bytes(pdf.output())
