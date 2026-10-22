"""Esquemas de entrada e saída da API."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Credenciais(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=8)


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str


class CasoIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=200)


class CasoPatch(BaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    arquivado: bool | None = None


class CasoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulo: str
    arquivado: bool
    criado_em: datetime
    atualizado_em: datetime


class MensagemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    papel: str
    modo: str
    conteudo: dict[str, Any]
    citacoes: list[dict[str, Any]] | None
    modelo: str | None
    # Decimal serializa como string no JSON (ex.: "0.001234"); o web espelha como string.
    custo_usd: Decimal
    status: str
    criado_em: datetime
