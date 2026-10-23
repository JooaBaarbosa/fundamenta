from decimal import Decimal

from fundamenta.api.deps import get_llm
from fundamenta.api.sse import formatar
from fundamenta.config import Settings
from fundamenta.llm.claude import ClaudeClient


def test_formatar_evento_sse():
    assert formatar("done", {"custo_usd": Decimal("0.001200"), "texto": "ação\nfim"}) == (
        'event: done\ndata: {"custo_usd": "0.001200", "texto": "ação\\nfim"}\n\n'
    )


def _settings(**valores: object) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql+psycopg://u:p@h/db",
        jwt_secret="x" * 32,
        **valores,  # type: ignore[arg-type]
    )


def test_get_llm_sem_chave_e_none():
    assert get_llm(_settings()) is None
    assert get_llm(_settings(anthropic_api_key="")) is None


def test_get_llm_com_chave_e_claude():
    assert isinstance(get_llm(_settings(anthropic_api_key="sk-teste")), ClaudeClient)
