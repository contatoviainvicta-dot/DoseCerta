"""Constantes e configurações do DoseCerta."""
from zoneinfo import ZoneInfo

import streamlit as st


def segredo(nome: str, padrao=None):
    """Lê um valor de st.secrets sem quebrar quando o arquivo de segredos não existe."""
    try:
        return st.secrets.get(nome, padrao)
    except Exception:
        return padrao


FUSO = ZoneInfo(segredo("FUSO_HORARIO", "America/Sao_Paulo"))

# Paletas de cores (variáveis CSS). "contraste" é pensada para baixa visão.
PALETAS = {
    "petroleo": {  # Design system DoseCerta 2.0
        "p": "#115E69", "ps": "#E4F0F1", "ok": "#12805C", "oks": "#E0F2EB", "bg": "#F5F8F8",
        "card": "#FFFFFF", "ink": "#172B32", "mu": "#5F717A", "line": "#E2E9EB",
        "wa": "#8A5A00", "was": "#FBEFD8", "bad": "#C94C4C", "bads": "#FBE8E8",
        "amber": "#D99A32", "bw": "1px", "sh": "0 1px 2px rgba(23,43,50,.04),0 8px 24px rgba(23,43,50,.06)",
        "grad": "linear-gradient(135deg,#115E69 0%,#0F6F6A 55%,#12805C 100%)",
    },
    "contraste": {
        "p": "#00356B", "ps": "#DCE8F5", "ok": "#00653A", "oks": "#D2EFDF", "bg": "#FFFFFF",
        "card": "#FFFFFF", "ink": "#000000", "mu": "#26323A", "line": "#56656E",
        "wa": "#5C3B00", "was": "#FFE48F", "bad": "#8E1616", "bads": "#F9D4D4",
        "amber": "#C98A00", "bw": "2px", "sh": "none", "grad": "#00356B",
    },
}
NOMES_PALETA = {"petroleo": "Padrão", "contraste": "Alto contraste"}

# Tamanho base do texto em px (todo o app escala a partir dele)
TAMANHOS_FONTE = {"padrao": 17, "grande": 21}
NOMES_FONTE = {"padrao": "Padrão", "grande": "Extra grande"}

UNIDADES = ["comprimido", "cápsula", "dose", "aplicação"]
INSTRUCOES = [
    "Em jejum", "Após o café da manhã", "Após o almoço", "Após o jantar",
    "Antes de dormir", "Junto com uma refeição",
]
HORARIOS_PADRAO = ["08:00", "13:00", "20:00", "06:00", "16:00", "22:00"]

# Regras de alerta
ESTOQUE_DIAS_VERMELHO = 3
ESTOQUE_DIAS_AMARELO = 10
ATRASO_AVISO_MIN = 60           # dose atrasada: avisa o cuidador depois de 1 hora
LEMBRETE_JANELA_MIN = 90        # depois disso o lembrete sonoro para de tocar
LEMBRETE_REPETIR_MIN = 5        # alarme insistente repete a cada 5 minutos
AGUA_INTERVALO_MIN = 120
AGUA_HORAS = (8, 20)

# Metas gerais (o médico pode definir outras)
META_PRESSAO = (140, 90)        # abaixo de 140 / 90 mmHg
META_GLICEMIA = (70, 130)       # entre 70 e 130 mg/dL
META_FREQUENCIA = (50, 100)     # entre 50 e 100 bpm, em repouso
MOTIVOS_RECUSA = ["Efeito colateral", "Passando mal", "Orientação médica", "Remédio acabou",
                  "Não quis tomar", "Outro motivo"]

DIAS_RELATORIO = 30

# Diário de sintomas
SINTOMAS_COMUNS = ["Tontura", "Náusea", "Dor de cabeça", "Sonolência", "Fadiga", "Dor abdominal", "Diarreia"]
DURACOES_SINTOMA = {"menos_1h": "Menos de 1 hora", "1_6h": "De 1 a 6 horas", "6_24h": "De 6 a 24 horas",
                    "mais_1d": "Mais de 1 dia", "continua": "Ainda presente"}

# Injeções: locais de aplicação mais comuns (o paciente escolhe os da orientação recebida)
LOCAIS_APLICACAO = ["Abdômen", "Coxa", "Braço", "Glúteo"]
LADOS = {"esquerdo": "Esquerdo", "direito": "Direito"}
