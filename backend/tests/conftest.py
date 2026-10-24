"""Fixtures de banco: Postgres+pgvector via testcontainers, migrado com Alembic."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from _db import truncar
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.db import criar_engine, fabrica_sessao

BACKEND = Path(__file__).resolve().parent.parent

__all__ = ["truncar"]


def _config_alembic(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    try:
        from testcontainers.community.postgres import PostgresContainer

        container = PostgresContainer("pgvector/pgvector:0.8.7-pg18", driver="psycopg")
        container.start()
    except Exception as erro:
        motivo = f"Docker indisponível para testes de integração: {erro}"
        if os.environ.get("CI"):
            pytest.fail(motivo)  # no CI, pular esconderia a falta de cobertura
        pytest.skip(motivo)
    try:
        url = container.get_connection_url()
        command.upgrade(_config_alembic(url), "head")
        yield url
    finally:
        container.stop()


@pytest.fixture(scope="session")
def engine(pg_url: str) -> Iterator[Engine]:
    motor = criar_engine(pg_url)
    yield motor
    motor.dispose()


@pytest.fixture(scope="session")
def fabrica(engine: Engine) -> sessionmaker[Session]:
    return fabrica_sessao(engine)


@pytest.fixture
def sessao(fabrica: sessionmaker[Session], engine: Engine) -> Iterator[Session]:
    """Sessão real (commits permitidos); ao fim, esvazia `app` e `acervo`."""
    with fabrica() as s:
        yield s
    truncar(engine)
