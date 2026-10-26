from decimal import Decimal

import pytest

from fundamenta.budget.precos import custo
from fundamenta.llm.tipos import UsoTokens

MILHAO = 1_000_000


def test_custo_haiku_entrada_e_saida():
    assert custo("claude-haiku-5-5", UsoTokens(MILHAO, MILHAO)) == Decimal("0.60")


def test_custo_sonnet_entrada_e_saida():
    assert custo("claude-sonnet-5-5", UsoTokens(MILHAO, MILHAO)) == Decimal("12.00")


def test_custo_leitura_de_cache_e_um_decimo_da_entrada():
    assert custo("claude-sonnet-5-5", UsoTokens(0, 0, cache_leitura=MILHAO)) == Decimal("0.20")


def test_custo_escrita_de_cache_e_125_por_cento_da_entrada():
    assert custo("claude-sonnet-5-5", UsoTokens(0, 0, cache_escrita=MILHAO)) == Decimal("2.50")


def test_custo_mantem_precisao_decimal():
    resultado = custo("claude-haiku-5-5", UsoTokens(1, 1))
    assert isinstance(resultado, Decimal)
    assert resultado == Decimal("0.0000006")


def test_modelo_desconhecido_levanta_value_error():
    with pytest.raises(ValueError, match="gpt-x"):
        custo("gpt-x", UsoTokens(1, 1))
