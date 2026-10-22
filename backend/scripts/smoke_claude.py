"""Smoke real do cliente Claude (gasta < US$ 0,001). Requer ANTHROPIC_API_KEY.

Uso: uv run python scripts/smoke_claude.py
"""

import os

from fundamenta.llm.claude import ClaudeClient
from fundamenta.llm.tipos import RequisicaoLLM

FERRAMENTA = {
    "name": "ecoar",
    "description": "Devolve o texto recebido (ferramenta inócua para o smoke test).",
    "input_schema": {
        "type": "object",
        "properties": {"texto": {"type": "string"}},
        "required": ["texto"],
        "additionalProperties": False,
    },
}


def main() -> None:
    cliente = ClaudeClient(os.environ["ANTHROPIC_API_KEY"])
    req = RequisicaoLLM(
        modelo="claude-haiku-5-5",
        sistema="Você é um assistente conciso.",
        mensagens=[{"role": "user", "content": "Responda só OK"}],
        ferramentas=[FERRAMENTA],
        effort="low",
        max_tokens=1024,
    )
    resposta = cliente.gerar(req, lambda t: print(t, end="", flush=True))
    print()
    print("texto:", resposta.texto)
    print("stop_reason:", resposta.stop_reason)
    print("uso:", resposta.uso)


if __name__ == "__main__":
    main()
