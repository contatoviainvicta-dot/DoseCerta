"""Contas: criar com e-mail e senha, entrar e conferir a senha.

A senha nunca é guardada. O banco recebe só um resumo (hash scrypt) com um
"sal" aleatório, que não dá para desfazer.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

SENHA_MINIMA = 6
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


def cadastrar(repo, email: str, senha: str, confirmacao: str) -> dict:
    email = normalizar_email(email)
    if not _EMAIL.match(email):
        raise ErroConta("Digite um e-mail válido, como nome@gmail.com.")
    if len(senha) < SENHA_MINIMA:
        raise ErroConta(f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")
    if senha != confirmacao:
        raise ErroConta("As duas senhas não são iguais.")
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
