"""Medidor de custo do LLM com tetos global e por usuário."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fundamenta.budget.precos import custo
from fundamenta.config import Settings
from fundamenta.llm.tipos import UsoTokens
from fundamenta.models import UsoLLM

_CASAS = Decimal("0.000001")


class OrcamentoExcedido(Exception):
    def __init__(self, escopo: Literal["global", "usuario"]) -> None:
        super().__init__(f"Orçamento excedido (escopo: {escopo})")
        self.escopo = escopo


@dataclass(frozen=True)
class ResumoUso:
    usado_usuario: Decimal
    teto_usuario: Decimal
    usado_global: Decimal
    teto_global: Decimal


class Medidor:
    def __init__(self, sessao: Session, settings: Settings) -> None:
        self._sessao = sessao
        self._settings = settings

    def _soma(self, usuario_id: int | None = None) -> Decimal:
        consulta = select(func.coalesce(func.sum(UsoLLM.custo_usd), 0))
        if usuario_id is not None:
            consulta = consulta.where(UsoLLM.usuario_id == usuario_id)
        return Decimal(self._sessao.execute(consulta).scalar_one())

    def verificar(self, usuario_id: int | None) -> None:
        """Levanta `OrcamentoExcedido` se o gasto já atingiu o teto (global primeiro)."""
        if self._soma() >= self._settings.orcamento_total_usd:
            raise OrcamentoExcedido("global")
        if (
            usuario_id is not None
            and self._soma(usuario_id) >= self._settings.orcamento_usuario_usd
        ):
            raise OrcamentoExcedido("usuario")

    def registrar(
        self, usuario_id: int | None, mensagem_id: int | None, modelo: str, uso: UsoTokens
    ) -> Decimal:
        """Adiciona a linha de uso e dá flush; o commit é de quem chama."""
        valor = custo(modelo, uso)
        self._sessao.add(
            UsoLLM(
                usuario_id=usuario_id,
                mensagem_id=mensagem_id,
                modelo=modelo,
                tokens_entrada=uso.entrada,
                tokens_saida=uso.saida,
                tokens_cache_leitura=uso.cache_leitura,
                tokens_cache_escrita=uso.cache_escrita,
                custo_usd=valor.quantize(_CASAS),
            )
        )
        self._sessao.flush()
        return valor

    def resumo(self, usuario_id: int) -> ResumoUso:
        return ResumoUso(
            usado_usuario=self._soma(usuario_id),
            teto_usuario=self._settings.orcamento_usuario_usd,
            usado_global=self._soma(),
            teto_global=self._settings.orcamento_total_usd,
        )
