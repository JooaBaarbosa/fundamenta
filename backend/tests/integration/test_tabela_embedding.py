import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from fundamenta.embeddings import FakeEmbedder, garantir_tabela_embedding
from fundamenta.models import Norma, Trecho

pytestmark = pytest.mark.integration


def _trecho(sessao: Session) -> int:
    sessao.add(Norma(urn="urn:lex:br:federal:lei:2000;1", titulo="Lei X", tipo="lei"))
    sessao.flush()
    t = Trecho(
        norma_urn="urn:lex:br:federal:lei:2000;1",
        rotulo="Art. 1º",
        rotulo_chave="art-1",
        parte=0,
        ordem=1,
        caminho="Lei X > Art. 1º",
        texto="texto",
        hash="h",
    )
    sessao.add(t)
    sessao.commit()
    return t.id


def test_garantir_tabela_e_idempotente_e_aceita_vetor(sessao: Session):
    emb = FakeEmbedder()
    nome = garantir_tabela_embedding(sessao, emb)
    assert garantir_tabela_embedding(sessao, emb) == nome == "acervo.emb_fake"
    sessao.commit()

    trecho_id = _trecho(sessao)
    vetor = emb.consulta("justa causa")
    sessao.execute(
        text(f"INSERT INTO {nome} (trecho_id, vetor) VALUES (:i, CAST(:v AS vector))"),
        {"i": trecho_id, "v": str(vetor)},
    )
    sessao.commit()
    dim = sessao.execute(text(f"SELECT vector_dims(vetor) FROM {nome}")).scalar_one()
    assert dim == emb.dim

    indices = sessao.execute(
        text("SELECT indexdef FROM pg_indexes WHERE schemaname='acervo' AND tablename='emb_fake'")
    ).scalars()
    assert any("hnsw" in d and "vector_cosine_ops" in d for d in indices)


def test_vetor_com_dimensao_errada_e_rejeitado(sessao: Session):
    emb = FakeEmbedder()
    nome = garantir_tabela_embedding(sessao, emb)
    sessao.commit()
    trecho_id = _trecho(sessao)
    with pytest.raises(Exception, match="dimensions"):
        sessao.execute(
            text(f"INSERT INTO {nome} (trecho_id, vetor) VALUES (:i, CAST('[1,2,3]' AS vector))"),
            {"i": trecho_id},
        )
