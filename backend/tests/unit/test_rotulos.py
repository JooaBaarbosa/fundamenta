import pytest

from fundamenta.rotulos import URN_CF, chave_artigo, normalizar_artigo


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Art. 7º", "art. 7"),
        ("art 5o", "art. 5"),
        ("Art. 457-A", "art. 457-a"),
        ("7", "art. 7"),
        ("Art. 1o.", "art. 1"),
        ("ART. 2º-B", "art. 2-b"),
    ],
)
def test_normalizar_artigo(entrada: str, esperado: str):
    assert normalizar_artigo(entrada) == esperado


@pytest.mark.parametrize(
    ("segmento", "artigo", "esperado"),
    [(None, "art. 10", "art. 10"), ("adct", "art. 10", "adct:art. 10")],
)
def test_chave_artigo(segmento: str | None, artigo: str, esperado: str):
    assert chave_artigo(segmento, artigo) == esperado


def test_urn_cf():
    assert URN_CF == "urn:lex:br:federal:constituicao:1988-10-05;1988"
