"""Fixtures compartilhadas dos testes de API."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from _db import truncar
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.api.app import create_app
from fundamenta.api.deps import get_fabrica_sessao
from fundamenta.config import Settings

JWT_SECRET_TESTE = "segredo-de-teste-com-mais-de-32-caracteres!"


@pytest.fixture
def settings_teste(pg_url: str, tmp_path: Path) -> Settings:
    return Settings(
        database_url=pg_url,
        jwt_secret=JWT_SECRET_TESTE,
        static_dir=tmp_path / "sem-static",
    )  # type: ignore[call-arg]


@pytest.fixture
def cliente(
    settings_teste: Settings, fabrica: sessionmaker[Session], engine: Engine
) -> Iterator[TestClient]:
    app = create_app(settings_teste)
    app.dependency_overrides[get_fabrica_sessao] = lambda: fabrica
    with TestClient(app) as c:
        yield c
    truncar(engine, ("app",))
