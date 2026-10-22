"""Hash de senha (Argon2) e token de sessão (JWT HS256)."""

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from fundamenta.config import Settings

NOME_COOKIE = "fundamenta_sessao"
VALIDADE = timedelta(days=7)

_hasher = PasswordHasher()


def hash_senha(s: str) -> str:
    return _hasher.hash(s)


def verificar_senha(s: str, h: str) -> bool:
    try:
        return _hasher.verify(h, s)
    except VerificationError, InvalidHashError:
        return False


def criar_token(usuario_id: int, settings: Settings) -> str:
    agora = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(usuario_id), "iat": agora, "exp": agora + VALIDADE},
        settings.jwt_secret,
        algorithm="HS256",
    )


def ler_token(token: str, settings: Settings) -> int | None:
    try:
        dados = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
        return int(dados["sub"])
    except jwt.PyJWTError, KeyError, ValueError:
        return None
