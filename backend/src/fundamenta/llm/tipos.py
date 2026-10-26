"""Tipos compartilhados da camada de LLM."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class UsoTokens:
    """Tokens consumidos em uma chamada ao LLM."""

    entrada: int
    saida: int
    cache_leitura: int = 0
    cache_escrita: int = 0


@dataclass(frozen=True)
class ChamadaFerramenta:
    """Chamada de ferramenta solicitada pelo modelo."""

    id: str
    nome: str
    entrada: dict


@dataclass(frozen=True)
class RequisicaoLLM:
    """Requisição independente de provedor para o LLM."""

    modelo: str
    sistema: str
    mensagens: list[dict]
    ferramentas: list[dict]
    esquema_saida: dict | None = None
    effort: str = "medium"
    max_tokens: int = 16000
    permitir_ferramentas: bool = True


@dataclass(frozen=True)
class RespostaLLM:
    """Resposta completa.

    `conteudo_bruto` é o `content` do assistente (inclui blocos de thinking),
    para reenviar no histórico sem alteração.
    """

    texto: str
    chamadas: list[ChamadaFerramenta]
    stop_reason: str
    uso: UsoTokens
    conteudo_bruto: list[dict]


class LLMClient(Protocol):
    def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM: ...


class RecusaModelo(Exception):
    """O modelo recusou a requisição (stop_reason == "refusal").

    `uso` traz os tokens da chamada recusada, que também são cobrados.
    """

    def __init__(self, mensagem: str, uso: UsoTokens | None = None) -> None:
        super().__init__(mensagem)
        self.uso = uso
