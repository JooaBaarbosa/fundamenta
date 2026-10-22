"""Dependências injetáveis da API."""

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.api.seguranca import NOME_COOKIE, ler_token
from fundamenta.config import Settings
from fundamenta.models import Usuario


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
