"""Lê a foto de uma receita médica com o Claude e devolve os remédios encontrados.

Nada é salvo aqui: o resultado só preenche o formulário, e a pessoa confere
antes de salvar. A foto vai para a API da Anthropic e não fica guardada no app.
"""
from __future__ import annotations

import base64
import io
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

import anthropic
from PIL import Image, ImageOps

from core.config import UNIDADES, segredo

MODELO = "claude-opus-5-5"
_LADO_MAX = 1568          # maior lado da imagem enviada (px)
_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

_INSTRUCOES = """Você lê receitas médicas brasileiras (foto ou PDF) para um app que lembra o paciente de tomar remédios.

Extraia cada medicamento de uso pela boca ou de aplicação regular que aparece na receita:
- nome: nome do remédio como escrito (comercial ou genérico), sem a dosagem.
- principio_ativo: a substância (princípio ativo) só se estiver escrita na receita, ex.: "losartana potássica"
  ou "losartana + hidroclorotiazida". Não deduza a partir do nome comercial: se não estiver escrita, deixe vazio.
- dose: concentração, ex.: "50mg", "500mg", "20mg/ml". Vazio se não houver.
- unidade: "comprimido", "cápsula" ou "dose" (use "dose" para gotas, xarope, injeção, inalação, sachê etc.).
- qtd_por_dose: quantas unidades por vez (1 a 10). Use 1 se não estiver claro.
- horarios: horários no formato HH:MM (24h), um por tomada no dia, no máximo 6. Converta a frequência:
  1x ao dia ou 24/24h = 08:00; 12/12h ou 2x ao dia = 08:00 e 20:00; 8/8h ou 3x ao dia = 06:00, 14:00 e 22:00;
  6/6h ou 4x ao dia = 06:00, 12:00, 18:00 e 00:00. "Em jejum" = 07:00. "Ao deitar"/"à noite" = 22:00.
  "Após o almoço" = 13:00. "Após o jantar" = 20:00. Se a receita der horários, use-os.
  Se for só "se necessário"/"se dor", deixe a lista vazia.
- instrucao: orientação curta, ex.: "Em jejum", "Após o almoço", "Se tiver dor". Vazio se não houver.
- duracao: por quanto tempo, ex.: "7 dias", "uso contínuo". Vazio se não houver.
- incerto: true se você não conseguiu ler bem algum campo deste remédio.

Regras:
- Não invente. Se uma parte estiver ilegível, deixe o campo vazio e marque incerto = true.
- legivel = false se a imagem não for uma receita ou estiver ilegível; aí a lista pode ficar vazia.
- observacao: uma frase curta em português para o paciente, só se houver algo importante a conferir. Senão, vazio."""

_ESQUEMA = {
    "type": "object",
    "properties": {
        "legivel": {"type": "boolean"},
        "observacao": {"type": "string"},
        "medicamentos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string"},
                    "principio_ativo": {"type": "string"},
                    "dose": {"type": "string"},
                    "unidade": {"type": "string", "enum": UNIDADES},
                    "qtd_por_dose": {"type": "integer"},
                    "horarios": {"type": "array", "items": {"type": "string"}},
                    "instrucao": {"type": "string"},
                    "duracao": {"type": "string"},
                    "incerto": {"type": "boolean"},
                },
                "required": ["nome", "principio_ativo", "dose", "unidade", "qtd_por_dose", "horarios", "instrucao", "duracao", "incerto"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["legivel", "observacao", "medicamentos"],
    "additionalProperties": False,
}


class ErroLeitura(Exception):
    """Mensagem pronta para mostrar na tela."""


@dataclass
class RemedioLido:
    nome: str
    dose: str = ""
    unidade: str = "comprimido"
    qtd_por_dose: int = 1
    horarios: list[str] = field(default_factory=list)
    instrucao: str = ""
    duracao: str = ""
    incerto: bool = False
    principio_ativo: str = ""


@dataclass
class Leitura:
    remedios: list[RemedioLido]
    observacao: str = ""


def disponivel() -> bool:
    return bool(segredo("ANTHROPIC_API_KEY"))


@lru_cache(maxsize=1)
def _cliente(chave: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=chave, timeout=120.0)


