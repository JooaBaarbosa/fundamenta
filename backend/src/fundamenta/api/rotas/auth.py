"""Registro, login, logout e usuário atual."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fundamenta.api.deps import get_sessao, get_settings_dep, usuario_atual
from fundamenta.api.esquemas import Credenciais, CredenciaisLogin, UsuarioOut
from fundamenta.api.seguranca import (
    NOME_COOKIE,
    VALIDADE,
    criar_token,
    hash_senha,
    verificar_senha,
)
from fundamenta.config import Settings
from fundamenta.models import Usuario

router = APIRouter(prefix="/auth", tags=["auth"])

_ERRO_LOGIN = "E-mail ou senha inválidos."
_HASH_FALSO = hash_senha("senha-que-nunca-confere")


def _definir_cookie(resposta: Response, usuario_id: int, settings: Settings) -> None:
    resposta.set_cookie(
        NOME_COOKIE,
        criar_token(usuario_id, settings),
        max_age=int(VALIDADE.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=False,
        path="/",
    )


@router.post("/registrar", status_code=201, response_model=UsuarioOut)
def registrar(
    dados: Credenciais,
    resposta: Response,
    sessao: Session = Depends(get_sessao),
    settings: Settings = Depends(get_settings_dep),
) -> Usuario:
    email = dados.email.lower()
    if sessao.scalar(select(Usuario).where(Usuario.email == email)) is not None:
        raise HTTPException(status_code=409, detail="E-mail já cadastrado.")
    usuario = Usuario(email=email, senha_hash=hash_senha(dados.senha))
    sessao.add(usuario)
    try:
        sessao.commit()
    except IntegrityError:
        sessao.rollback()
        raise HTTPException(status_code=409, detail="E-mail já cadastrado.") from None
    _definir_cookie(resposta, usuario.id, settings)
    return usuario


@router.post("/login", response_model=UsuarioOut)
def login(
    dados: CredenciaisLogin,
    resposta: Response,
    sessao: Session = Depends(get_sessao),
    settings: Settings = Depends(get_settings_dep),
) -> Usuario:
    usuario = sessao.scalar(select(Usuario).where(Usuario.email == dados.email.lower()))
    # Verifica sempre um hash, para não revelar por tempo se o e-mail existe.
    confere = verificar_senha(dados.senha, usuario.senha_hash if usuario else _HASH_FALSO)
    if usuario is None or not confere:
        raise HTTPException(status_code=401, detail=_ERRO_LOGIN)
    _definir_cookie(resposta, usuario.id, settings)
    return usuario


@router.post("/logout", status_code=204)
def logout(resposta: Response) -> None:
    resposta.delete_cookie(NOME_COOKIE, path="/", httponly=True, samesite="lax")


@router.get("/eu", response_model=UsuarioOut)
def eu(usuario: Usuario = Depends(usuario_atual)) -> Usuario:
    return usuario
