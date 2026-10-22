"""Cliente Claude (Anthropic SDK) com streaming."""

from collections.abc import Callable
from typing import Any

import anthropic

from fundamenta.llm.tipos import (
    ChamadaFerramenta,
    RecusaModelo,
    RequisicaoLLM,
    RespostaLLM,
    UsoTokens,
)

_CACHE = {"type": "ephemeral"}


def montar_parametros(req: RequisicaoLLM) -> dict[str, Any]:
    """Parâmetros de `messages.stream`. Sem budget_tokens, temperature nem tool_choice forçado."""
    output_config: dict[str, Any] = {"effort": req.effort}
    if req.esquema_saida is not None:
        output_config["format"] = {"type": "json_schema", "schema": req.esquema_saida}
    params: dict[str, Any] = {
        "model": req.modelo,
        "max_tokens": req.max_tokens,
        "thinking": {"type": "adaptive"},
        "output_config": output_config,
        "system": [{"type": "text", "text": req.sistema, "cache_control": _CACHE}],
        "messages": req.mensagens,
    }
    if req.ferramentas:
        ferramentas = [{**f, "strict": True} for f in req.ferramentas]
        ferramentas[-1]["cache_control"] = _CACHE
        params["tools"] = ferramentas
        params["tool_choice"] = {"type": "auto" if req.permitir_ferramentas else "none"}
    return params


def resposta_de_mensagem(msg: Any) -> RespostaLLM:
    """Converte a mensagem final do SDK em `RespostaLLM`."""
    u = msg.usage
    uso = UsoTokens(
        entrada=u.input_tokens or 0,
        saida=u.output_tokens or 0,
        cache_leitura=getattr(u, "cache_read_input_tokens", None) or 0,
        cache_escrita=getattr(u, "cache_creation_input_tokens", None) or 0,
    )
    if msg.stop_reason == "refusal":
        raise RecusaModelo("O modelo recusou a requisição.", uso=uso)
    texto = "".join(b.text for b in msg.content if b.type == "text")
    chamadas = [
        ChamadaFerramenta(b.id, b.name, dict(b.input)) for b in msg.content if b.type == "tool_use"
    ]
    return RespostaLLM(
        texto=texto,
        chamadas=chamadas,
        stop_reason=msg.stop_reason,
        uso=uso,
        conteudo_bruto=[b.model_dump(exclude_none=True) for b in msg.content],
    )


class ClaudeClient:
    def __init__(self, api_key: str) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)

    def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM:
        with self._client.messages.stream(**montar_parametros(req)) as stream:
            for texto in stream.text_stream:
                ao_texto(texto)
            msg = stream.get_final_message()
        return resposta_de_mensagem(msg)
