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
SESSAO_DIAS = 30             # "continuar conectado" dura 30 dias sem uso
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


# ---------- limite de tentativas (arquivo database/24) ----------
LOGIN_TENTATIVAS = 5         # senhas erradas seguidas…
LOGIN_BLOQUEIO_MIN = 15      # …bloqueiam o e-mail por 15 minutos


def _chave_login(email: str) -> str:
    """Resumo do e-mail: o banco não guarda o e-mail de quem errou a senha."""
    return "sha256$" + hashlib.sha256(normalizar_email(email).encode()).hexdigest()


def _erro_bloqueio(ate) -> ErroConta:
    minutos = max(1, int((para_datetime(ate) - agora()).total_seconds() // 60) + 1)
    return ErroConta(f"Muitas tentativas com senha errada. Por segurança, espere {minutos} min e tente de novo, "
                     "ou use Esqueci minha senha.")


def _situacao(repo, chave: str):
    try:
        return repo.login_situacao(chave)
    except Exception:   # arquivo database/24 ainda não rodado: entra sem o limite
        return None


def entrar(repo, email: str, senha: str) -> dict:
    email = normalizar_email(email)
    chave = _chave_login(email)
    if email and (ate := _situacao(repo, chave)):
        raise _erro_bloqueio(ate)          # mesmo texto exista a conta ou não
    usuario = repo.buscar_usuario(email) if email else None
    if not senha_confere(senha, usuario["senha_hash"] if usuario else _HASH_FALSO) or not usuario:
        if email:
            try:
                ate = repo.login_falhou(chave, usuario["id"] if usuario else None)
            except Exception:
                ate = None
            if ate:
                raise _erro_bloqueio(ate)
        raise ErroConta("E-mail ou senha incorretos.")
    try:
        repo.login_ok(chave)
    except Exception:
        pass
    repo.registrar_acesso(usuario["id"])
    return {"id": usuario["id"], "email": usuario["email"]}


def trocar_senha(repo, email: str, atual: str, nova: str, confirmacao: str, token_atual: str | None = None) -> None:
    """Troca a senha e desconecta os outros aparelhos (este continua conectado)."""
    usuario = repo.buscar_usuario(normalizar_email(email))
    if not usuario or not senha_confere(atual, usuario["senha_hash"]):
        raise ErroConta("A senha atual está errada.")
    _conferir_nova(nova, confirmacao)
    repo.salvar_senha(usuario["id"], gerar_hash(nova))
    _apagar_sessoes(repo, usuario["id"], token_atual)


# ---------- "Continuar conectado" ----------
def _hash_token(token: str) -> str:
    return "sha256$" + hashlib.sha256(token.encode()).hexdigest()


def _apagar_sessoes(repo, usuario_id: str, exceto_token: str | None = None) -> None:
    try:
        repo.apagar_sessoes(usuario_id, _hash_token(exceto_token) if exceto_token else None)
    except Exception:
        pass  # tabela de sessões ainda não criada (arquivo 08)


def lembrar(repo, usuario_id: str) -> str:
    """Cria uma lembrança de login para este aparelho e devolve a chave (vai para o cookie)."""
    token = secrets.token_urlsafe(32)
    repo.criar_sessao(_hash_token(token), usuario_id, agora() + timedelta(days=SESSAO_DIAS))
    return token


def restaurar(repo, token: str | None) -> dict | None:
    """Confere a chave do cookie. Devolve a conta ou None se não vale mais."""
    if not token or len(token) > 100:
        return None
    h = _hash_token(token)
    sessao = repo.buscar_sessao(h)
    if not sessao:
        return None
    momento = agora()
    if para_datetime(sessao["expira_em"]) < momento or not sessao.get("email"):
        repo.apagar_sessao(h)
        return None
    if momento - para_datetime(sessao["ultimo_uso"]) > timedelta(hours=12):   # renova com o uso
        repo.renovar_sessao(h, momento + timedelta(days=SESSAO_DIAS))
        repo.registrar_acesso(sessao["usuario_id"])
    return {"id": sessao["usuario_id"], "email": sessao["email"]}


def esquecer(repo, token: str | None) -> None:
    if token:
        repo.apagar_sessao(_hash_token(token))


def desconectar_outros(repo, usuario_id: str, token_atual: str | None) -> None:
    _apagar_sessoes(repo, usuario_id, token_atual)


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
    _apagar_sessoes(repo, usuario["id"])          # senha nova: desconecta todos os aparelhos
    try:
        repo.login_ok(_chave_login(usuario["email"]))   # quem provou ser dono da conta sai do bloqueio
    except Exception:
        pass
    return {"id": usuario["id"], "email": usuario["email"]}
