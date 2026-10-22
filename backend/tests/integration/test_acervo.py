from collections.abc import Iterator
from pathlib import Path

import pytest
from _db import truncar
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.agent.ferramentas import resolver_norma
from fundamenta.apelidos import carregar_apelidos
from fundamenta.citations.extrator import RefLei
from fundamenta.embeddings import FakeEmbedder
from fundamenta.ingest.fonte import listar_arquivos
from fundamenta.ingest.pipeline import ingerir_documentos
from fundamenta.retrieval.busca import Acervo

pytestmark = pytest.mark.integration

RAIZ = Path(__file__).resolve().parent.parent / "fixtures" / "acervo"
URN_CPC = "urn:lex:br:federal:lei:2015-03-16;13105"
URN_CDC = "urn:lex:br:federal:lei:1990-09-11;8078"
URN_LONGA = "urn:lex:br:federal:lei:2000-01-01;99999"


@pytest.fixture(scope="module")
def acervo(
    fabrica: sessionmaker[Session], engine: Engine, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Acervo]:
    truncar(engine)
    apelidos = carregar_apelidos()
    embedder = FakeEmbedder()
    with fabrica() as sessao:
        ingerir_documentos(
            listar_arquivos(RAIZ, 1),
            RAIZ,
            sessao,
            embedder,
            apelidos,
            tmp_path_factory.mktemp("falhas") / "f.jsonl",
        )
        yield Acervo(sessao, embedder, apelidos)
    truncar(engine)


def test_textual_sem_acento(acervo: Acervo):
    assert acervo.buscar("consolidacao estatui normas", modo="textual")[0].rotulo_chave == "art. 1"


def test_citacao_explicita_vem_primeiro(acervo: Acervo):
    r = acervo.buscar("prazo art. 335 do CPC")
    assert (r[0].norma_urn, r[0].rotulo_chave) == (URN_CPC, "art. 335")
    assert len({t.id for t in r}) == len(r)


def test_filtros(acervo: Acervo):
    assert all(
        t.tipo_fonte == "jurisprudencia"
        for t in acervo.buscar("gestante", tipo_fonte="jurisprudencia")
    )
    assert all(not t.revogado for t in acervo.buscar("revogado lei 13.874"))
    assert any(t.revogado for t in acervo.buscar("revogado lei 13.874", incluir_revogados=True))


def test_filtro_tribunal_e_norma(acervo: Acervo):
    r = acervo.buscar("gestante", tribunal="TST")
    assert r and all(t.tribunal == "TST" for t in r)
    r = acervo.buscar("prazo", norma_urn=URN_CPC)
    assert r and all(t.norma_urn == URN_CPC for t in r)


def test_vetorial_e_consulta_vazia(acervo: Acervo):
    assert acervo.buscar("estabilidade gestante", modo="vetorial")
    assert acervo.buscar("   ") == []


def test_ler_artigo_por_apelido_e_segmento(acervo: Acervo):
    t = acervo.ler_artigo("CLT", "482")
    assert t is not None and t.rotulo == "Art. 482"
    t = acervo.ler_artigo("ADCT", "art. 10")
    assert t is not None and t.rotulo == "ADCT, Art. 10"
    assert acervo.ler_artigo("CPC", "9999") is None


def test_artigo_em_partes_volta_inteiro(acervo: Acervo):
    t = acervo.ler_artigo(URN_LONGA, "1")
    assert t is not None
    assert t.texto.count("§ 6º") == 1 and len(t.texto) > 7000
    assert "(parte" not in t.rotulo


def test_vizinhos(acervo: Acervo):
    t = acervo.ler_artigo("CPC", "335")
    assert t is not None
    ant, prox = acervo.vizinhos(t.id)
    assert ant is not None and prox is not None
    assert (ant.rotulo, prox.rotulo) == ("Art. 334", "Art. 336")
    primeiro = acervo.ler_artigo("CPC", "334")
    assert primeiro is not None and acervo.vizinhos(primeiro.id)[0] is None


def test_urn_por_numero(acervo: Acervo):
    assert acervo.urn_por_numero(RefLei("lei", "8078", 1990)) == URN_CDC
    assert acervo.urn_por_numero(RefLei("lei", "8078", None)) == URN_CDC
    assert acervo.urn_por_numero(RefLei("lei", "8078", 1991)) is None


def test_existe_revogada_trecho_e_chave(acervo: Acervo):
    assert acervo.existe_norma(URN_CPC) and not acervo.existe_norma("urn:x")
    assert not acervo.revogada(URN_CPC)
    t = acervo.buscar_por_chave(URN_CPC, "art. 336")
    assert t is not None and acervo.trecho(t.id) == t
    assert acervo.trecho(-1) is None
    assert acervo.buscar_por_chave(URN_CPC, "art. 1") is None


def test_artigo_em_partes_nao_encolhe_resultado(acervo: Acervo):
    consulta = "administração pública federal legalidade impessoalidade eficiência"
    r = acervo.buscar(consulta, norma_urn=URN_LONGA, limite=1)
    assert [t.rotulo_chave for t in r] == ["art. 1"]
    r = acervo.buscar(consulta, limite=3)
    assert len(r) == 3
    assert len({(t.norma_urn, t.rotulo_chave) for t in r}) == 3
    assert any(t.norma_urn == URN_LONGA for t in r)


def test_resolver_norma_no_acervo_real(acervo: Acervo):
    assert acervo.apelidos["cpc"].urn == URN_CPC
    assert resolver_norma(acervo, "código de processo civil") == URN_CPC
    assert resolver_norma(acervo, "Lei nº 13.105/2015") == URN_CPC
    assert resolver_norma(acervo, "Lei 8078/90") == URN_CDC
    assert resolver_norma(acervo, f" {URN_LONGA} ") == URN_LONGA
    assert resolver_norma(acervo, "urn:lex:br:federal:lei:2000-01-01;1") is None
    assert resolver_norma(acervo, "Lei 9.999/2001") is None
