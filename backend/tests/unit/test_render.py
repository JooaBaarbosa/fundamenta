from fundamenta.agent.prompts import ESQUEMA_ANALISE
from fundamenta.agent.render import analise_para_markdown, textos_citados

ANALISE = {
    "fatos_relevantes": ["Empregada demitida grávida."],
    "questoes_juridicas": [
        {
            "questao": "Há estabilidade da gestante?",
            "fundamentos": [{"afirmacao": "A gestante tem estabilidade.", "citacoes": ["T5"]}],
            "jurisprudencia": [{"tese": "Desconhecimento não afasta.", "citacoes": ["T9", "T10"]}],
        }
    ],
    "teses_possiveis": ["Reintegração."],
    "riscos_e_contrapontos": [{"texto": "Prova da gravidez.", "citacoes": []}],
    "informacoes_faltantes": [],
    "proximos_passos": ["Juntar exame."],
}


def test_render():
    md = analise_para_markdown(ANALISE)
    assert "## Questão 1 — Há estabilidade da gestante?" in md
    assert "- A gestante tem estabilidade. [T5]" in md
    assert "- Desconhecimento não afasta. [T9] [T10]" in md
    assert "- Prova da gravidez.\n" in md
    secoes = [
        "## Fatos relevantes",
        "## Questão 1 — ",
        "## Teses possíveis",
        "## Riscos e contrapontos",
        "## Informações faltantes",
        "## Próximos passos",
    ]
    posicoes = [md.index(s) for s in secoes]
    assert posicoes == sorted(posicoes)


def test_render_normaliza_citacoes():
    analise = {**ANALISE, "riscos_e_contrapontos": [{"texto": "R.", "citacoes": ["[T3]", "4"]}]}
    assert "- R. [T3] [T4]" in analise_para_markdown(analise)


def test_textos_citados_para_o_verificador():
    analise = {
        **ANALISE,
        "riscos_e_contrapontos": [{"texto": "R.", "citacoes": ["4"]}],
        "teses_possiveis": ["Reintegração com base no [T7]."],
        "informacoes_faltantes": ["Data do exame."],
    }
    assert textos_citados(analise) == [
        "Empregada demitida grávida.",
        "Há estabilidade da gestante?",
        "A gestante tem estabilidade. [T5]",
        "Desconhecimento não afasta. [T9] [T10]",
        "Reintegração com base no [T7].",
        "R. [T4]",
        "Data do exame.",
        "Juntar exame.",
    ]


def _objetos(esquema: dict):
    if esquema.get("type") == "object":
        yield esquema
        for filho in esquema["properties"].values():
            yield from _objetos(filho)
    elif esquema.get("type") == "array":
        yield from _objetos(esquema["items"])


def test_esquema():
    assert set(ESQUEMA_ANALISE["required"]) == {
        "fatos_relevantes",
        "questoes_juridicas",
        "teses_possiveis",
        "riscos_e_contrapontos",
        "informacoes_faltantes",
        "proximos_passos",
    }
    objetos = list(_objetos(ESQUEMA_ANALISE))
    assert len(objetos) == 5
    for o in objetos:
        assert o["additionalProperties"] is False
        assert set(o["required"]) == set(o["properties"])
    risco = ESQUEMA_ANALISE["properties"]["riscos_e_contrapontos"]["items"]
    assert set(risco["properties"]) == {"texto", "citacoes"}
