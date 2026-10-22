"""Tabela de preços (US$ por milhão de tokens) e cálculo de custo."""

from dataclasses import dataclass
from decimal import Decimal

from fundamenta.llm.tipos import UsoTokens

MILHAO = Decimal(1_000_000)
FATOR_LEITURA_CACHE = Decimal("0.1")
FATOR_ESCRITA_CACHE = Decimal("1.25")


@dataclass(frozen=True)
class Preco:
    entrada: Decimal
    saida: Decimal


PRECOS: dict[str, Preco] = {
    "claude-haiku-5-5": Preco(entrada=Decimal("0.10"), saida=Decimal("0.50")),
    "claude-sonnet-5-5": Preco(entrada=Decimal("2.00"), saida=Decimal("10.00")),
}


def custo(modelo: str, uso: UsoTokens) -> Decimal:
    """Custo em US$ da chamada, em Decimal com precisão total."""
    preco = PRECOS.get(modelo)
    if preco is None:
        raise ValueError(f"Modelo desconhecido para precificação: {modelo!r}")
    total = (
        Decimal(uso.entrada) * preco.entrada
        + Decimal(uso.saida) * preco.saida
        + Decimal(uso.cache_leitura) * preco.entrada * FATOR_LEITURA_CACHE
        + Decimal(uso.cache_escrita) * preco.entrada * FATOR_ESCRITA_CACHE
    )
    return total / MILHAO
