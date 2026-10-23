"""Formatação de eventos Server-Sent Events."""

import json
from decimal import Decimal

PING = ": ping\n\n"  # comentário SSE: mantém a conexão viva e é ignorado pelo cliente


def _padrao(valor: object) -> str:
    if isinstance(valor, Decimal):
        return str(valor)
    raise TypeError(f"Tipo não serializável em JSON: {type(valor).__name__}")


def formatar(evento: str, dados: dict) -> str:
    """`event: <evento>` + `data: <json>` (UTF-8 sem escape; `Decimal` como string)."""
    corpo = json.dumps(dados, ensure_ascii=False, default=_padrao)
    return f"event: {evento}\ndata: {corpo}\n\n"
