from _acervo_falso import URN_CPC, AcervoFalso, trecho

from fundamenta.agent.ferramentas import DEFINICOES, ExecutorFerramentas
from fundamenta.llm.tipos import ChamadaFerramenta

NENHUM = "Nenhum resultado no acervo para esta busca."


def _chamar(acervo: AcervoFalso, nome: str, entrada: dict):
    return ExecutorFerramentas(acervo).executar(ChamadaFerramenta("c1", nome, entrada))


def test_definicoes_estritas():
    nomes = [d["name"] for d in DEFINICOES]
    assert nomes == ["buscar_legislacao", "buscar_jurisprudencia", "ler_artigo"]
    for d in DEFINICOES:
        esquema = d["input_schema"]
        assert d["strict"] is True
        assert esquema["additionalProperties"] is False
        assert set(esquema["required"]) == set(esquema["properties"])
    tribunal = DEFINICOES[1]["input_schema"]["properties"]["tribunal"]
    assert {"type": "string", "enum": ["STF", "STJ", "TST", "TNU"]} in tribunal["anyOf"]


def test_formato_vigente_e_revogado():
    acervo = AcervoFalso([trecho(1, "Prazo de 15 dias."), trecho(2, revogado=True)])
    texto, trechos, erro = _chamar(
        acervo, "buscar_legislacao", {"consulta": "prazo", "norma": None}
    )
    assert not erro
    assert [t.id for t in trechos] == [1, 2]
    assert texto == (
        "[T1] CPC > Art. 1 (vigente)\nPrazo de 15 dias.\n\n[T2] CPC > Art. 2 (REVOGADO)\nTexto."
    )
    assert acervo.buscas == [
        {"consulta": "prazo", "tipo_fonte": "legislacao", "tribunal": None, "norma_urn": None}
    ]


def test_texto_cortado_em_1200():
    acervo = AcervoFalso([trecho(7, "a" * 1500)])
    texto, _, _ = _chamar(acervo, "buscar_legislacao", {"consulta": "x", "norma": None})
    assert texto == "[T7] CPC > Art. 7 (vigente)\n" + "a" * 1200


def test_norma_resolvida_por_apelido():
    acervo = AcervoFalso([trecho(1)])
    _chamar(acervo, "buscar_legislacao", {"consulta": "prazo", "norma": "CPC"})
    assert acervo.buscas[0]["norma_urn"] == URN_CPC


def test_jurisprudencia_com_tribunal():
    sumula = trecho(
        9, "Súmula 244.", tipo_fonte="jurisprudencia", tribunal="TST", caminho="TST > Súmula 244"
    )
    acervo = AcervoFalso([trecho(1), sumula])
    texto, trechos, erro = _chamar(
        acervo, "buscar_jurisprudencia", {"consulta": "gestante", "tribunal": "TST"}
    )
    assert not erro and trechos == [sumula]
    assert texto.startswith("[T9] TST > Súmula 244 (vigente)")
    assert acervo.buscas[0]["tipo_fonte"] == "jurisprudencia"


def test_ler_artigo_texto_integral():
    acervo = AcervoFalso([trecho(335, "b" * 3000)])
    texto, trechos, erro = _chamar(acervo, "ler_artigo", {"norma": "CPC", "artigo": "335"})
    assert not erro and [t.id for t in trechos] == [335]
    assert texto == "[T335] CPC > Art. 335 (vigente)\n" + "b" * 3000


def test_vazio():
    acervo = AcervoFalso([])
    assert _chamar(acervo, "buscar_legislacao", {"consulta": "x", "norma": None}) == (
        NENHUM,
        [],
        False,
    )
    assert _chamar(acervo, "ler_artigo", {"norma": "CPC", "artigo": "1"}) == (NENHUM, [], False)


def test_ferramenta_desconhecida_e_entrada_invalida():
    acervo = AcervoFalso([trecho(1)])
    for nome, entrada in [
        ("apagar_tudo", {}),
        ("buscar_legislacao", {}),
        ("buscar_legislacao", {"consulta": "  ", "norma": None}),
        ("buscar_jurisprudencia", {"consulta": "x", "tribunal": "TJSP"}),
        ("ler_artigo", {"norma": "CPC"}),
        ("ler_artigo", {"norma": "CPC", "artigo": 5}),
    ]:
        texto, trechos, erro = _chamar(acervo, nome, entrada)
        assert erro and trechos == [] and texto, (nome, entrada)
    assert acervo.buscas == []