def _bloco_arquivo(dados: bytes, tipo: str) -> dict:
    if tipo == "application/pdf":
        return {"type": "document",
                "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(dados).decode()}}
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")
    except Exception as erro:
        raise ErroLeitura("Não consegui abrir essa imagem. Tente uma foto em JPG ou PNG.") from erro
    img.thumbnail((_LADO_MAX, _LADO_MAX))
    saida = io.BytesIO()
    img.save(saida, "JPEG", quality=88)
    return {"type": "image",
            "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(saida.getvalue()).decode()}}


def _limpar(m: dict) -> RemedioLido | None:
    nome = str(m.get("nome", "")).strip()
    if not nome:
        return None
    horarios = sorted({h.strip() for h in m.get("horarios", []) if _HORA.match(str(h).strip())})[:6]
    unidade = m.get("unidade") if m.get("unidade") in UNIDADES else "comprimido"
    try:
        qtd = min(max(int(m.get("qtd_por_dose", 1)), 1), 10)
    except (TypeError, ValueError):
        qtd = 1
    return RemedioLido(nome=nome[:80], dose=str(m.get("dose", "")).strip()[:30], unidade=unidade, qtd_por_dose=qtd,
                       horarios=horarios, instrucao=str(m.get("instrucao", "")).strip()[:80],
                       duracao=str(m.get("duracao", "")).strip()[:40], incerto=bool(m.get("incerto")),
                       principio_ativo=str(m.get("principio_ativo", "")).strip()[:120])


def ler_receita(dados: bytes, tipo: str) -> Leitura:
    chave = segredo("ANTHROPIC_API_KEY")
    if not chave:
        raise ErroLeitura("A leitura de receitas não está configurada (falta a chave ANTHROPIC_API_KEY nos Secrets).")
    try:
        resposta = _cliente(chave).beta.messages.create(
            model=MODELO,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _ESQUEMA}},
            system=_INSTRUCOES,
            messages=[{"role": "user", "content": [
                _bloco_arquivo(dados, tipo),
                {"type": "text", "text": "Leia esta receita e liste os remédios."},
            ]}],
        )
    except anthropic.AuthenticationError as erro:
        raise ErroLeitura("A chave ANTHROPIC_API_KEY nos Secrets não foi aceita. Confira se copiou a chave inteira.") from erro
    except anthropic.PermissionDeniedError as erro:
        raise ErroLeitura("A chave da Anthropic não tem permissão. Confira se há créditos na conta.") from erro
    except anthropic.RateLimitError as erro:
        raise ErroLeitura("Muitas leituras seguidas. Espere um minuto e tente de novo.") from erro
    except anthropic.BadRequestError as erro:
        texto = str(getattr(erro, "message", erro)).lower()
        if "credit" in texto or "billing" in texto:
            raise ErroLeitura("A conta da Anthropic está sem créditos. Adicione créditos em console.anthropic.com.") from erro
        raise ErroLeitura("O arquivo não pôde ser lido. Tente outra foto, com a receita inteira e bem iluminada.") from erro
    except anthropic.APIStatusError as erro:
        raise ErroLeitura("O serviço de leitura está com problema agora. Tente de novo em alguns minutos.") from erro
    except anthropic.APIConnectionError as erro:
        raise ErroLeitura("Sem conexão com o serviço de leitura. Tente de novo.") from erro

    if resposta.stop_reason == "refusal":
        raise ErroLeitura("Não foi possível ler esta imagem. Cadastre os remédios digitando.")
    if resposta.stop_reason == "max_tokens":
        raise ErroLeitura("A receita é longa demais para ler de uma vez. Fotografe uma parte por vez.")
    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    try:
        bruto = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroLeitura("A leitura veio incompleta. Tente de novo.") from erro

    remedios = [r for r in (_limpar(m) for m in bruto.get("medicamentos", [])) if r]
    if not remedios:
        msg = "Não encontrei remédios nesta imagem."
        if not bruto.get("legivel", True):
            msg = "A foto não está legível ou não parece uma receita."
        raise ErroLeitura(msg + " Tente uma foto mais nítida, de perto e com boa luz, ou digite os dados.")
    return Leitura(remedios=remedios, observacao=str(bruto.get("observacao", "")).strip())
