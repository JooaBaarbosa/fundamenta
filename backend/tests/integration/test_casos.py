from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fundamenta.models import Mensagem

pytestmark = pytest.mark.integration

SENHA = "senha-segura-123"


def _logado(app: FastAPI, email: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/registrar", json={"email": email, "senha": SENHA})
    assert r.status_code == 201
    return c


@pytest.fixture
def ana(cliente: TestClient) -> TestClient:
    r = cliente.post("/api/auth/registrar", json={"email": "ana@exemplo.com", "senha": SENHA})
    assert r.status_code == 201
    return cliente


@pytest.fixture
def beto(cliente: TestClient) -> Iterator[TestClient]:
    c = _logado(cliente.app, "beto@exemplo.com")  # type: ignore[arg-type]
    yield c
    c.close()


def _criar(c: TestClient, titulo: str) -> dict:
    r = c.post("/api/casos", json={"titulo": titulo})
    assert r.status_code == 201
    return r.json()


def test_exige_login(cliente: TestClient):
    assert cliente.get("/api/casos").status_code == 401
    assert cliente.post("/api/casos", json={"titulo": "x"}).status_code == 401
    assert cliente.get("/api/casos/1/mensagens").status_code == 401


def test_criar_e_listar(ana: TestClient):
    caso = _criar(ana, "Ação de despejo")
    assert caso["titulo"] == "Ação de despejo"
    assert caso["arquivado"] is False
    assert set(caso) == {"id", "titulo", "arquivado", "criado_em", "atualizado_em"}
    assert [c["id"] for c in ana.get("/api/casos").json()] == [caso["id"]]


@pytest.mark.parametrize("titulo", ["", "x" * 201])
def test_titulo_invalido_da_422(ana: TestClient, titulo: str):
    assert ana.post("/api/casos", json={"titulo": titulo}).status_code == 422


def test_lista_ordenada_por_atualizado_em_desc(ana: TestClient):
    a = _criar(ana, "A")
    b = _criar(ana, "B")
    assert [c["id"] for c in ana.get("/api/casos").json()] == [b["id"], a["id"]]
    ana.patch(f"/api/casos/{a['id']}", json={"titulo": "A2"})
    assert [c["id"] for c in ana.get("/api/casos").json()] == [a["id"], b["id"]]


def test_patch_titulo_e_atualizado_em(ana: TestClient):
    caso = _criar(ana, "Antigo")
    r = ana.patch(f"/api/casos/{caso['id']}", json={"titulo": "Novo"})
    assert r.status_code == 200
    assert r.json()["titulo"] == "Novo"
    assert r.json()["atualizado_em"] > caso["atualizado_em"]
    assert r.json()["criado_em"] == caso["criado_em"]


def test_patch_parcial_preserva_titulo(ana: TestClient):
    caso = _criar(ana, "Manter")
    r = ana.patch(f"/api/casos/{caso['id']}", json={"arquivado": True})
    assert r.json()["titulo"] == "Manter"
    assert r.json()["arquivado"] is True


def test_patch_titulo_invalido_da_422(ana: TestClient):
    caso = _criar(ana, "Ok")
    assert ana.patch(f"/api/casos/{caso['id']}", json={"titulo": ""}).status_code == 422


def test_arquivados(ana: TestClient):
    ativo = _criar(ana, "Ativo")
    velho = _criar(ana, "Velho")
    ana.patch(f"/api/casos/{velho['id']}", json={"arquivado": True})
    assert [c["id"] for c in ana.get("/api/casos").json()] == [ativo["id"]]
    ids = {c["id"] for c in ana.get("/api/casos", params={"arquivados": True}).json()}
    assert ids == {ativo["id"], velho["id"]}


def test_busca_ignora_caixa_e_acento(ana: TestClient):
    acao = _criar(ana, "Ação Trabalhista")
    _criar(ana, "Inventário")
    for q in ("acao", "AÇÃO", "trabalh"):
        assert [c["id"] for c in ana.get("/api/casos", params={"q": q}).json()] == [acao["id"]]
    assert ana.get("/api/casos", params={"q": "inventario"}).json()[0]["titulo"] == "Inventário"
    assert ana.get("/api/casos", params={"q": "nada"}).json() == []


def test_busca_escapa_curingas(ana: TestClient):
    _criar(ana, "100% culpa")
    _criar(ana, "nome_composto")
    _criar(ana, "outro caso")
    assert len(ana.get("/api/casos", params={"q": "%"}).json()) == 1
    assert len(ana.get("/api/casos", params={"q": "_"}).json()) == 1
    assert len(ana.get("/api/casos", params={"q": "o_c"}).json()) == 0
    assert len(ana.get("/api/casos", params={"q": "a\\"}).json()) == 0


def test_mensagens_em_ordem_cronologica(ana: TestClient, sessao: Session):
    caso = _criar(ana, "Com mensagens")
    sessao.add_all(
        [
            Mensagem(caso_id=caso["id"], papel="usuario", modo="pergunta", conteudo={"texto": "1"}),
            Mensagem(
                caso_id=caso["id"],
                papel="assistente",
                modo="pergunta",
                conteudo={"texto": "2"},
                citacoes=[{"urn": "x"}],
                modelo="claude-haiku-5-5",
                custo_usd=Decimal("0.001234"),
            ),
        ]
    )
    sessao.commit()
    r = ana.get(f"/api/casos/{caso['id']}/mensagens")
    assert r.status_code == 200
    msgs = r.json()
    assert [m["conteudo"]["texto"] for m in msgs] == ["1", "2"]
    assert msgs[0]["citacoes"] is None
    assert msgs[1]["citacoes"] == [{"urn": "x"}]
    assert msgs[1]["custo_usd"] == "0.001234"
    assert set(msgs[1]) == {
        "id",
        "papel",
        "modo",
        "conteudo",
        "citacoes",
        "modelo",
        "custo_usd",
        "status",
        "criado_em",
    }


def test_delete_remove_caso_e_mensagens(ana: TestClient, sessao: Session):
    caso = _criar(ana, "Apagar")
    sessao.add(Mensagem(caso_id=caso["id"], papel="usuario", modo="caso", conteudo={}))
    sessao.commit()
    assert ana.delete(f"/api/casos/{caso['id']}").status_code == 204
    assert ana.get("/api/casos").json() == []
    assert ana.get(f"/api/casos/{caso['id']}/mensagens").status_code == 404
    sessao.expire_all()
    assert sessao.scalar(select(func.count()).select_from(Mensagem)) == 0


def test_isolamento_entre_usuarios(ana: TestClient, beto: TestClient, sessao: Session):
    caso = _criar(ana, "Segredo de Ana")
    sessao.add(Mensagem(caso_id=caso["id"], papel="usuario", modo="caso", conteudo={}))
    sessao.commit()
    url = f"/api/casos/{caso['id']}"
    assert beto.get("/api/casos").json() == []
    assert beto.get("/api/casos", params={"q": "segredo"}).json() == []
    assert beto.get(f"{url}/mensagens").status_code == 404
    assert beto.patch(url, json={"titulo": "invadido"}).status_code == 404
    assert beto.delete(url).status_code == 404
    # nada mudou para a dona
    assert ana.get("/api/casos").json()[0]["titulo"] == "Segredo de Ana"
    sessao.expire_all()
    assert sessao.scalar(select(func.count()).select_from(Mensagem)) == 1


def test_caso_inexistente_da_404(ana: TestClient):
    assert ana.get("/api/casos/9999/mensagens").status_code == 404
    assert ana.patch("/api/casos/9999", json={"titulo": "x"}).status_code == 404
    assert ana.delete("/api/casos/9999").status_code == 404
