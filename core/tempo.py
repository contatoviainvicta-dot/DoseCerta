"""Datas e horas no fuso do paciente."""
from datetime import date, datetime, timedelta

from core.config import FUSO

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro"]
DIAS_SEMANA = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira",
               "Sexta-feira", "Sábado", "Domingo"]


def agora() -> datetime:
    return datetime.now(FUSO)


def hoje() -> date:
    return agora().date()


def minutos(hhmm: str) -> int:
    h, m = str(hhmm).split(":")[:2]
    return int(h) * 60 + int(m)


def hhmm(dt: datetime) -> str:
    return dt.astimezone(FUSO).strftime("%H:%M")


def para_data(valor) -> date:
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    return date.fromisoformat(str(valor)[:10])


def para_datetime(valor) -> datetime:
    if isinstance(valor, datetime):
        dt = valor
    else:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=FUSO)
    return dt.astimezone(FUSO)


def data_curta(d: date) -> str:
    return f"{d.day} {MESES[d.month - 1]}"


def data_extenso(d: date) -> str:
    return f"{DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES_LONGOS[d.month - 1]}"


def quando(dt: datetime) -> str:
    d = dt.astimezone(FUSO).date()
    h = hoje()
    rotulo = "Hoje" if d == h else "Ontem" if d == h - timedelta(days=1) else data_curta(d)
    return f"{rotulo}, {hhmm(dt)}"


def saudacao() -> str:
    h = agora().hour
    return "Bom dia" if h < 12 else "Boa tarde" if h < 18 else "Boa noite"
