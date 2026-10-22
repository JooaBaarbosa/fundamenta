from datetime import UTC, datetime, timedelta

import jwt
import pytest

from fundamenta.api.seguranca import criar_token, ler_token
from fundamenta.config import Settings

SEGREDO = "segredo-de-teste-com-mais-de-32-caracteres!"


@pytest.fixture
def settings() -> Settings:
    return Settings(database_url="postgresql+psycopg://x:x@localhost/x", jwt_secret=SEGREDO)  # type: ignore[call-arg]


def _token(settings: Settings, segredo: str = SEGREDO, **claims) -> str:
    return jwt.encode(claims, segredo, algorithm="HS256")


def _futuro() -> datetime:
    return datetime.now(UTC) + timedelta(hours=1)


def test_token_valido_ida_e_volta(settings: Settings):
    assert ler_token(criar_token(7, settings), settings) == 7


def test_token_expirado(settings: Settings):
    passado = datetime.now(UTC) - timedelta(seconds=10)
    assert ler_token(_token(settings, sub="1", exp=passado), settings) is None


def test_token_com_outro_segredo(settings: Settings):
    token = _token(settings, "outro-segredo-com-mais-de-32-caracteres!!", sub="1", exp=_futuro())
    assert ler_token(token, settings) is None


def test_token_sem_exp(settings: Settings):
    assert ler_token(_token(settings, sub="1"), settings) is None


def test_token_sem_sub(settings: Settings):
    assert ler_token(_token(settings, exp=_futuro()), settings) is None
