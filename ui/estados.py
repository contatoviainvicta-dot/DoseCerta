"""Palavras de estado da dose: as mesmas em todas as telas.

O app só sabe o que alguém REGISTROU. "Registrada" não confirma que o remédio foi tomado,
e nenhuma tela afirma que uma dose foi ou não "administrada".
"""
from ui.componentes import e, status_badge

PROGRAMADA = "Programada"                 # ainda não chegou a hora
NA_HORA = "Hora de registrar"             # está no horário
ATRASADA = "Atrasada"                     # hoje: passou do horário e ninguém registrou
SEM_REGISTRO = "Sem registro"             # dia que já passou e ninguém registrou
REGISTRADA = "Registrada"                 # alguém marcou no app
NAO_TOMADA = "Marcada como não tomada"    # alguém avisou que a dose não será tomada (com motivo)

LEGENDA = [
    (PROGRAMADA, "mu", "Ainda não chegou a hora."),
    (NA_HORA, "wa", "Está no horário da dose."),
    (ATRASADA, "bad", "Hoje: passou do horário e ninguém registrou."),
    (SEM_REGISTRO, "bad", "Dia que já passou e ninguém registrou."),
    (REGISTRADA, "ok", "Alguém marcou a dose no app. Isso não confirma que o remédio foi tomado."),
    (NAO_TOMADA, "mu", "Alguém avisou que a dose não será tomada, com o motivo."),
]


def legenda_html() -> str:
    """Lista "selo · explicação" para um quadro "O que quer dizer cada estado"."""
    return '<div class="dc dc-legenda-estados">' + "".join(
        f'<div class="it">{status_badge(rotulo, tom)}<span>{e(texto)}</span></div>' for rotulo, tom, texto in LEGENDA
    ) + "</div>"
