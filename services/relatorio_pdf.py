"""PDF do Relatório Clínico de acompanhamento (DoseCerta).

Seções: 1. Identificação · 2. Resumo da adesão (com os indicadores) · 3. Medicamentos ·
4. Sinais vitais · 5. Diário de sintomas · 6. Ocorrências · 7. Observações para a consulta.

É um documento de dados registrados pelo paciente e pelos cuidadores, organizado para
facilitar a avaliação do profissional: não traz interpretação nem recomendação médica.
Os gráficos são desenhados direto no PDF, sem bibliotecas extras.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fpdf import FPDF
from fpdf.fonts import FontFace

from core.config import FUSO as FUSO_PDF, META_FREQUENCIA, META_GLICEMIA, META_PRESSAO
from core.modelos import Consulta, Medicamento, Perfil, SinalVital
from core.tempo import agora, para_datetime
from services import indicadores as ind_mod
from services.adesao import Adesao
from services.sinais import resumir
from ui.tokens import rgb

# Cores (RGB).
AZUL = (14, 94, 111)
AZUL_CLARO = (226, 239, 241)
TINTA = (19, 35, 43)
SUAVE = (70, 87, 96)
LINHA = (214, 222, 226)
VERDE = (11, 122, 87)
VERMELHO = (180, 35, 24)
BRANCO = (255, 255, 255)
ZEBRA = (246, 249, 250)
# Séries dos gráficos, conferidas para daltonismo.
SERIE_MAX = (194, 65, 12)          # pressão máxima
SERIE_MIN = (0, 129, 155)          # pressão mínima / glicemia
SERIES_IND = {"adesao": rgb("chart-1"), "pontualidade": rgb("chart-2"), "continuidade": rgb("chart-3")}   # tokens.css

MAX_MEDIDAS = 30                   # medidas listadas na tabela de sinais
MAX_OCORRENCIAS = 20               # linhas nas tabelas de ocorrências
AVISO = ("Documento com dados registrados pelo paciente e por cuidadores no app DoseCerta, organizados para "
         "facilitar a avaliação profissional. Não contém interpretação, diagnóstico ou recomendação médica.")


def _t(texto) -> str:
    """As fontes padrão do PDF aceitam Latin-1 (acentos ok); troca o resto."""
    s = (str(texto).replace("—", "-").replace("–", "-").replace("·", "-").replace("’", "'")
         .replace("≥", ">=").replace("≤", "<=").replace("•", "-").replace("“", '"').replace("”", '"')
         .replace("‘", "'").replace("…", "...").replace("±", "+/-").replace("→", "->"))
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
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*SUAVE)
        self.cell(0, 5, _t(f"DoseCerta - {self.paciente} - página {self.page_no()} de {{nb}}"), align="L")
        self.cell(0, 5, _t("Dados registrados - não é interpretação médica"), align="R")


def _fmt(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "-"


def _pct(v: int | None) -> str:
    return "-" if v is None else f"{v}%"


def _diferenca(minutos: int) -> str:
    sinal = "+" if minutos > 0 else "-"
    h, m = divmod(abs(minutos), 60)
    return f"{sinal}{h}h{m:02d}" if h else f"{sinal}{m} min"


def gerar_pdf(perfil: Perfil, meds: list[Medicamento], adesao: Adesao, sinais: list[SinalVital],
              periodo: Periodo | None = None, anotacoes: str = "", *, perguntas: str = "",
              responsaveis: list[str] | None = None, nomes_autores: dict[str, str] | None = None,
              proxima: Consulta | None = None, alteracoes: list | None = None, modo: str = "completo",
              sintomas: list | None = None, aplicacoes: list | None = None, conferencia=None) -> bytes:
    """anotacoes = observações do paciente e cuidador (seção 5); perguntas = questões para o médico (seção 6).

    modo="painel" gera só o painel de inteligência: identificação, indicadores, comparação entre
    medicamentos, horários com mais atrasos, doses não registradas e registros paciente x cuidador."""
    painel = modo == "painel"
    hoje_ = agora().date()
    periodo = periodo or Periodo(hoje_, hoje_, len(adesao.dias))
    ind = ind_mod.calcular(adesao, periodo.dias)
    nomes = nomes_autores or {}

    pdf = _PDF(format="A4")
    pdf.paciente = _t(perfil.nome or "Paciente")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_margins(14, 14, 14)
    pdf.set_title("Painel de inteligência DoseCerta" if painel else "Relatório clínico DoseCerta")
    pdf.alias_nb_pages()
    pdf.add_page()
    largura = pdf.epw
    cab = FontFace(emphasis="BOLD", fill_color=AZUL_CLARO, color=TINTA)
    tabela = dict(headings_style=cab, borders_layout="HORIZONTAL_LINES", cell_fill_color=ZEBRA,
                  cell_fill_mode="ROWS")

    def fonte(tam=10, estilo="", cor=TINTA):
        pdf.set_fill_color(*BRANCO)         # as tabelas usam a cor atual nas linhas sem zebra
        pdf.set_draw_color(*LINHA)          # e a cor de linha atual nas divisórias
        pdf.set_line_width(0.2)
        pdf.set_font("Helvetica", estilo, tam)
        pdf.set_text_color(*cor)

    def titulo(txt, sub="", espaco=45, nivel=1):
        if pdf.get_y() > pdf.h - espaco:
            pdf.add_page()
        if nivel == 1:
            pdf.ln(5)
            fonte(12.5, "B", AZUL)
            pdf.cell(0, 7, _t(txt), new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(*AZUL)
            pdf.set_line_width(0.4)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + largura, pdf.get_y())
            pdf.ln(1.5)
        else:
            pdf.ln(3)
            fonte(10.5, "B", TINTA)
            pdf.cell(0, 6, _t(txt), new_x="LMARGIN", new_y="NEXT")
        if sub:
            fonte(8.5, "", SUAVE)
            pdf.multi_cell(0, 4.3, _t(sub), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        fonte()

    def texto(txt, tam=10, estilo="", cor=TINTA, h=5):
        fonte(tam, estilo, cor)
        pdf.multi_cell(0, h, _t(txt), new_x="LMARGIN", new_y="NEXT")

    def quadros(itens, alto=21):
        """Fileira de quadros: (rótulo, valor, explicação)."""
        gap = 3
        lq = (largura - gap * (len(itens) - 1)) / len(itens)
        if pdf.get_y() + alto > pdf.h - 18:
            pdf.add_page()
        y0 = pdf.get_y()
        for i, (rot, val, sub) in enumerate(itens):
            x = pdf.l_margin + i * (lq + gap)
            pdf.set_fill_color(*AZUL_CLARO)
            pdf.rect(x, y0, lq, alto, style="F", round_corners=True, corner_radius=2)
            pdf.set_xy(x + 3, y0 + 2.3)
            fonte(8.5, "B", SUAVE)
            pdf.cell(lq - 6, 4, _t(rot))
            pdf.set_xy(x + 3, y0 + 6.8)
            fonte(16, "B", TINTA)
            pdf.cell(lq - 6, 8, _t(val))
            pdf.set_xy(x + 3, y0 + 14.6)
            fonte(7, "", SUAVE)
            pdf.multi_cell(lq - 6, 3, _t(sub), align="L")
        pdf.set_y(y0 + alto + 2)

    def vazio(txt):
        texto(txt, 9.5, "", SUAVE)

    # ---------- cabeçalho ----------
    pdf.set_fill_color(*AZUL)
    pdf.rect(0, 0, pdf.w, 27, style="F")
    pdf.set_xy(14, 6.5)
    fonte(17, "B", BRANCO)
    pdf.cell(0, 9, _t("Painel de inteligência de adesão" if painel else "Relatório clínico de acompanhamento"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(14)
    fonte(9, "", BRANCO)
    pdf.cell(0, 5, _t("DoseCerta - registros de medicação e sinais vitais"))
    pdf.set_y(31)
    texto(AVISO, 8, "", SUAVE, 3.8)

    # ---------- 1. identificação ----------
    titulo("1. Identificação")
    resp = list(responsaveis or [])
    if perfil.tem_cuidador:
        extra = " - ".join(x for x in (perfil.cuidador_relacao, perfil.cuidador_telefone) if x)
        resp.insert(0, perfil.cuidador_nome + (f" ({extra})" if extra else ""))
    monitorados = f"{ind.dias_monitorados} de {periodo.dias} dias"
    if ind.periodo_incompleto and perfil.iniciado_em:
        monitorados += f" (uso do app desde {_fmt(perfil.iniciado_em)})"
    elif not ind.dias_monitorados:
        monitorados = "nenhum dia completo ainda"
    linhas_id = [
        ("Paciente", perfil.nome or "-"),
        ("Alergias informadas", ", ".join(perfil.alergias) or "Nenhuma informada no app"),
        ("Responsável pelo acompanhamento", "\n".join(dict.fromkeys(resp)) or "Não informado"),
        ("Período analisado", f"{_fmt(periodo.inicio)} a {_fmt(periodo.fim)} (últimos {periodo.dias} dias, "
                              f"até o dia anterior à geração)"),
        ("Dias monitorados", monitorados),
        ("Data de geração", f"{agora():%d/%m/%Y às %H:%M}"),
    ]
    with pdf.table(col_widths=(34, 66), line_height=5.2, text_align="LEFT", borders_layout="NONE",
                   first_row_as_headings=False, padding=(0.8, 1, 0.8, 0)) as t:
        for rot, val in linhas_id:
            linha = t.row()
            linha.cell(_t(rot), style=FontFace(color=SUAVE, size_pt=9))
            linha.cell(_t(val), style=FontFace(emphasis="BOLD" if rot == "Paciente" else "", size_pt=10))

    # ---------- 2. resumo da adesão ----------
    titulo("2. Resumo da adesão", "Contagem das doses programadas no período e dos registros feitos no app. Registrar não confirma "
           "que o remédio foi tomado.")
    quadros([
        ("Dias monitorados", str(ind.dias_monitorados), f"de {periodo.dias} dias do período"),
        ("Doses programadas", str(ind.programadas), "conforme os horários cadastrados"),
        ("Doses registradas", str(ind.registradas), "registradas no app"),
        ("Doses sem registro", str(ind.sem_registro), "sem registro e sem aviso de não tomada"),
    ])
    titulo("Indicadores de adesão", nivel=2,
           sub="Calculados apenas com os registros. Pontualidade considera as doses registradas até 1 hora "
               "antes ou depois do horário cadastrado.")
    if not ind.tem_dados:
        vazio("Ainda não há dias completos de registro neste período.")
    else:
        quadros([(ind_mod.NOMES[k], _pct(ind.valor(k)), ind_mod.EXPLICA[k])
                 for k in ("adesao", "pontualidade", "continuidade")], alto=23)
        detalhes = [f"maior sequência de dias completos: {ind.maior_sequencia}"]
        if ind.recusadas:
            detalhes.append(f"doses marcadas como não tomadas (com motivo informado): {ind.recusadas}")
        if ind.dias_sem_registro:
            detalhes.append(f"dias sem nenhum registro: {ind.dias_sem_registro}")
        texto(" - ".join(detalhes).capitalize() + ".", 8.5, "", SUAVE, 4.3)

        if len(ind.blocos) >= 2:
            por = "por dia" if ind.diario else "por semana (blocos de 7 dias)"
            chaves = ("adesao", "pontualidade") if ind.diario else ("adesao", "pontualidade", "continuidade")
            titulo(f"Evolução dos indicadores {por}", nivel=2, espaco=80,
                   sub="Linha tracejada: referência usual de 80% para adesão." +
                       (" A continuidade aparece no gráfico a partir do período de 30 dias." if ind.diario else ""))
            series = []
            for k in chaves:
                pts = [(datetime.combine(b.fim, datetime.min.time()).replace(hour=12), getattr(b, k))
                       for b in ind.blocos if getattr(b, k) is not None]
                if pts:
                    series.append((ind_mod.NOMES[k], SERIES_IND[k], pts))
            _grafico_linhas(pdf, largura, series, metas=[ind_mod.REFERENCIA], rotulo_meta="ref.",
                            limite=(0, 100), sufixo="%")

        if adesao.por_remedio:
            titulo("Adesão por medicamento", nivel=2, espaco=_alto_tabela(len(adesao.por_remedio), 7),
                   sub="Não tom. = marcadas como não tomadas (com motivo). Sem reg. = sem registro.")
            with pdf.table(col_widths=(33, 14, 11, 12, 11, 11, 11, 21), line_height=5, padding=1.1,
                           text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER", "CENTER", "CENTER", "LEFT"),
                           **tabela) as t:
                fonte(8.5)
                t.row([_t("Medicamento"), "Registradas", _t("Adesão"), "Pontual.", "Não tom.", "Sem reg.", "Atrasos",
                       _t("Horário com mais faltas")])
                for r in adesao.por_remedio:
                    regs = [x for x in adesao.registros if x.med.id == r.med.id and x.tomada]
                    pont = _pct(round(sum(ind_mod.no_horario(x) for x in regs) / len(regs) * 100) if regs else None)
                    pior = ""
                    if r.esquecidas_por_horario:
                        h, q = r.esquecidas_por_horario.most_common(1)[0]
                        pior = f"{h} ({q}x)"
                    t.row([_t(r.med.nome_completo), f"{r.tomadas}/{r.esperadas}", _pct(r.percentual), pont,
                           str(r.recusadas), str(r.esquecidas), str(r.atrasadas), _t(pior or "-")])

    if painel:
        _secoes_painel(pdf, adesao, sinais, nomes, titulo, vazio, texto, fonte, tabela)
        return bytes(pdf.output())

    # ---------- 3. medicamentos ----------
    titulo("3. Medicamentos", "Cadastro atual. Registros = doses registradas / programadas no período.",
           espaco=_alto_tabela(len(meds), 11, 20))
    por_med = {r.med.id: r for r in adesao.por_remedio}
    with pdf.table(col_widths=(28, 26, 16, 15, 17, 14), line_height=5, text_align="LEFT", padding=1.1,
                   **tabela) as t:
        fonte(8.5)
        t.row([_t("Nome e concentração"), _t("Posologia"), _t("Horários"), _t("Início"), _t("Término"),
               _t("Registros")])
        for m in meds:
            if m.ate and m.ate < hoje_:
                fim = f"{_fmt(m.ate)}\n(concluído)"
            elif m.ate:
                fim = _fmt(m.ate)
            else:
                fim = "Uso contínuo"
            r = por_med.get(m.id)
            posologia = m.por_dose + ("" if m.diario else f"\n{m.texto_frequencia}") + \
                (f"\n{m.instrucao}" if m.instrucao else "")
            t.row([_t(m.nome_completo), _t(posologia), _t(", ".join(m.horarios)), _t(_fmt(m.desde)), _t(fim),
                   f"{r.tomadas}/{r.esperadas}" if r else "-"])
        if not meds:
            t.row(["Nenhum medicamento cadastrado", "", "", "", "", ""])

    alteracoes = alteracoes or []
    titulo("Alterações no tratamento", nivel=2, espaco=_alto_tabela(min(len(alteracoes), 5), 9),
           sub="Inícios, mudanças (dosagem, quantidade, horários, instrução, duração) e exclusões feitas no app "
               "durante o período, com o motivo informado.")
    if not alteracoes:
        vazio("Nenhuma alteração registrada no período.")
    else:
        with pdf.table(col_widths=(17, 24, 12, 40, 27, 22), line_height=4.6, text_align="LEFT", padding=1,
                       **tabela) as t:
            fonte(8.3)
            t.row(["Data", "Medicamento", "Tipo", "O que mudou", "Motivo", "Registrado por"])
            for a in alteracoes[:40]:
                t.row([a.registrado_em.strftime("%d/%m/%Y %H:%M"), _t(a.medicamento), _t(a.nome_tipo),
                       _t(a.mudancas), _t(a.motivo or "-"),
                       _t(ind_mod.rotulo_autor(a.registrado_por, a.registrado_via, nomes))])
        if len(alteracoes) > 40:
            texto(f"As 40 mais recentes de {len(alteracoes)}.", 8, "", SUAVE, 4)

    _secao_aplicacoes(pdf, meds, aplicacoes or [], nomes, titulo, vazio, texto, fonte, tabela)
    if conferencia is not None:
        _secao_conferencia(pdf, conferencia, titulo, vazio, texto, fonte, tabela)

    # ---------- 4. sinais vitais ----------
    titulo("4. Sinais vitais", espaco=100,
           sub=f"Medidas registradas no período. Referências gerais usadas no app (não substituem a meta "
               f"definida pelo médico): pressão abaixo de {META_PRESSAO[0]}/{META_PRESSAO[1]} mmHg; "
               f"glicemia entre {META_GLICEMIA[0]} e {META_GLICEMIA[1]} mg/dL; frequência cardíaca em repouso "
               f"entre {META_FREQUENCIA[0]} e {META_FREQUENCIA[1]} bpm. Peso sem referência.")
    resumos = [r for r in (resumir(sinais, t) for t in ("pressao", "glicemia", "frequencia", "peso")) if r]
    if not resumos:
        vazio("Nenhuma medida registrada no período.")
    else:
        with pdf.table(col_widths=(22, 13, 18, 18, 18, 18), line_height=5.3, padding=1.1,
                       text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER", "CENTER"), **tabela) as t:
            fonte(9)
            t.row(["Medida", "Quantidade", _t("Média"), "Menor", "Maior", _t("Dentro da ref.")])
            for r in resumos:
                t.row([_t(f"{r.nome} ({r.unidade})"), str(r.medidas), r.media, r.menor, r.maior,
                       "-" if r.na_meta is None else f"{r.na_meta}%"])

        pressao = sorted((s for s in sinais if s.tipo == "pressao"), key=lambda s: s.medido_em)
        glicemia = sorted((s for s in sinais if s.tipo == "glicemia"), key=lambda s: s.medido_em)
        frequencia = sorted((s for s in sinais if s.tipo == "frequencia"), key=lambda s: s.medido_em)
        peso = sorted((s for s in sinais if s.tipo == "peso"), key=lambda s: s.medido_em)
        if pressao:
            titulo("Pressão arterial (mmHg)", nivel=2, espaco=75)
            _grafico_linhas(pdf, largura, [("Máxima", SERIE_MAX, [(s.medido_em, s.valor1) for s in pressao]),
                                           ("Mínima", SERIE_MIN, [(s.medido_em, s.valor2 or 0) for s in pressao])],
                            metas=[META_PRESSAO[0], META_PRESSAO[1]], rotulo_meta="ref.")
        if glicemia:
            titulo("Glicemia (mg/dL)", nivel=2, espaco=75)
            _grafico_linhas(pdf, largura, [("Glicemia", SERIE_MIN, [(s.medido_em, s.valor1) for s in glicemia])],
                            faixa=META_GLICEMIA)
        if frequencia:
            titulo("Frequência cardíaca (bpm)", nivel=2, espaco=75)
            _grafico_linhas(pdf, largura, [("Frequência", SERIE_MAX, [(s.medido_em, s.valor1) for s in frequencia])],
                            faixa=META_FREQUENCIA)
        if peso:
            titulo("Peso (kg)", nivel=2, espaco=75)
            _grafico_linhas(pdf, largura, [("Peso", SERIE_MIN, [(s.medido_em, s.numero) for s in peso])], folga_min=1)

        titulo("Medidas registradas", nivel=2, sub=f"As {MAX_MEDIDAS} mais recentes." if len(sinais) > MAX_MEDIDAS else "")
        with pdf.table(col_widths=(22, 15, 20, 18, 25), line_height=4.8, text_align="LEFT", padding=1,
                       **tabela) as t:
            fonte(8.5)
            t.row(["Data e hora", "Medida", "Valor", _t("Referência"), "Registrado por"])
            for s in sinais[:MAX_MEDIDAS]:
                linha = t.row()
                linha.cell(_t(s.medido_em.strftime("%d/%m/%Y %H:%M")))
                linha.cell(_t(s.nome))
                linha.cell(_t(f"{s.valor} {s.unidade}"))
                if s.na_meta is None:
                    linha.cell("-")
                else:
                    linha.cell("Dentro" if s.na_meta else "Fora", style=FontFace(emphasis="" if s.na_meta else "BOLD"))
                linha.cell(_t(ind_mod.rotulo_autor(s.registrado_por, s.registrado_via, nomes)))

    # ---------- 5. diário de sintomas ----------
    _secao_sintomas(pdf, largura, sintomas or [], adesao, periodo, nomes, titulo, vazio, texto, fonte, tabela)

    # ---------- 6. ocorrências ----------
    titulo("6. Ocorrências", espaco=60,
           sub="Doses registradas fora da janela de 1 hora, doses marcadas como não tomadas, doses sem registro e quem fez "
               "os registros.")
    if not ind.tem_dados:
        vazio("Sem doses programadas no período.")
    else:
        fora = sorted((r for r in adesao.registros if r.tomada and not ind_mod.no_horario(r)),
                      key=lambda r: (r.data, r.horario), reverse=True)
        sem = sorted((r for r in adesao.registros if r.sem_registro), key=lambda r: (r.data, r.horario), reverse=True)
        recusas = sorted((r for r in adesao.registros if r.recusada), key=lambda r: (r.data, r.horario), reverse=True)
        quadros([
            ("Registradas com atraso", str(ind.atrasadas), "mais de 1 hora depois do horário"),
            ("Registradas adiantadas", str(ind.adiantadas), "mais de 1 hora antes do horário"),
            ("Não tomadas", str(ind.recusadas), "marcadas como não tomadas, com motivo"),
            ("Sem registro", str(ind.sem_registro), "nenhuma marcação na dose"),
        ], alto=21)
        extras = []
        if ind.dias_sem_registro:
            extras.append(f"Dias sem nenhum registro de dose: {ind.dias_sem_registro}.")
        mudancas_n = sum(a.tipo == "alteracao" for a in alteracoes)
        if mudancas_n:
            extras.append(f"Alterações informadas no tratamento: {mudancas_n} (detalhes na seção 3).")
        if extras:
            texto(" ".join(extras), 8.5, "", SUAVE, 4.3)

        titulo("Doses marcadas como não tomadas", nivel=2, espaco=_alto_tabela(min(len(recusas), 6)),
               sub=f"As {MAX_OCORRENCIAS} mais recentes de {len(recusas)}." if len(recusas) > MAX_OCORRENCIAS else "")
        if not recusas:
            vazio("Nenhuma no período.")
        else:
            with pdf.table(col_widths=(16, 12, 28, 20, 34, 24), line_height=4.8, text_align="LEFT", padding=1,
                           **tabela) as t:
                fonte(8.5)
                t.row(["Data", _t("Horário"), "Medicamento", "Motivo", _t("Observação"), "Registrado por"])
                for r in recusas[:MAX_OCORRENCIAS]:
                    t.row([f"{r.data:%d/%m/%Y}", r.horario, _t(r.med.nome_completo), _t(r.recusa),
                           _t(r.recusa_obs or "-"), _t(ind_mod.rotulo_autor(r.por, r.via, nomes))])

        titulo("Doses registradas fora do horário", nivel=2, espaco=_alto_tabela(min(len(fora), 6)),
               sub=f"As {MAX_OCORRENCIAS} mais recentes de {len(fora)}." if len(fora) > MAX_OCORRENCIAS else "")
        if not fora:
            vazio("Nenhuma no período.")
        else:
            with pdf.table(col_widths=(16, 13, 34, 15, 13, 27), line_height=4.8, text_align="LEFT", padding=1,
                           **tabela) as t:
                fonte(8.5)
                t.row(["Data", "Horário", "Medicamento", "Registrada", _t("Diferença"), "Registrado por"])
                for r in fora[:MAX_OCORRENCIAS]:
                    t.row([f"{r.data:%d/%m/%Y}", r.horario, _t(r.med.nome_completo), r.tomado_em.strftime("%d/%m %H:%M"),
                           _diferenca(r.atraso_min or 0), _t(ind_mod.rotulo_autor(r.por, r.via, nomes))])

        titulo("Doses sem registro", nivel=2, espaco=_alto_tabela(min(len(sem), 6)))
        if not sem:
            vazio("Nenhuma no período.")
        else:
            por_dia = defaultdict(list)
            for r in sem:
                por_dia[r.data].append(f"{r.horario} {r.med.nome_completo}")
            dias = sorted(por_dia, reverse=True)
            if len(dias) > MAX_OCORRENCIAS:
                texto(f"Os {MAX_OCORRENCIAS} dias mais recentes de {len(dias)}.", 8.5, "", SUAVE, 4.3)
            with pdf.table(col_widths=(16, 84), line_height=4.8, text_align="LEFT", padding=1, **tabela) as t:
                fonte(8.5)
                t.row(["Data", "Doses sem registro (horário e medicamento)"])
                for d in dias[:MAX_OCORRENCIAS]:
                    t.row([f"{d:%d/%m/%Y}", _t("; ".join(sorted(por_dia[d])))])

        autores = ind_mod.quem_registrou(adesao.registros, sinais, nomes)
        titulo("Quem fez os registros", nivel=2, espaco=_alto_tabela(len(autores), 6, 26))
        if not autores:
            vazio("Nenhum registro no período.")
        else:
            with pdf.table(col_widths=(60, 20, 20), line_height=4.8, padding=1,
                           text_align=("LEFT", "CENTER", "CENTER"), **tabela) as t:
                fonte(8.5)
                t.row(["Quem registrou", "Doses", "Medidas"])
                for quem, nd, nm in autores:
                    t.row([_t(quem), str(nd), str(nm)])
            if any(q == "Sem informação" for q, _, _ in autores):
                texto("Sem informação: registros feitos antes de o app guardar quem registrou.", 8, "", SUAVE, 4)

    titulo("Observações do paciente e do cuidador", nivel=2, espaco=30)
    if anotacoes.strip():
        texto(anotacoes.strip(), 9.5)
    else:
        vazio("Nenhuma observação informada.")

    # ---------- 7. observações para a consulta ----------
    titulo("7. Observações para a consulta", espaco=70)
    fonte(9, "", SUAVE)
    pdf.cell(42, 5.5, _t("Próxima consulta registrada"))
    if proxima:
        fonte(9.5, "B")
        quando = f"{proxima.data:%d/%m/%Y}" + (f" às {proxima.hora}" if proxima.hora else "")
        extra = f" - {proxima.local}" if proxima.local else ""
        pdf.multi_cell(0, 5.5, _t(f"{quando} - {proxima.nome_tipo}: {proxima.titulo}{extra}"),
                       new_x="LMARGIN", new_y="NEXT")
    else:
        fonte(9.5)
        pdf.cell(0, 5.5, _t("Não informada"), new_x="LMARGIN", new_y="NEXT")

    titulo("Questões que o paciente deseja discutir", nivel=2, espaco=30)
    if perguntas.strip():
        texto(perguntas.strip(), 9.5)
    else:
        _linhas(pdf, largura, 3)

    titulo("Espaço para o médico", nivel=2, espaco=45)
    _linhas(pdf, largura, 6)

    return bytes(pdf.output())


def _secao_aplicacoes(pdf, meds, aplicacoes, nomes, titulo, vazio, texto, fonte, tabela) -> None:
    """Injetáveis: protocolo de rodízio cadastrado e histórico de locais de aplicação."""
    from services.injecoes import AVISO as AVISO_INJ, repeticoes
    injetaveis = [m for m in meds if m.injetavel]
    if not injetaveis:
        return
    titulo("Aplicações de injetáveis", nivel=2, espaco=_alto_tabela(min(len(aplicacoes), 6), 6, 30), sub=AVISO_INJ)
    for m in injetaveis:
        regra = (f"intervalo mínimo de {m.rotacao_dias} dias para repetir o mesmo local e lado"
                 if m.rotacao_dias else "sem rodízio cadastrado")
        locais = ", ".join(m.locais_aplicacao) or "não informados"
        rep = repeticoes(m, aplicacoes)
        extra = f" Aplicações antes do intervalo: {len(rep)}." if m.rotacao_dias else ""
        texto(f"{m.nome_completo}: locais indicados - {locais}; {regra}.{extra}", 8.5, "", SUAVE, 4.3)
    if not aplicacoes:
        vazio("Nenhuma aplicação registrada no período.")
        return
    nome_med = {m.id: m.nome_completo for m in meds}
    repetidas = {a.id for m in injetaveis for a, _ in repeticoes(m, aplicacoes)}
    lista = sorted(aplicacoes, key=lambda a: a.aplicado_em, reverse=True)
    with pdf.table(col_widths=(20, 30, 26, 24), line_height=4.6, text_align="LEFT", padding=1, **tabela) as t:
        fonte(8.5)
        t.row(["Data e hora", "Medicamento", _t("Local e lado"), "Registrado por"])
        for a in lista[:40]:
            linha = t.row()
            linha.cell(a.aplicado_em.strftime("%d/%m/%Y %H:%M"))
            linha.cell(_t(nome_med.get(a.medicamento_id, "-")))
            linha.cell(_t(a.onde + (" *" if a.id in repetidas else "")),
                       style=FontFace(emphasis="BOLD" if a.id in repetidas else ""))
            linha.cell(_t(ind_mod.rotulo_autor(a.registrado_por, a.registrado_via, nomes)))
    notas = []
    if repetidas:
        notas.append("* Mesmo local e lado antes do intervalo cadastrado.")
    if len(lista) > 40:
        notas.append(f"As 40 mais recentes de {len(lista)}.")
    if notas:
        texto(" ".join(notas), 8, "", SUAVE, 4)


def _secao_conferencia(pdf, res, titulo, vazio, texto, fonte, tabela) -> None:
    """Verificador de segurança: pontos para o profissional conferir (não é conclusão do app)."""
    from services.bulas import AVISO_FONTE, FONTE
    titulo("Pontos para conferência profissional", nivel=2, espaco=_alto_tabela(min(len(res.sinais), 5), 10, 30),
           sub="Sinais automáticos do app sobre os medicamentos em uso: duplicidade, mesmo princípio ativo, "
               f"alergia informada, mesmo grupo farmacológico e menções de interação em bula ({FONTE}). "
               "Não indicam que uma combinação seja proibida; servem para conferência do profissional. "
               "A ausência de sinal não garante ausência de interação. " + AVISO_FONTE)
    if not res.sinais:
        vazio("Nenhum ponto encontrado nos medicamentos com princípio ativo informado.")
    else:
        with pdf.table(col_widths=(18, 24, 58, 20), line_height=4.4, text_align="LEFT", padding=1, **tabela) as t:
            fonte(8.2)
            t.row(["Tipo", "Medicamentos", "O que foi encontrado", _t("Situação")])
            for sinal in res.sinais:
                detalhe = sinal.curto
                if sinal.trechos:
                    tr = sinal.trechos[0]
                    citacao = tr.texto if len(tr.texto) <= 260 else tr.texto[:257] + "..."
                    detalhe += f"\nFonte: {tr.fonte}: \"{citacao}\""
                if sinal.conferido:
                    quando = para_datetime(sinal.conferido["conferido_em"])
                    obs = sinal.conferido.get("observacao") or ""
                    situacao = f"Conferido em {quando:%d/%m/%Y}" + (f": {obs}" if obs else "")
                else:
                    situacao = "A conferir"
                t.row([_t(sinal.titulo), _t("\n".join(sinal.meds)), _t(detalhe), _t(situacao)])
    notas = []
    if res.sem_principio:
        notas.append("Sem princípio ativo informado (não conferidos): "
                     + ", ".join(m.nome_completo for m in res.sem_principio) + ".")
    if res.sem_bula:
        notas.append("Sem bula na base da FDA (interações não conferidas): " + ", ".join(res.sem_bula) + ".")
    if res.falhas:
        notas.append("Base de bulas indisponível no momento para: " + ", ".join(res.falhas) + ".")
    if notas:
        texto(" ".join(notas), 8, "", SUAVE, 4)


def _secao_sintomas(pdf, largura, sintomas, adesao, periodo, nomes, titulo, vazio, texto, fonte, tabela) -> None:
    from services.sintomas import AVISO as AVISO_SINTOMAS, HORAS_CONTEXTO, resumo
    titulo("5. Diário de sintomas", espaco=70,
           sub=AVISO_SINTOMAS + f" Na tabela, as doses programadas nas {HORAS_CONTEXTO} horas antes de cada sintoma.")
    if not sintomas:
        vazio("Nenhum sintoma registrado no período.")
        return
    res = resumo(sintomas)
    with pdf.table(col_widths=(34, 16, 18, 14, 18), line_height=5, padding=1.1,
                   text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER"), **tabela) as t:
        fonte(8.5)
        t.row(["Sintoma", "Registros", _t("Intensidade média"), "Maior", _t("Último registro")])
        for r in res:
            t.row([_t(r.sintoma), str(r.vezes), f"{r.media:.1f}".replace(".", ",") + "/10", f"{r.maior}/10",
                   r.ultimo.strftime("%d/%m/%Y")])

    titulo("Sintomas e medicamentos no período", nivel=2, espaco=70,
           sub="Círculos: sintomas (maior = mais intenso, número = intensidade). Traços: doses registradas.")
    _linha_tempo(pdf, largura, sintomas, adesao, periodo)

    titulo("Registros de sintomas", nivel=2, espaco=_alto_tabela(min(len(sintomas), 4), 12),
           sub=f"Os {MAX_OCORRENCIAS} mais recentes de {len(sintomas)}." if len(sintomas) > MAX_OCORRENCIAS else "")
    titulo_doses = "Doses programadas (dia, horário, medicamento) e registro"
    with pdf.table(col_widths=(14, 20, 22, 46, 23), line_height=4.2, text_align="LEFT", padding=1, **tabela) as t:
        fonte(8)
        t.row(["Data e hora", "Sintoma", "Medicamentos em uso", _t(f"{titulo_doses} nas {HORAS_CONTEXTO} h anteriores"),
               _t("Observação e registro")])
        for x in sorted(sintomas, key=lambda x: x.inicio, reverse=True)[:MAX_OCORRENCIAS]:
            doses = "\n".join(c.texto for c in x.contexto) or "Nenhuma dose programada"
            obs = (x.observacao + "\n" if x.observacao else "") + "Por: " + ind_mod.rotulo_autor(
                x.registrado_por, x.registrado_via, nomes)
            t.row([x.inicio.strftime("%d/%m/%Y\n%H:%M"),
                   _t(f"{x.sintoma}\nIntensidade {x.intensidade}/10\nDuração: {x.nome_duracao.lower()}"),
                   _t("\n".join(x.medicamentos) or "-"), _t(doses), _t(obs)])


def _linha_tempo(pdf, largura, sintomas, adesao, periodo) -> None:
    """Uma linha por sintoma e por medicamento, no mesmo eixo de datas."""
    nomes_s = sorted({s.sintoma.strip().capitalize() for s in sintomas})
    tomadas = [r for r in adesao.registros if r.tomada]
    nomes_m = sorted({r.med.nome_completo for r in adesao.registros})
    linhas = nomes_s + nomes_m
    passo = 7
    alto = passo * len(linhas)
    if pdf.get_y() + alto + 18 > pdf.h - 16:
        pdf.add_page()
    x0, y0 = pdf.l_margin + 40, pdf.get_y() + 2
    w = largura - 42
    t0 = datetime.combine(periodo.inicio, datetime.min.time())
    t1 = datetime.combine(periodo.fim, datetime.min.time()) + timedelta(days=1)
    span = (t1 - t0).total_seconds()

    def px(t):
        t = t.replace(tzinfo=None)
        return x0 + w * min(max((t - t0).total_seconds() / span, 0), 1)

    def py(nome):
        return y0 + passo * linhas.index(nome) + passo / 2

    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.15)
    for i, nome in enumerate(linhas):
        y = py(nome)
        if i == len(nomes_s) and nomes_s:            # separa sintomas de medicamentos
            pdf.set_draw_color(*SUAVE)
            pdf.line(pdf.l_margin, y - passo / 2, x0 + w, y - passo / 2)
            pdf.set_draw_color(*LINHA)
        pdf.line(x0, y, x0 + w, y)
        pdf.set_font("Helvetica", "B" if i < len(nomes_s) else "", 7.5)
        pdf.set_text_color(*TINTA)
        pdf.set_xy(pdf.l_margin, y - 2)
        pdf.cell(39, 4, _t(nome)[:30])
    # datas
    dias = (periodo.fim - periodo.inicio).days + 1
    n = min(6, dias)
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(*SUAVE)
    for i in range(n):
        d = periodo.inicio + timedelta(days=round(i * (dias - 1) / max(n - 1, 1)))
        x = px(datetime.combine(d, datetime.min.time()) + timedelta(hours=12))
        pdf.set_draw_color(*LINHA)
        pdf.line(x, y0, x, y0 + alto)
        pdf.set_xy(x - 8, y0 + alto + 0.8)
        pdf.cell(16, 4, f"{d:%d/%m}", align="C")
    # doses
    pdf.set_draw_color(*SERIES_IND["adesao"])
    pdf.set_line_width(0.45)
    for r in tomadas:
        x, y = px(r.tomado_em.astimezone(FUSO_PDF)), py(r.med.nome_completo)
        pdf.line(x, y - 2, x, y + 2)
    # sintomas
    for s in sorted(sintomas, key=lambda s: s.intensidade):
        x, y = px(s.inicio), py(s.sintoma.strip().capitalize())
        raio = 0.9 + s.intensidade * 0.2
        pdf.set_fill_color(*SERIES_IND["pontualidade"])
        pdf.set_draw_color(*BRANCO)
        pdf.set_line_width(0.3)
        pdf.circle(x, y, raio, style="FD")
        if raio >= 1.9:
            pdf.set_font("Helvetica", "B", 5.5)
            pdf.set_text_color(*BRANCO)
            pdf.set_xy(x - 2, y - 1.5)
            pdf.cell(4, 3, str(s.intensidade), align="C")
    pdf.set_text_color(*TINTA)
    pdf.set_y(y0 + alto + 7)


def _secoes_painel(pdf, adesao, sinais, nomes, titulo, vazio, texto, fonte, tabela) -> None:
    """Seções 3 a 5 do PDF do painel de inteligência."""
    regs = adesao.registros
    horarios = ind_mod.por_horario(regs)
    titulo("3. Horários com mais atrasos e faltas", espaco=_alto_tabela(min(len(horarios), 8)),
           sub="Por horário cadastrado: doses registradas mais de 1 hora depois e doses sem nenhum registro. "
               "Só aparecem os horários com alguma ocorrência.")
    if not horarios:
        vazio("Nenhum atraso nem dose sem registro no período.")
    else:
        with pdf.table(col_widths=(20, 20, 20, 20, 20), line_height=5, padding=1.1, text_align="CENTER", **tabela) as t:
            fonte(8.5)
            t.row([_t("Horário"), "Doses programadas", "Com atraso", "Sem registro", "Total de ocorrências"])
            for h in horarios:
                t.row([h.horario, str(h.programadas), str(h.atrasadas), str(h.sem_registro), str(h.problemas)])

    dias = ind_mod.nao_registradas_por_dia(regs)
    titulo("4. Histórico de doses não registradas", espaco=_alto_tabela(min(len(dias), 6), 7),
           sub="Dias com doses sem registro e, à parte, doses marcadas como não tomadas (com motivo informado)." +
               (f" Os {MAX_OCORRENCIAS} dias mais recentes de {len(dias)}." if len(dias) > MAX_OCORRENCIAS else ""))
    if not dias:
        vazio("Todas as doses do período tiveram registro.")
    else:
        with pdf.table(col_widths=(16, 50, 34), line_height=4.8, text_align="LEFT", padding=1, **tabela) as t:
            fonte(8.5)
            t.row(["Data", "Sem registro (horário e medicamento)", "Não tomadas (motivo)"])
            for d, sem, rec in dias[:MAX_OCORRENCIAS]:
                t.row([f"{d:%d/%m/%Y}",
                       _t("; ".join(f"{r.horario} {r.med.nome_completo}" for r in sorted(sem, key=lambda r: r.horario)) or "-"),
                       _t("; ".join(f"{r.horario} {r.med.nome_completo} ({r.recusa})"
                                    for r in sorted(rec, key=lambda r: r.horario)) or "-")])

    autores = ind_mod.por_autor(regs, sinais, nomes)
    titulo("5. Registros do paciente e dos cuidadores", espaco=_alto_tabela(len(autores), 6, 26),
           sub="Quantos registros cada pessoa fez no período. Pontualidade = doses marcadas por ela até 1 hora "
               "antes ou depois do horário.")
    if not autores:
        vazio("Nenhum registro no período.")
    else:
        with pdf.table(col_widths=(40, 15, 15, 15, 15), line_height=4.8, padding=1,
                       text_align=("LEFT", "CENTER", "CENTER", "CENTER", "CENTER"), **tabela) as t:
            fonte(8.5)
            t.row(["Quem registrou", "Doses registr.", "Pontualidade", "Não tomadas", "Medidas"])
            for a in autores:
                t.row([_t(a.quem), str(a.doses), _pct(a.pontualidade), str(a.recusas), str(a.medidas)])
        if any(a.quem == "Sem informação" for a in autores):
            texto("Sem informação: registros feitos antes de o app guardar quem registrou.", 8, "", SUAVE, 4)


def _alto_tabela(linhas: int, por_linha: float = 6, extra: float = 22) -> float:
    """Espaço que a tabela precisa (para não deixar o título sozinho nem partir tabelas curtas)."""
    return extra + linhas * por_linha + 16


def _linhas(pdf: FPDF, largura: float, n: int) -> None:
    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.2)
    for _ in range(n):
        if pdf.get_y() > pdf.h - 24:
            break
        pdf.ln(7.5)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + largura, pdf.get_y())
    pdf.ln(2)


# ---------------------------------------------------------------- gráficos
def _grafico_linhas(pdf: FPDF, largura: float, series: list[tuple[str, tuple, list[tuple[datetime, int]]]],
                    metas: list[int] | None = None, faixa: tuple[int, int] | None = None,
                    rotulo_meta: str = "meta", limite: tuple[int, int] | None = None, sufixo: str = "",
                    folga_min: float = 5) -> None:
    series = [s for s in series if s[2]]
    if not series:
        return
    alto = 46
    if pdf.get_y() + alto + 16 > pdf.h - 16:
        pdf.add_page()
    x0, y0 = pdf.l_margin + 10, pdf.get_y() + 3
    w = largura - 10 - 22          # sobra à direita para o nome das linhas
    base = y0 + alto

    valores = [v for _, _, pts in series for _, v in pts] + list(metas or []) + list(faixa or [])
    vmin, vmax = min(valores), max(valores)
    folga = max((vmax - vmin) * 0.12, folga_min)
    vmin, vmax = max(vmin - folga, 0), vmax + folga
    faixa_y = vmax - vmin
    passo_y = (1 if faixa_y <= 8 else 2 if faixa_y <= 20 else 5 if faixa_y <= 40 else
               10 if faixa_y <= 80 else 20 if faixa_y <= 200 else 50)
    vmin = (int(vmin) // passo_y) * passo_y
    vmax = -(-int(vmax) // passo_y) * passo_y
    if limite:
        vmin, vmax = max(vmin, limite[0]), min(vmax, limite[1])
    if vmax <= vmin:
        vmax = vmin + passo_y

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
        pdf.cell(40, 3.5, f"faixa de referência {faixa[0]}-{faixa[1]}")
    # grade
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*SUAVE)
    pdf.set_draw_color(*LINHA)
    pdf.set_line_width(0.15)
    v = vmin
    while v <= vmax:
        pdf.line(x0, py(v), x0 + w, py(v))
        pdf.set_xy(pdf.l_margin, py(v) - 2)
        pdf.cell(9, 4, f"{v}{sufixo}", align="R")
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
        pdf.cell(12, 3.3, f"{rotulo_meta} {m}{sufixo}", align="R", fill=True)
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
        pdf.cell(21, 4, _t(nome))
    pdf.set_text_color(*TINTA)
    pdf.set_y(base + 7)
