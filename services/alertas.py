"""Mensagens para o cuidador (WhatsApp) e som do alarme."""
from __future__ import annotations

import io
import math
import re
import struct
import wave
from functools import lru_cache
from urllib.parse import quote

from core.modelos import Dose, Medicamento, Perfil, plural


def telefone_internacional(tel: str | None) -> str:
    n = re.sub(r"\D", "", tel or "")
    if n and len(n) <= 11:      # número brasileiro sem o 55
        n = "55" + n
    return n


def link_whatsapp(tel: str | None, mensagem: str) -> str:
    return f"https://wa.me/{telefone_internacional(tel)}?text={quote(mensagem)}"


def msg_atraso(perfil: Perfil, doses: list[Dose]) -> str:
    lista = ", ".join(f"{d.med.nome_completo} ({d.horario})" for d in doses)
    quem = perfil.nome or "O paciente"
    return (f"Olá, {perfil.cuidador_primeiro_nome}! Aviso do DoseCerta: {quem} está com "
            f"dose atrasada há mais de 1 hora: {lista}.")


def msg_estoque(perfil: Perfil, m: Medicamento, dias: int | None) -> str:
    quem = perfil.nome or "casa"
    return (f"Olá, {perfil.cuidador_primeiro_nome}! O remédio {m.nome_completo} de {quem} está acabando: "
            f"restam {plural(m.estoque, m.unidade)} ({dias} dias). Pode ajudar a comprar?")


def link_compra(m: Medicamento) -> str:
    return "https://www.google.com/search?q=" + quote(f"comprar {m.nome_completo} farmácia")


@lru_cache(maxsize=1)
def som_alarme() -> bytes:
    """Três bipes curtos (WAV gerado em código, sem arquivo externo)."""
    taxa, amostras = 22050, []
    for inicio in (0.0, 0.35, 0.7):
        while len(amostras) < int(inicio * taxa):
            amostras.append(0)
        for i in range(int(0.25 * taxa)):
            env = min(1, i / 200, (0.25 * taxa - i) / 200)
            amostras.append(int(16000 * env * math.sin(2 * math.pi * 880 * i / taxa)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(b"".join(struct.pack("<h", a) for a in amostras))
    return buf.getvalue()
