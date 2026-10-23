from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration

SENHA = "senha-segura-123"
JWT_SECRET_TESTE = "segredo-de-teste-com-mais-de-32-caracteres!"  # igual ao de conftest.py


def _registrar(cliente: TestClient, email: str = "Ana@Exemplo.com", senha: str = SENHA):
    return cliente.post("/api/auth/registrar", json={"email": email, "senha": senha})


def test_registrar_cria_usuario_e_cookie(cliente: TestClient):
    r = _registrar(cliente)
    assert r.status_code == 201
    assert r.json()["email"] == "ana@exemplo.com"
    assert "fundamenta_sessao" in r.cookies
    cabecalho = r.headers["set-cookie"].lower()
    assert "httponly" in cabecalho
    assert "samesite=lax" in cabecalho
    assert "path=/" in cabecalho


def test_registrar_mesmo_email_com_maiusculas_da_409(cliente: TestClient):
    assert _registrar(cliente, "ana@exemplo.com").status_code == 201
    assert _registrar(cliente, "ANA@EXEMPLO.COM").status_code == 409


def test_senha_curta_da_422(cliente: TestClient):
    assert _registrar(cliente, senha="1234567").status_code == 422


def test_login_com_senha_errada_da_401_generico(cliente: TestClient):
    _registrar(cliente)
    r = cliente.post("/api/auth/login", json={"email": "ana@exemplo.com", "senha": "errada-123"})
    assert r.status_code == 401
    assert r.json()["detail"] == "E-mail ou senha inválidos."
    r = cliente.post("/api/auth/login", json={"email": "x@exemplo.com", "senha": "errada-123"})
    assert r.status_code == 401
    assert r.json()["detail"] == "E-mail ou senha inválidos."


def test_login_correto_define_cookie(cliente: TestClient):
    _registrar(cliente)
    cliente.cookies.clear()
    r = cliente.post("/api/auth/login", json={"email": "ANA@exemplo.com", "senha": SENHA})
    assert r.status_code == 200
    assert "fundamenta_sessao" in r.cookies
    assert cliente.get("/api/auth/eu").status_code == 200


def test_login_aceita_dominio_reservado_do_usuario_demo(cliente: TestClient):
    """O seed usa `demo@fundamenta.local`; o login não valida o domínio, só confere credenciais."""
    r = cliente.post(
        "/api/auth/login", json={"email": "demo@fundamenta.local", "senha": "demo-fundamenta"}
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "E-mail ou senha inválidos."


def test_eu_sem_e_com_cookie(cliente: TestClient):
    assert cliente.get("/api/auth/eu").status_code == 401
    _registrar(cliente)
    r = cliente.get("/api/auth/eu")
    assert r.status_code == 200
    assert r.json()["email"] == "ana@exemplo.com"


def test_cookie_invalido_da_401(cliente: TestClient):
    cliente.cookies.set("fundamenta_sessao", "lixo")
    assert cliente.get("/api/auth/eu").status_code == 401


def test_logout_apaga_cookie(cliente: TestClient):
    _registrar(cliente)
    r = cliente.post("/api/auth/logout")
    assert r.status_code == 204
    assert cliente.get("/api/auth/eu").status_code == 401


def test_senha_nunca_em_texto_puro(cliente: TestClient, sessao: Session):
    _registrar(cliente)
    h = sessao.execute(text("SELECT senha_hash FROM app.usuarios")).scalar_one()
    assert SENHA not in h
    assert h.startswith("$argon2")


def test_api_inexistente_da_404_json(cliente: TestClient):
    r = cliente.get("/api/nao-existe")
    assert r.status_code == 404
    assert r.json()["detail"]


def test_token_valido_de_usuario_inexistente_da_401(cliente: TestClient):
    token = jwt.encode(
        {"sub": "99999", "exp": datetime.now(UTC) + timedelta(hours=1)},
        JWT_SECRET_TESTE,
        algorithm="HS256",
    )
    cliente.cookies.set("fundamenta_sessao", token)
    assert cliente.get("/api/auth/eu").status_code == 401


def test_cookie_sem_exp_da_401(cliente: TestClient):
    _registrar(cliente)
    token = jwt.encode({"sub": "1"}, JWT_SECRET_TESTE, algorithm="HS256")
    cliente.cookies.clear()
    cliente.cookies.set("fundamenta_sessao", token)
    assert cliente.get("/api/auth/eu").status_code == 401
