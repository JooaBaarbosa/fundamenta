from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from fundamenta.config import JWT_SECRET_EXEMPLO, Settings, get_settings


def test_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.llm_model_padrao == "claude-haiku-5-5"
    assert s.llm_model_aprofundado == "claude-sonnet-5-5"
    assert s.llm_effort == "medium"
    assert s.orcamento_total_usd == Decimal("5")
    assert s.orcamento_usuario_usd == Decimal("1")
    assert s.embedding_model == "e5-small"
    assert s.max_rodadas_agente == 8
    assert s.max_chars_mensagem == 20000
    assert s.anthropic_api_key is None


@pytest.mark.parametrize("segredo", ["curto", "x" * 31, JWT_SECRET_EXEMPLO])
def test_jwt_secret_fraco_e_recusado(segredo: str):
    with pytest.raises(ValidationError) as erro:
        Settings(database_url="postgresql+psycopg://u:p@h/db", jwt_secret=segredo)  # type: ignore[call-arg]
    assert "JWT_SECRET" in str(erro.value)
    assert "secrets.token_urlsafe" in str(erro.value)


def test_jwt_secret_de_32_caracteres_e_aceito():
    s = Settings(database_url="postgresql+psycopg://u:p@h/db", jwt_secret="y" * 32)  # type: ignore[call-arg]
    assert s.jwt_secret == "y" * 32


def test_placeholder_e_o_do_env_example():
    exemplo = (Path(__file__).resolve().parents[3] / ".env.example").read_text(encoding="utf-8")
    assert f"JWT_SECRET={JWT_SECRET_EXEMPLO}\n" in exemplo


def test_get_settings_e_cacheado(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    get_settings.cache_clear()
    assert get_settings() is get_settings()
    get_settings.cache_clear()
