"""Configuração da aplicação, lida de variáveis de ambiente e do arquivo `.env`."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

JWT_SECRET_EXEMPLO = "troque-por-um-segredo-aleatorio-com-32-caracteres-ou-mais"
JWT_SECRET_MINIMO = 32
_COMO_GERAR = (
    'gere um com `python -c "import secrets; print(secrets.token_urlsafe(48))"` '
    "e coloque em JWT_SECRET no arquivo .env"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    anthropic_api_key: str | None = None

    llm_model_padrao: str = "claude-haiku-5-5"
    llm_model_aprofundado: str = "claude-sonnet-5-5"
    llm_effort: str = "medium"

    orcamento_total_usd: Decimal = Decimal("5")
    orcamento_usuario_usd: Decimal = Decimal("1")

    embedding_model: str = "e5-small"

    max_rodadas_agente: int = 8
    max_chars_mensagem: int = 20000

    static_dir: Path = Path("static")

    @field_validator("jwt_secret")
    @classmethod
    def _segredo_forte(cls, valor: str) -> str:
        if valor == JWT_SECRET_EXEMPLO:
            raise ValueError(
                f"JWT_SECRET ainda é o valor de exemplo do .env.example; {_COMO_GERAR}"
            )
        if len(valor) < JWT_SECRET_MINIMO:
            raise ValueError(
                f"JWT_SECRET precisa ter pelo menos {JWT_SECRET_MINIMO} caracteres; {_COMO_GERAR}"
            )
        return valor


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
