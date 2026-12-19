"""Contas: criar com e-mail e senha, entrar e conferir a senha.

A senha nunca é guardada. O banco recebe só um resumo (hash scrypt) com um
"sal" aleatório, que não dá para desfazer.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from core.tempo import agora, para_datetime
from services.telegram_envio import enviar_mensagem

SENHA_MINIMA = 6
CODIGO_VALIDADE_MIN = 15
CODIGO_TENTATIVAS = 5
_N, _R, _P = 2 ** 14, 8, 1
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErroConta(Exception):
    """Mensagem pronta para mostrar na tela."""


def normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${h.hex()}"


def senha_confere(senha: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, h = guardado.split("$")
        novo = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(novo.hex(), h)


_HASH_FALSO = gerar_hash(secrets.token_hex(8))  # mesmo tempo de resposta quando o e-mail não existe


def _conferir_nova(senha: str, confirmacao: str) -> None:
    if len(senha) < SENHA_MINIMA:
        raise ErroConta(f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")
    if senha != confirmacao:
        raise ErroConta("As duas senhas não são iguais.")


def cadastrar(repo, email: str, senha: str, confirmacao: str) -> dict:
    email = normalizar_email(email)
    if not _EMAIL.match(email):
        raise ErroConta("Digite um e-mail válido, como nome@gmail.com.")
    _conferir_nova(senha, confirmacao)
    if repo.buscar_usuario(email):
        raise ErroConta("Já existe uma conta com este e-mail. Use a opção Entrar.")
    usuario = repo.criar_usuario(email, gerar_hash(senha))
    repo.adotar_dados_antigos(usuario["id"])
    return {"id": usuario["id"], "email": usuario["email"]}


def entrar(repo, email: str, senha: str) -> dict:
    email = normalizar_email(email)
    usuario = repo.buscar_usuario(email) if email else None
    if not senha_confere(senha, usuario["senha_hash"] if usuario else _HASH_FALSO) or not usuario:
        raise ErroConta("E-mail ou senha incorretos.")
    repo.registrar_acesso(usuario["id"])
    return {"id": usuario["id"], "email": usuario["email"]}


def trocar_senha(repo, email: str, atual: str, nova: str, confirmacao: str) -> None:
    usuario = repo.buscar_usuario(normalizar_email(email))
    if not usuario or not senha_confere(atual, usuario["senha_hash"]):
        raise ErroConta("A senha atual está errada.")
    _conferir_nova(nova, confirmacao)
    repo.salvar_senha(usuario["id"], gerar_hash(nova))


# ---------- "Esqueci minha senha" ----------
def _hash_codigo(codigo: str) -> str:
    return "sha256$" + hashlib.sha256(codigo.encode()).hexdigest()


def enviar_codigo(repo, email: str) -> None:
    """Manda um código de 6 números pelo Telegram da conta. Não diz se o e-mail existe."""
    usuario = repo.buscar_usuario(normalizar_email(email))
    if not usuario:
        return
    chat = repo.telegram_da_conta(usuario["id"])
    token = repo.obter_config("telegram_token")
    if not chat or not token:
        return
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    repo.salvar_codigo(usuario["id"], _hash_codigo(codigo), agora() + timedelta(minutes=CODIGO_VALIDADE_MIN))
    enviar_mensagem(token, chat, f"🔑 Seu código para criar uma senha nova no DoseCerta: {codigo}\n"
                                 f"Vale {CODIGO_VALIDADE_MIN} minutos. Se não foi você que pediu, ignore.")


def redefinir_com_codigo(repo, email: str, codigo: str, nova: str, confirmacao: str) -> dict:
    usuario = repo.buscar_usuario(normalizar_email(email))
    erro = ErroConta("Código errado ou vencido. Peça um código novo.")
    if not usuario or not usuario.get("codigo_hash") or not usuario.get("codigo_expira"):
        raise erro
    if usuario.get("codigo_tentativas", 0) >= CODIGO_TENTATIVAS or para_datetime(usuario["codigo_expira"]) < agora():
        raise erro
    if not hmac.compare_digest(_hash_codigo(re.sub(r"\D", "", codigo or "")), usuario["codigo_hash"]):
        repo.contar_tentativa(usuario["id"], usuario.get("codigo_tentativas", 0) + 1)
        raise erro
    _conferir_nova(nova, confirmacao)
    repo.salvar_senha(usuario["id"], gerar_hash(nova))
    return {"id": usuario["id"], "email": usuario["email"]}
