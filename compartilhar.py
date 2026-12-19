"""Conta compartilhada: o paciente convida, o cuidador entra com o próprio login."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import quote

from core.tempo import agora
from services.autenticacao import ErroConta

CONVITE_HORAS = 48
_LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # sem 0/O e 1/I/L, que confundem


def normalizar_codigo(codigo: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (codigo or "").upper())


def _hash(codigo: str) -> str:
    return "sha256$" + hashlib.sha256(normalizar_codigo(codigo).encode()).hexdigest()


def gerar_convite(repo, paciente_id: str) -> str:
    """Cria um código como 'K7QM-3XPA', válido por 48 horas e uma vez só."""
    cru = "".join(secrets.choice(_LETRAS) for _ in range(8))
    repo.criar_convite(_hash(cru), paciente_id, agora() + timedelta(hours=CONVITE_HORAS))
    return f"{cru[:4]}-{cru[4:]}"


ERRO_PROPRIO = ("Este convite foi criado por você mesmo. Envie o link para a pessoa que vai acompanhar você: "
                "ela abre no celular dela e entra com o e-mail dela. Para testar neste aparelho, abra o link "
                "numa janela anônima do navegador.")


def consultar(repo, codigo: str) -> dict | None:
    """Olha o convite sem gastar: {"paciente_id", "nome", "valido"} ou None."""
    if len(normalizar_codigo(codigo)) != 8:
        return None
    return repo.ver_convite(_hash(codigo))


def aceitar(repo, codigo: str, cuidador_id: str) -> str:
    """Devolve o id do paciente. Erro com mensagem pronta se o código não vale."""
    if len(normalizar_codigo(codigo)) != 8:
        raise ErroConta("O código tem 8 letras e números, como K7QM-3XPA.")
    info = repo.ver_convite(_hash(codigo))
    if info and info["paciente_id"] == cuidador_id:
        raise ErroConta(ERRO_PROPRIO)
    paciente = repo.aceitar_convite(_hash(codigo), cuidador_id)
    if not paciente:
        raise ErroConta("Código errado, vencido ou já usado. Peça um código novo para a pessoa.")
    return paciente


def link_convite(url_app: str, codigo: str) -> str:
    base = (url_app or "").split("?")[0].split("/~/")[0].rstrip("/")   # no Streamlit Cloud o app roda em /~/+/
    return f"{base}/?convite={normalizar_codigo(codigo)}" if base else ""


def mensagem_whatsapp(nome_paciente: str, codigo: str, link: str) -> str:
    quem = nome_paciente or "eu"
    texto = (f"Oi! Quero que você me ajude a acompanhar meus remédios no DoseCerta.\n"
             f"1. Abra: {link}\n" if link else "Oi! Quero que você me ajude a acompanhar meus remédios no DoseCerta.\n")
    texto += (f"{'2' if link else '1'}. Entre ou crie sua conta com o seu e-mail.\n"
              f"{'3' if link else '2'}. Se pedir, use o código {codigo} (vale {CONVITE_HORAS} horas).\n"
              f"— {quem}")
    return quote(texto)


def nome_exibicao(conta: dict) -> str:
    return (conta.get("nome") or "").strip() or conta.get("email", "")
