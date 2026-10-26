import re
from collections.abc import Iterator
from decimal import Decimal
from typing import cast

import pytest
from _db import acervo_de_teste, truncar
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from fundamenta import seed
from fundamenta.agent.render import analise_para_markdown
from fundamenta.api.seguranca import verificar_senha
from fundamenta.config import get_settings
from fundamenta.models import Caso, Mensagem, Trecho, Usuario
from fundamenta.retrieval.busca import Acervo

pytestmark = pytest.mark.integration

FONTES = {
    ("urn:lex:br:federal:constituicao:1988-10-05;1988", "art. 7"),
    ("urn:lex:br:federal:constituicao:1988-10-05;1988", "adct:art. 10"),
    ("urn:lex:br:federal:decreto.lei:1943-05-01;5452", "art. 391-a"),
    ("jur:tst:sumula:244", "integral"),
    ("jur:stf:tema-de-repercussao-geral:497", "integral"),
}


@pytest.fixture
def limpo(acervo_ingerido: None, engine: Engine) -> Iterator[None]:
    yield
    truncar(engine, ("app",))


def _semear(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        seed.semear(s, acervo_de_teste(s))


def _citacoes_da_analise(analise: dict) -> list[str]:
    ids = []
    for questao in analise["questoes_juridicas"]:
        for item in questao["fundamentos"] + questao["jurisprudencia"]:
            ids += item["citacoes"]
    for item in analise["riscos_e_contrapontos"]:
        ids += item["citacoes"]
    return ids


def test_seed_idempotente_com_ids_existentes(limpo: None, fabrica: sessionmaker[Session]):
    _semear(fabrica)
    _semear(fabrica)

    with fabrica() as s:
        [usuario] = s.scalars(select(Usuario)).all()
        assert usuario.email == "demo@fundamenta.local"
        assert verificar_senha("demo-fundamenta", usuario.senha_hash)
        [caso] = s.scalars(select(Caso)).all()
        assert (caso.usuario_id, caso.titulo) == (usuario.id, seed.TITULO_DEMO)
        pergunta, resposta = s.scalars(
            select(Mensagem).where(Mensagem.caso_id == caso.id).order_by(Mensagem.id)
        ).all()
        ids_fontes = {
            s.scalars(
                select(Trecho.id).where(
                    Trecho.norma_urn == urn, Trecho.rotulo_chave == chave, Trecho.parte == 0
                )
            ).one()
            for urn, chave in FONTES
        }
        assert s.scalar(select(func.count()).select_from(Mensagem)) == 2

    assert (pergunta.papel, pergunta.modo) == ("usuario", "caso")
    assert pergunta.conteudo["texto"]
    assert (resposta.papel, resposta.modo, resposta.status) == ("assistente", "caso", "ok")
    assert resposta.custo_usd == Decimal(0)

    analise = resposta.conteudo["analise"]
    citadas = _citacoes_da_analise(analise)
    assert all(re.fullmatch(r"T\d+", c) for c in citadas)
    assert {int(c[1:]) for c in citadas} == ids_fontes
    assert resposta.conteudo["markdown"] == analise_para_markdown(analise)
    assert set(resposta.conteudo["fontes"]) == ids_fontes

    assert resposta.citacoes
    assert {c["selo"] for c in resposta.citacoes} == {"verificada"}
    assert {c["trecho_id"] for c in resposta.citacoes if c["origem"] == "id"} == ids_fontes


def test_titulo_demo_identifica_a_demonstracao():
    assert seed.TITULO_DEMO == "Demonstração: gestante em contrato de experiência"
    assert seed._carregar_demo()["titulo"] == seed.TITULO_DEMO


def test_seed_renomeia_caso_demo_com_titulo_antigo(limpo: None, fabrica: sessionmaker[Session]):
    _semear(fabrica)
    with fabrica() as s:
        caso = s.scalars(select(Caso)).one()
        caso.titulo = seed.TITULOS_DEMO_ANTIGOS[0]  # título das versões anteriores
        s.commit()

    _semear(fabrica)

    with fabrica() as s:
        [caso] = s.scalars(select(Caso)).all()
        assert caso.titulo == seed.TITULO_DEMO
        assert s.scalar(select(func.count()).select_from(Mensagem)) == 2


class _AcervoVazio:
    def buscar_por_chave(self, urn: str, rotulo_chave: str) -> None:
        return None


def test_seed_sem_acervo_falha_sem_gravar(limpo: None, fabrica: sessionmaker[Session]):
    with fabrica() as s, pytest.raises(seed.ErroSeed, match="rode fundamenta-ingest antes"):
        seed.semear(s, cast(Acervo, _AcervoVazio()))

    with fabrica() as s:
        assert s.scalar(select(func.count()).select_from(Usuario)) == 0


def test_comando_usa_database_url(
    limpo: None, pg_url: str, fabrica: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DATABASE_URL", pg_url)
    monkeypatch.setenv("JWT_SECRET", "segredo-de-teste-com-mais-de-32-caracteres!")
    monkeypatch.setenv("EMBEDDING_MODEL", "fake")
    get_settings.cache_clear()
    try:
        seed.main()
    finally:
        get_settings.cache_clear()

    with fabrica() as s:
        assert s.scalar(select(func.count()).select_from(Caso)) == 1
