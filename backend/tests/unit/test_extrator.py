# pyright: reportAttributeAccessIssue=false, reportOptionalMemberAccess=false
import pytest

from fundamenta.apelidos import carregar_apelidos
from fundamenta.citations.extrator import RefJuris, RefLei, extrair_citacoes
from fundamenta.rotulos import URN_CF

AP = carregar_apelidos()

URN_CPC = "urn:lex:br:federal:lei:2015-03-16;13105"
URN_CLT = "urn:lex:br:federal:decreto.lei:1943-05-01;5452"
URN_CC = "urn:lex:br:federal:lei:2002-01-10;10406"
URN_CDC = "urn:lex:br:federal:lei:1990-09-11;8078"
URN_CP = "urn:lex:br:federal:decreto.lei:1940-12-07;2848"


def _norma(urn: str, segmento: str | None = None):
    return ("norma", urn, segmento)


SEM = None

# entrada -> (norma, artigo, juris)
CASOS = [
    # artigos + apelidos
    ("art. 335 do CPC", _norma(URN_CPC), "art. 335", None),
    ("Art. 7º, XXIX, da CF/88", _norma(URN_CF), "art. 7", None),
    ("arts. 482 da CLT", _norma(URN_CLT), "art. 482", None),
    ("art. 10, II, b, do ADCT", _norma(URN_CF, "adct"), "art. 10", None),
    ("artigo 391-A da Consolidação das Leis do Trabalho", _norma(URN_CLT), "art. 391-a", None),
    ("art. 1.636 do CC", _norma(URN_CC), "art. 1636", None),
    ("Art. 5º, caput, da Constituição Federal", _norma(URN_CF), "art. 5", None),
    ("art. 5º, § 2º, da CRFB/88", _norma(URN_CF), "art. 5", None),
    ("art. 927, parágrafo único, do Código Civil", _norma(URN_CC), "art. 927", None),
    ("art. 5º, inciso XXXV, da CF", _norma(URN_CF), "art. 5", None),
    ("art.5 do CDC", _norma(URN_CDC), "art. 5", None),
    ("ART. 121 DO CP", _norma(URN_CP), "art. 121", None),
    ("art. 457-A da CLT", _norma(URN_CLT), "art. 457-a", None),
    ("art. 7º-A da CLT", _norma(URN_CLT), "art. 7-a", None),
    ("art. 5o do CPC", _norma(URN_CPC), "art. 5", None),
    ("art. 20, §§ 2º e 3º, do Código de Processo Civil", _norma(URN_CPC), "art. 20", None),
    ("art. 14, I, do Código de Defesa do Consumidor", _norma(URN_CDC), "art. 14", None),
    ("art. 1º do ADCT", _norma(URN_CF, "adct"), "art. 1", None),
    ("art. 5º da Lei 10.406/2002", RefLei("lei", "10406", 2002), "art. 5", None),
    # leis
    ("Lei 8.078/90", RefLei("lei", "8078", 1990), None, None),
    ("art. 1º da Lei nº 13.467, de 2017", RefLei("lei", "13467", 2017), "art. 1", None),
    ("LC 123/2006", RefLei("lei complementar", "123", 2006), None, None),
    (
        "Lei Complementar nº 101, de 4 de maio de 2000",
        RefLei("lei complementar", "101", 2000),
        None,
        None,
    ),
    ("Decreto-Lei 5.452/43", RefLei("decreto-lei", "5452", 1943), None, None),
    ("Decreto nº 678/92", RefLei("decreto", "678", 1992), None, None),
    ("Lei 14.133/21", RefLei("lei", "14133", 2021), None, None),
    ("Lei nº 9.099", RefLei("lei", "9099", None), None, None),
    # jurisprudência
    ("Súmula 331 do TST", SEM, None, RefJuris("TST", "sumula", "331")),
    ("Súm. 331/TST", SEM, None, RefJuris("TST", "sumula", "331")),
    ("Súmula nº 244, item III, do TST", SEM, None, RefJuris("TST", "sumula", "244")),
    ("Súmula 7 do Superior Tribunal de Justiça", SEM, None, RefJuris("STJ", "sumula", "7")),
    ("Súmula 54 do STJ", SEM, None, RefJuris("STJ", "sumula", "54")),
    ("Súmula 473 do STF", SEM, None, RefJuris("STF", "sumula", "473")),
    ("Súmula Vinculante 13", SEM, None, RefJuris("STF", "sumula-vinculante", "13")),
    ("Súmula Vinculante nº 37 do STF", SEM, None, RefJuris("STF", "sumula-vinculante", "37")),
    ("SV 11", SEM, None, RefJuris("STF", "sumula-vinculante", "11")),
    ("Tema 497 do STF", SEM, None, RefJuris("STF", "tema-de-repercussao-geral", "497")),
    ("Tema 1.046 do STF", SEM, None, RefJuris("STF", "tema-de-repercussao-geral", "1046")),
    ("Tema 1001 do STJ", SEM, None, RefJuris("STJ", "tema-repetitivo", "1001")),
    ("Tema Repetitivo 1001 do STJ", SEM, None, RefJuris("STJ", "tema-repetitivo", "1001")),
    ("Tema 69/STF", SEM, None, RefJuris("STF", "tema-de-repercussao-geral", "69")),
    (
        "OJ 191 da SDI-1 do TST",
        SEM,
        None,
        RefJuris("TST", "orientacao-jurisprudencial", "sdi1-191"),
    ),
    ("OJ nº 394 da SBDI-1", SEM, None, RefJuris("TST", "orientacao-jurisprudencial", "sdi1-394")),
    (
        "Orientação Jurisprudencial 3 da SDI-2",
        SEM,
        None,
        RefJuris("TST", "orientacao-jurisprudencial", "sdi2-3"),
    ),
    ("OJ 13 da SDC", SEM, None, RefJuris("TST", "orientacao-jurisprudencial", "sdc-13")),
    (
        "OJ 5 da SDI-1 Transitória",
        SEM,
        None,
        RefJuris("TST", "orientacao-jurisprudencial", "sdi1t-5"),
    ),
    (
        "OJ Transitória 5 da SDI-1",
        SEM,
        None,
        RefJuris("TST", "orientacao-jurisprudencial", "sdi1t-5"),
    ),
]


