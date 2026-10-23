"""Esquemas de entrada e saída da API."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Credenciais(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=8)


class CredenciaisLogin(BaseModel):
    """Login só confere credenciais: não valida o domínio (o usuário demo usa `.local`)."""

    email: str = Field(min_length=3, max_length=320)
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


class MensagemIn(BaseModel):
    # o limite de tamanho é validado no serviço, com mensagem própria (422)
    texto: str = Field(min_length=1)
    modo: Literal["pergunta", "caso"]
    aprofundado: bool = False


class TrechoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    norma_urn: str
    titulo_norma: str
    rotulo: str
    rotulo_chave: str
    caminho: str
    texto: str
    revogado: bool
    fonte_url: str
    tipo_fonte: Literal["legislacao", "jurisprudencia"]
    tribunal: str | None


class TrechoComAvisoOut(TrechoOut):
    aviso: str


class VizinhosOut(BaseModel):
    anterior: TrechoOut | None
    proximo: TrechoOut | None


class UsoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    usado_usuario: Decimal
    teto_usuario: Decimal
    usado_global: Decimal
    teto_global: Decimal
