"""Configuração da aplicação, lida de variáveis de ambiente e do arquivo `.env`."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