def _esperado(norma):
    return norma


@pytest.mark.parametrize(("entrada", "norma", "artigo", "juris"), CASOS, ids=[c[0] for c in CASOS])
def test_extrai(entrada, norma, artigo, juris):
    cs = extrair_citacoes(entrada, AP)
    assert cs, f"nada extraído de {entrada!r}"
    c = cs[0]
    if isinstance(norma, tuple):
        _, urn, segmento = norma
        assert c.norma is not None and not isinstance(c.norma, RefLei)
        assert (c.norma.urn, c.norma.segmento) == (urn, segmento)
    else:
        assert c.norma == norma
    assert c.artigo == artigo
    assert c.juris == juris
    assert len(cs) == 1


def test_artigo_solto_herda_ultima_norma():
    cs = extrair_citacoes("Nos termos do CPC, o réu contesta em 15 dias, conforme o art. 335.", AP)
    assert cs[-1].norma.urn == URN_CPC and cs[-1].artigo == "art. 335"


def test_artigo_solto_sem_norma_previa():
    [c] = extrair_citacoes("Conforme o art. 5º, todos são iguais.", AP)
    assert c.norma is None and c.artigo == "art. 5"


def test_artigo_solto_herda_lei_generica():
    cs = extrair_citacoes("A Lei 8.078/90 dispõe; veja o art. 6.", AP)
    assert cs[-1].norma == RefLei("lei", "8078", 1990) and cs[-1].artigo == "art. 6"


def test_norma_explicita_vence_a_herdada():
    cs = extrair_citacoes("No CPC, o art. 335 da CLT não se aplica.", AP)
    assert cs[-1].norma.urn == URN_CLT


