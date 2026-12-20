"""Dados de exemplo para conhecer o app."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from core.config import FUSO
from core.modelos import Medicamento
from core.tempo import agora, hoje, minutos
from services import sintomas


def carregar_exemplo(repo, nome: str = "") -> None:
    repo.apagar_tudo()
    dia_hoje = hoje()
    inicio = dia_hoje - timedelta(days=30)
    base = [
        ("Losartana", "50mg", "comprimido", ["07:00"], "Em jejum", 26, 30),
        ("Metformina", "850mg", "comprimido", ["08:00", "13:00", "19:30"], "Após as refeições", 6, 60),
        ("Vitamina D", "2.000 UI", "cápsula", ["14:00"], "Junto com uma refeição", 52, 60),
        ("Sinvastatina", "20mg", "comprimido", ["21:00"], "Antes de dormir", 8, 30),
    ]
    meds = []
    for nome_med, dose, un, horarios, instr, estoque, caixa in base:
        meds.append(repo.criar_medicamento({
            "nome": nome_med, "dose": dose, "unidade": un, "qtd_por_dose": 1, "horarios": horarios,
            "instrucao": instr, "estoque": estoque, "caixa": caixa, "desde": inicio,
        }))
    try:  # remédio semanal precisa do arquivo database/18_calendario.sql
        meds.append(repo.criar_medicamento({
            "nome": "Alendronato", "dose": "70mg", "unidade": "comprimido", "qtd_por_dose": 1, "horarios": ["06:30"],
            "instrucao": "Em jejum, com um copo de água", "estoque": 2, "caixa": 4, "desde": inicio,
            "frequencia": "semanal", "dias_semana": [inicio.weekday()]}))
    except Exception:
        pass
    try:  # injeção precisa do arquivo database/19_injecoes.sql
        meds.append(repo.criar_medicamento({
            "nome": "Insulina NPH", "dose": "100 UI/mL", "unidade": "aplicação", "qtd_por_dose": 1,
            "horarios": ["22:00"], "instrucao": "Conforme orientação médica", "estoque": 20, "caixa": 30,
            "desde": inicio, "injetavel": True, "locais_aplicacao": ["Abdômen", "Coxa", "Braço"], "rotacao_dias": 5}))
    except Exception:
        pass

    falhas = {(2, "Metformina", "13:00"), (7, "Metformina", "19:30"), (7, "Sinvastatina", "21:00"),
              (10, "Vitamina D", "14:00"), (15, "Metformina", "13:00"), (19, "Sinvastatina", "21:00"),
              (22, "Metformina", "19:30"), (22, "Losartana", "07:00"), (25, "Vitamina D", "14:00"),
              (28, "Metformina", "13:00")}
    linhas, atual = [], agora()
    for i in range(30, -1, -1):
        dia = dia_hoje - timedelta(days=i)
        for m in meds:
            if not Medicamento.de_dict(m).programado_em(dia):
                continue
            for h in m["horarios"]:
                if (i, m["nome"], h) in falhas:
                    continue
                if i == 0 and (m["nome"] == "Vitamina D" or minutos(h) + 30 > atual.hour * 60 + atual.minute):
                    continue  # hoje: só o que já passou, e a Vitamina D fica atrasada de propósito
                hh, mm = map(int, h.split(":"))
                tomado = datetime.combine(dia, time(hh, mm), FUSO) + timedelta(minutes=(i * 7 + mm) % 14)
                linhas.append({"medicamento_id": m["id"], "data": dia, "horario": h, "tomado_em": tomado})
    repo.inserir_doses(linhas)

    def em(dias, h):
        hh, mm = map(int, h.split(":"))
        return datetime.combine(dia_hoje - timedelta(days=dias), time(hh, mm), FUSO)

    repo.criar_sinal("pressao", 146, 92, em(2, "08:10"))
    repo.criar_sinal("glicemia", 104, None, em(2, "07:45"))
    repo.criar_sinal("glicemia", 118, None, em(1, "07:50"))
    repo.criar_sinal("pressao", 132, 84, em(1, "08:05"))
    try:  # recusas, batimentos e peso precisam do arquivo database/14_recusas_sinais.sql
        por_nome = {m["nome"]: m["id"] for m in meds}
        repo.recusar_dose(por_nome["Metformina"], dia_hoje - timedelta(days=7), "19:30", "Passando mal",
                          "Enjoo forte depois do jantar")
        repo.recusar_dose(por_nome["Sinvastatina"], dia_hoje - timedelta(days=7), "21:00", "Passando mal")
        for dias, bpm, peso in ((20, 78, 742), (13, 74, 739), (6, 81, 736), (1, 72, 733)):
            repo.criar_sinal("frequencia", bpm, None, em(dias, "08:15"))
            repo.criar_sinal("peso", peso, None, em(dias, "07:30"))
    except Exception:
        pass
    try:  # histórico de alterações precisa do arquivo database/15_alteracoes.sql
        repo.registrar_alteracao(next(m["id"] for m in meds if m["nome"] == "Metformina"), "Metformina 850mg",
                                 "alteracao", "Horários: 08:00, 19:30 → 08:00, 13:00, 19:30",
                                 "Orientação do endocrinologista")
    except Exception:
        pass
    try:  # locais das aplicações de insulina (rodízio de 5 dias; no dia 2 repetiu o local de 4 dias antes)
        insulina = next(m for m in meds if m.get("injetavel"))
        sitios = [("Abdômen", "esquerdo"), ("Coxa", "direito"), ("Braço", "esquerdo"),
                  ("Abdômen", "direito"), ("Coxa", "esquerdo"), ("Braço", "direito")]
        for i in range(14, 0, -1):
            local, lado = sitios[i % 6] if i != 2 else sitios[6 % 6]
            repo.registrar_aplicacao({"medicamento_id": insulina["id"], "data": dia_hoje - timedelta(days=i),
                                      "horario": "22:00", "aplicado_em": em(i, "22:05"), "local": local, "lado": lado,
                                      "observacao": ""})
    except Exception:
        pass
    try:  # consultas, exames e vacinas (arquivos 11 e 18)
        for dias, tipo, titulo, hora, local in ((6, "retorno", "Cardiologista Dr. Paulo", "14:30", "Hospital Santa Luzia"),
                                                (12, "exame", "Exame de sangue (jejum de 8 horas)", "07:30", "Laboratório Central"),
                                                (18, "vacina", "Vacina da gripe", None, "Posto de saúde")):
            repo.salvar_consulta(None, {"tipo": tipo, "titulo": titulo, "data": dia_hoje + timedelta(days=dias),
                                        "hora": hora, "local": local, "observacao": ""})
    except Exception:
        pass
    try:  # diário de sintomas precisa do arquivo database/17_sintomas.sql
        em_uso = sintomas.em_uso([Medicamento.de_dict(m) for m in meds], dia_hoje)
        for dias, hora, nome_s, intens, dur, obs in (
                (16, "09:10", "Tontura", 4, "menos_1h", "Ao levantar da cama"),
                (9, "08:40", "Tontura", 6, "1_6h", "Precisou sentar por alguns minutos"),
                (9, "21:30", "Náusea", 3, "menos_1h", ""),
                (3, "15:20", "Dor de cabeça", 5, "1_6h", ""),
                (2, "08:50", "Tontura", 7, "1_6h", "Mais forte que nas outras vezes")):
            repo.criar_sintoma(sintomas.dados(nome_s, intens, em(dias, hora), dur, obs, em_uso))
    except Exception:
        pass
    repo.salvar_perfil(nome=nome or "Helena", iniciado_em=inicio, cuidador_nome="Mariana Souza",
                       cuidador_relacao="Filha", cuidador_telefone="")
    try:  # alergias precisam do arquivo database/20_seguranca_medicamentos.sql
        repo.salvar_perfil(alergias=["Penicilina"])
    except Exception:
        pass
