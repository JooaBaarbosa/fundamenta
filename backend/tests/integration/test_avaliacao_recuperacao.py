from collections.abc import Iterator
from pathlib import Path

import pytest
from _db import truncar
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.apelidos import carregar_apelidos
from fundamenta.embeddings import FakeEmbedder
from fundamenta.evals.recuperacao import avaliar_recuperacao, carregar_perguntas, formatar_tabela
from fundamenta.ingest.fonte import listar_arquivos
from fundamenta.ingest.pipeline import ingerir_documentos
from fundamenta.retrieval.busca import Acervo

pytestmark = pytest.mark.integration

RAIZ = Path(__file__).resolve().parent.parent / "fixtures" / "acervo"

PERGUNTAS = """\
- id: t1
  pergunta: o réu poderá oferecer contestação por petição no prazo de quinze dias
  alvos: ["urn:lex:br:federal:lei:2015-03-16;13105#art. 335"]
  area: processo civil
- id: t2
  pergunta: justa causa para rescisão do contrato de trabalho pelo empregador
  alvos: ["urn:lex:br:federal:decreto.lei:1943-05-01;5452#art. 482"]
  area: trabalho
- id: t3
  pergunta: desconhecimento do estado gravídico pelo empregador estabilidade provisória gestante
  alvos: ["jur:tst:sumula:244#integral"]
  area: trabalho
"""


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


def test_avaliar_recuperacao_sobre_o_acervo_de_fixtures(acervo: Acervo, tmp_path: Path):
    arquivo = tmp_path / "perguntas.yaml"
    arquivo.write_text(PERGUNTAS, encoding="utf-8")
    perguntas = carregar_perguntas(arquivo)
    assert [p.id for p in perguntas] == ["t1", "t2", "t3"]

    resultado = avaliar_recuperacao(acervo, perguntas, ["hibrida", "vetorial", "textual"])

    assert list(resultado) == ["hibrida", "vetorial", "textual"]
    assert resultado["textual"]["recall@8"] == 1.0
    assert resultado["textual"]["MRR"] > 0.3
    assert resultado["hibrida"]["recall@8"] == 1.0
    assert "| textual |" in formatar_tabela(resultado)
