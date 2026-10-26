"""Dependências injetáveis da API."""

from collections.abc import Callable, Iterator
from functools import lru_cache

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.apelidos import RefNorma, carregar_apelidos
from fundamenta.api.seguranca import NOME_COOKIE, ler_token
from fundamenta.config import Settings
from fundamenta.embeddings import Embedder, obter_embedder
from fundamenta.llm.claude import ClaudeClient
from fundamenta.llm.tipos import LLMClient
from fundamenta.models import Usuario
from fundamenta.retrieval.busca import Acervo

FabricaAcervo = Callable[[Session], Acervo]


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_fabrica_sessao(request: Request) -> sessionmaker[Session]:
    return request.app.state.fabrica


def get_sessao(fabrica: sessionmaker[Session] = Depends(get_fabrica_sessao)) -> Iterator[Session]:
    """Uma sessão por requisição; o commit é responsabilidade da rota."""
    sessao = fabrica()
    try:
        yield sessao
    finally:
        sessao.close()


def usuario_atual(
    request: Request,
    sessao: Session = Depends(get_sessao),
    settings: Settings = Depends(get_settings_dep),
) -> Usuario:
    token = request.cookies.get(NOME_COOKIE)
    usuario_id = ler_token(token, settings) if token else None
    usuario = sessao.get(Usuario, usuario_id) if usuario_id is not None else None
    if usuario is None:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return usuario


@lru_cache(maxsize=4)
def _cliente_claude(api_key: str) -> ClaudeClient:
    return ClaudeClient(api_key)


def get_llm(settings: Settings = Depends(get_settings_dep)) -> LLMClient | None:
    """Cliente Claude, ou `None` sem `ANTHROPIC_API_KEY` (envio de mensagens desabilitado)."""
    if not settings.anthropic_api_key:
        return None
    return _cliente_claude(settings.anthropic_api_key)


@lru_cache(maxsize=2)
def _embedder(nome: str) -> Embedder:
    # um por processo: o modelo real é pesado e só é carregado no primeiro uso
    return obter_embedder(nome)


@lru_cache(maxsize=1)
def _apelidos() -> dict[str, RefNorma]:
    return carregar_apelidos()


def get_fabrica_acervo(settings: Settings = Depends(get_settings_dep)) -> FabricaAcervo:
    """Cria um `Acervo` sobre uma sessão; a thread de trabalho usa a sua própria sessão."""
    embedder = _embedder(settings.embedding_model)
    apelidos = _apelidos()
    return lambda sessao: Acervo(sessao, embedder, apelidos)


def get_acervo(
    sessao: Session = Depends(get_sessao),
    fabrica_acervo: FabricaAcervo = Depends(get_fabrica_acervo),
) -> Acervo:
    return fabrica_acervo(sessao)
