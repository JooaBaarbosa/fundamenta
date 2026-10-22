from decimal import Decimal

from fundamenta.config import Settings, get_settings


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


def test_get_settings_e_cacheado(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    get_settings.cache_clear()
    assert get_settings() is get_settings()
    get_settings.cache_clear()
