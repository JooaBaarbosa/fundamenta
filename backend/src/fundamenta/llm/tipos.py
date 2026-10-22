"""Tipos compartilhados da camada de LLM."""

from dataclasses import dataclass


@dataclass(frozen=True)
class UsoTokens:
    """Tokens consumidos em uma chamada ao LLM."""

    entrada: int
    saida: int
    cache_leitura: int = 0
    cache_escrita: int = 0
