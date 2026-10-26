"""Fábrica da aplicação FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse

from fundamenta.api.rotas import acervo, auth, casos, mensagens, uso
from fundamenta.api.servico_mensagens import Ativos
from fundamenta.config import Settings, get_settings
from fundamenta.db import criar_engine, fabrica_sessao


def _montar_spa(app: FastAPI, pasta: Path) -> None:
    """Serve o build do web; GET desconhecido fora de `/api` cai no `index.html`."""
    raiz = pasta.resolve()

    @app.get("/{caminho:path}", include_in_schema=False)
    def servir(caminho: str) -> FileResponse:
        if caminho == "api" or caminho.startswith("api/"):
            raise HTTPException(status_code=404, detail="Não encontrado.")
        alvo = (raiz / caminho).resolve()
        if alvo.is_file() and alvo.is_relative_to(raiz):
            return FileResponse(alvo)
        return FileResponse(raiz / "index.html")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = criar_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(title="Fundamenta", lifespan=lifespan)
    app.state.settings = settings
    app.state.fabrica = fabrica_sessao(engine)
    app.state.ativos = Ativos()

    api = APIRouter(prefix="/api")
    api.include_router(auth.router)
    api.include_router(casos.router)
    api.include_router(mensagens.router)
    api.include_router(acervo.router)
    api.include_router(uso.router)
    app.include_router(api)

    if (settings.static_dir / "index.html").is_file():
        _montar_spa(app, settings.static_dir)
    return app
