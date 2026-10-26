from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.models import UsoLLM

pytestmark = pytest.mark.integration


def test_uso_reflete_custo_registrado(cliente: TestClient, fabrica: sessionmaker[Session]):
    r = cliente.post("/api/auth/registrar", json={"email": "ana@x.com", "senha": "senha-123456"})
    usuario_id = r.json()["id"]
    assert cliente.get("/api/uso").json() == {
        "usado_usuario": "0",
        "teto_usuario": "1",
        "usado_global": "0",
        "teto_global": "5",
    }
    with fabrica() as s:
        s.add(UsoLLM(usuario_id=usuario_id, modelo="claude-haiku-5-5", custo_usd=Decimal("0.25")))
        s.add(UsoLLM(usuario_id=None, modelo="claude-haiku-5-5", custo_usd=Decimal("0.5")))
        s.commit()

    corpo = cliente.get("/api/uso").json()

    assert Decimal(corpo["usado_usuario"]) == Decimal("0.25")
    assert Decimal(corpo["usado_global"]) == Decimal("0.75")
    assert (corpo["teto_usuario"], corpo["teto_global"]) == ("1", "5")


def test_uso_exige_login(cliente: TestClient):
    assert cliente.get("/api/uso").status_code == 401
