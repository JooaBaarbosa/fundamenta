"""Esquemas de entrada e saída da API."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Credenciais(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=8)


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