def test_lista_de_artigos():
    cs = extrair_citacoes("arts. 5º, 7º e 9º da CLT", AP)
    assert [c.artigo for c in cs] == ["art. 5", "art. 7", "art. 9"]
    assert {c.norma.urn for c in cs} == {URN_CLT}


def test_posicoes_apontam_para_o_texto_original():
    texto = "Veja o Art. 7º, XXIX, da CF/88 e a Súmula 331 do TST."
    cs = extrair_citacoes(texto, AP)
    assert [c.texto for c in cs] == ["Art. 7º, XXIX, da CF/88", "Súmula 331 do TST"]
    for c in cs:
        assert texto[c.inicio : c.fim] == c.texto


def test_norma_sozinha_e_citacao_sem_artigo():
    [c] = extrair_citacoes("Aplica-se o Código de Defesa do Consumidor.", AP)
    assert c.norma.urn == URN_CDC and c.artigo is None and c.juris is None


def test_siglas_curtas_exigem_maiusculas():
    assert extrair_citacoes("ela lia o cp e o cc", AP) == []


def test_sem_citacoes():
    assert extrair_citacoes("Nada a citar aqui, apenas 15 dias.", AP) == []


def test_tema_sem_tribunal_e_ignorado():
    assert extrair_citacoes("O tema 5 foi debatido.", AP) == []


def test_ordem_de_aparicao_mista():
    cs = extrair_citacoes("Súmula 331 do TST; art. 482 da CLT; Tema 497 do STF.", AP)
    assert [(c.juris is not None, c.artigo) for c in cs] == [
        (True, None),
        (False, "art. 482"),
        (True, None),
    ]


def test_mapeamento_compilado_uma_vez():
    from fundamenta.citations import extrator

    extrair_citacoes("art. 1 do CPC", AP)
    padroes = extrator._CACHE[id(AP)]
    extrair_citacoes("art. 2 do CPC", AP)
    assert extrator._CACHE[id(AP)] is padroes


@pytest.mark.parametrize(
    "entrada",
    [
        "O artigo 15 dias foi longo.",
        "O prazo de 15 dias é legal.",
        "Pagou artigo 20 reais na loja.",
        "Cerca de artigo 10 por cento.",
        "Veja o artigo 5 foi dito.",
    ],
)
def test_artigo_por_extenso_sem_marcador_e_ignorado(entrada):
    assert extrair_citacoes(entrada, AP) == []


def test_artigo_por_extenso_com_marcador_continua_valido():
    [c] = extrair_citacoes("Conforme o artigo 5º, todos são iguais.", AP)
    assert c.artigo == "art. 5" and c.norma is None


def test_artigo_por_extenso_dias_nao_herda_norma():
    cs = extrair_citacoes("Pelo CPC, o artigo 15 dias foi longo.", AP)
    assert [c.artigo for c in cs] == [None]


def test_heranca_reinicia_em_quebra_de_paragrafo():
    cs = extrair_citacoes("Veja a Lei 8.078/90.\n\nEm outro assunto, o art. 3.", AP)
    assert cs[-1].artigo == "art. 3" and cs[-1].norma is None


def test_heranca_reinicia_com_linha_em_branco_com_espacos():
    cs = extrair_citacoes("Veja o CPC.\n  \nO art. 3 vale.", AP)
    assert cs[-1].norma is None


def test_heranca_mantida_dentro_do_paragrafo():
    cs = extrair_citacoes("Veja a Lei 8.078/90.\nO art. 3 vale.", AP)
    assert cs[-1].norma == RefLei("lei", "8078", 1990)


def test_artigo_nao_herda_norma_citada_depois():
    cs = extrair_citacoes("O art. 335, conforme o CPC.", AP)
    assert cs[0].artigo == "art. 335" and cs[0].norma is None
    assert cs[1].artigo is None and cs[1].norma.urn == URN_CPC
