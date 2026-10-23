"""Fixtures compartilhadas dos testes de API."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from _db import acervo_de_teste, truncar
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.apelidos import carregar_apelidos
from fundamenta.api.app import create_app
from fundamenta.api.deps import get_fabrica_acervo, get_fabrica_sessao
from fundamenta.config import Settings
from fundamenta.embeddings import FakeEmbedder
from fundamenta.ingest.fonte import listar_arquivos
from fundamenta.ingest.pipeline import ingerir_documentos

JWT_SECRET_TESTE = "segredo-de-teste-com-mais-de-32-caracteres!"
RAIZ_ACERVO = Path(__file__).resolve().parent.parent / "fixtures" / "acervo"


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


@pytest.fixture(scope="module")
def acervo_ingerido(
    fabrica: sessionmaker[Session], engine: Engine, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[None]:
    """Fixtures do acervo ingeridas uma vez por módulo (com `FakeEmbedder`)."""
    truncar(engine)
    with fabrica() as sessao:
        ingerir_documentos(
            listar_arquivos(RAIZ_ACERVO, 1),
            RAIZ_ACERVO,
            sessao,
            FakeEmbedder(),
            carregar_apelidos(),
            tmp_path_factory.mktemp("falhas") / "f.jsonl",
        )
    yield
    truncar(engine)


@pytest.fixture
def cliente_acervo(cliente: TestClient, acervo_ingerido: None) -> TestClient:
    """Cliente cuja API consulta o acervo ingerido (via `acervo_de_teste`)."""
    app = cliente.app
    app.dependency_overrides[get_fabrica_acervo] = lambda: acervo_de_teste  # type: ignore[attr-defined]
    return cliente
