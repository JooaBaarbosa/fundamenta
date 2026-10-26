import math

import pytest

from fundamenta.embeddings import FakeEmbedder, obter_embedder, tabela_embedding


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


class _Modelo:
    def __init__(self, nome: str, dim: int = 3):
        self.nome = nome
        self.dim = dim

    def passagens(self, textos):  # pragma: no cover - não usado
        raise NotImplementedError

    def consulta(self, texto):  # pragma: no cover - não usado
        raise NotImplementedError


def test_fake_e_deterministico_e_normalizado():
    e = FakeEmbedder()
    v1 = e.consulta("Justa causa")
    v2 = FakeEmbedder().consulta("Justa causa")
    assert v1 == v2
    assert len(v1) == e.dim == 64
    assert math.isclose(math.sqrt(sum(x * x for x in v1)), 1.0, abs_tol=1e-6)


def test_fake_textos_com_palavras_em_comum_ficam_proximos():
    e = FakeEmbedder()
    consulta = e.consulta("justa causa")
    perto, longe = e.passagens(["dispensa por justa causa", "prazo de contestação"])
    assert _cos(consulta, perto) > _cos(consulta, longe)


def test_fake_ignora_caixa_e_acento():
    e = FakeEmbedder()
    assert e.consulta("Contestação") == e.consulta("contestacao")


def test_fake_texto_vazio_nao_quebra():
    assert FakeEmbedder().consulta("") == [0.0] * 64


def test_nome_da_tabela():
    assert tabela_embedding(obter_embedder("fake")) == "acervo.emb_fake"
    assert tabela_embedding(_Modelo("e5-small")) == "acervo.emb_e5_small"
    assert tabela_embedding(_Modelo("bge-m3")) == "acervo.emb_bge_m3"


def test_nome_invalido_e_rejeitado():
    with pytest.raises(ValueError):
        tabela_embedding(_Modelo("x; DROP TABLE"))


def test_obter_embedder_desconhecido():
    with pytest.raises(ValueError):
        obter_embedder("nao-existe")


def test_sentence_transformer_nao_carrega_modelo_na_construcao():
    from fundamenta.embeddings import SentenceTransformerEmbedder

    e = SentenceTransformerEmbedder("e5-small")
    assert e.dim == 384
    assert e.nome == "e5-small"
