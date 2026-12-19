"""Envia uma mensagem pelo robô do Telegram direto do app (ex.: código de recuperação)."""
from __future__ import annotations

import json
import urllib.request


def enviar_mensagem(token: str, chat_id: int, texto: str) -> bool:
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": texto}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resposta:
            return json.loads(resposta.read()).get("ok", False)
    except Exception:
        return False
