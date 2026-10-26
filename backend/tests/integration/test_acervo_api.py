import dataclasses

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.models import Trecho
from fundamenta.retrieval.tipos import TrechoRecuperado

pytestmark = pytest.mark.integration

AVISO = (
    "Conteúdo informativo gerado por IA a partir de conversões automáticas; "
    "confira a fonte oficial e o Diário Oficial."
)
URN_CLT = "urn:lex:br:federal:decreto.lei:1943-05-01;5452"
CAMPOS = {f.name for f in dataclasses.fields(TrechoRecuperado)}


@pytest.fixture
def logado(cliente_acervo: TestClient) -> TestClient:
    r = cliente_acervo.post(
        "/api/auth/registrar", json={"email": "ana@x.com", "senha": "senha-segura-123"}
    )
    assert r.status_code == 201
    return cliente_acervo


def _id(fabrica: sessionmaker[Session], chave: str) -> int:
    with fabrica() as s:
        return s.scalars(
            select(Trecho.id).where(
                Trecho.norma_urn == URN_CLT, Trecho.rotulo_chave == chave, Trecho.parte == 0
            )
        ).one()


def test_trecho_com_aviso(logado: TestClient, fabrica: sessionmaker[Session]):
    id_ = _id(fabrica, "art. 391-a")

    r = logado.get(f"/api/acervo/trechos/{id_}")

    assert r.status_code == 200
    corpo = r.json()
    assert set(corpo) == CAMPOS | {"aviso"}
    assert corpo["aviso"] == AVISO
    assert (corpo["id"], corpo["norma_urn"], corpo["rotulo"]) == (id_, URN_CLT, "Art. 391-A")
    assert "confirmação do estado de gravidez" in corpo["texto"]
    assert corpo["revogado"] is False and corpo["tipo_fonte"] == "legislacao"


def test_vizinhos(logado: TestClient, fabrica: sessionmaker[Session]):
    r = logado.get(f"/api/acervo/trechos/{_id(fabrica, 'art. 391-a')}/vizinhos")

    assert r.status_code == 200
    corpo = r.json()
    assert set(corpo) == {"anterior", "proximo"}
    assert corpo["anterior"]["rotulo_chave"] == "art. 59-a"
    assert corpo["proximo"]["rotulo_chave"] == "art. 482"
    assert set(corpo["proximo"]) == CAMPOS


def test_vizinho_ausente_e_null(logado: TestClient, fabrica: sessionmaker[Session]):
    with fabrica() as s:
        ultimo = s.scalars(
            select(Trecho.id)
            .where(Trecho.norma_urn == URN_CLT, Trecho.parte == 0)
            .order_by(Trecho.ordem.desc())
            .limit(1)
        ).one()

    corpo = logado.get(f"/api/acervo/trechos/{ultimo}/vizinhos").json()

    assert corpo["proximo"] is None and corpo["anterior"] is not None


def test_trecho_inexistente_404(logado: TestClient):
    assert logado.get("/api/acervo/trechos/999999").status_code == 404
    assert logado.get("/api/acervo/trechos/999999/vizinhos").status_code == 404


def test_exige_login(cliente_acervo: TestClient):
    assert cliente_acervo.get("/api/acervo/trechos/1").status_code == 401
    assert cliente_acervo.get("/api/acervo/trechos/1/vizinhos").status_code == 401
