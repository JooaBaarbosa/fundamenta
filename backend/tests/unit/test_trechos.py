from dataclasses import replace
from pathlib import Path

from fundamenta.ingest.documento import ler_documento
from fundamenta.ingest.trechos import dividir_em_trechos

RAIZ = Path(__file__).parent.parent / "fixtures" / "acervo"
CF = "constituicao.md"
CLT = "federal/decretos-lei/1943/del-5452-1943-05-01.md"
CPC = "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md"
CDC = "federal/leis-ordinarias/1990/lei-8078-1990-09-11.md"
LEI_13467 = "federal/leis-ordinarias/2017/lei-13467-2017-07-13.md"
LEI_9780 = "federal/leis-ordinarias/1999/lei-revogada.md"
LONGA = "federal/leis-ordinarias/2000/lei-sintetica-longa.md"
SUMULA_244 = "jurisprudencia/tst/sumulas/sumula-244.md"


def trechos(rel, **kw):
    return dividir_em_trechos(ler_documento(RAIZ / rel, RAIZ), **kw)


def por_chave(ts):
    return {(t.rotulo_chave, t.parte): t for t in ts}


def test_cpc_artigo_com_incisos_e_paragrafos():
    t = por_chave(trechos(CPC, nome_curto="CPC"))[("art. 335", 0)]
    assert t.rotulo == "Art. 335" and "III - prevista no art. 231" in t.texto and "§ 2º" in t.texto
    assert t.caminho.startswith("CPC › ") and t.caminho.endswith("› Art. 335") and not t.revogado


def test_clt_segmento_preliminar_e_revogado():
    ts = por_chave(trechos(CLT, nome_curto="CLT"))
    assert "Fica aprovada a Consolidação" in ts[("preliminar:art. 1", 0)].texto
    assert "Esta Consolidação estatui" in ts[("art. 1", 0)].texto
    assert ts[("art. 17", 0)].revogado is True
    assert ("art. 59-a", 0) in ts and ts[("art. 59-a", 0)].rotulo == "Art. 59-A"
    assert ("art. 391-a", 0) in ts
    assert "TÍTULO I — INTRODUÇÃO" in ts[("art. 1", 0)].caminho
    assert ts[("preliminar:art. 1", 0)].rotulo == "Preliminar, Art. 1"


def test_constituicao_adct():
    ts = por_chave(trechos(CF, nome_curto="CF"))
    assert ("art. 7", 0) in ts and ("adct:art. 10", 0) in ts
    assert ts[("adct:art. 10", 0)].rotulo == "ADCT, Art. 10"
    assert ts[("preambulo", 0)].rotulo == "Preâmbulo"
    assert ("adct:art. 1", 0) in ts  # formato "**Art. 1º.**"
    assert "TÍTULO" not in ts[("adct:art. 10", 0)].caminho  # o H1 do ADCT zera a hierarquia


def test_cdc_hierarquia_completa():
    t = por_chave(trechos(CDC, nome_curto="CDC"))[("art. 8", 0)]
    assert "TÍTULO I" in t.caminho and "CAPÍTULO IV" in t.caminho and "Seção I" in t.caminho
    assert "CAPÍTULO I —" not in t.caminho


def test_artigos_citados_entre_aspas_nao_abrem_trecho():  # Review Focus 1
    ts = trechos(LEI_13467)
    chaves = [t.rotulo_chave for t in ts if t.parte == 0]
    assert chaves == ["preambulo", "art. 1", "art. 2", "art. 3", "art. 6"]
    linhas = por_chave(ts)[("art. 1", 0)].texto.split("\n")
    assert any(linha.startswith("“Art.2º ....") for linha in linhas)
    assert any(linha.startswith("“Art.10-A. O sócio retirante") for linha in linhas)
    assert '"Art. 4º-A. Considera-se' in por_chave(ts)[("art. 2", 0)].texto


def test_negrito_antes_do_ponto_e_aspas_retas():
    ts = trechos(LEI_9780)
    assert [t.rotulo_chave for t in ts] == ["preambulo", "art. 1", "art. 2"]


def test_artigo_longo_quebrado_em_partes():
    ts = [t for t in trechos(LONGA) if t.rotulo_chave == "art. 1"]
    assert len(ts) >= 2 and [t.parte for t in ts] == list(range(len(ts)))
    caput = ts[0].texto.split("\n")[0]
    assert all(t.texto.startswith(caput) for t in ts)
    assert all(len(t.texto) // 4 <= 1500 + len(caput) // 4 for t in ts)
    assert ts[1].rotulo == "Art. 1 (parte 2)"
    assert len({t.hash for t in ts}) == len(ts)


def test_sumula_um_trecho():
    [t] = trechos(SUMULA_244)
    assert (t.rotulo, t.rotulo_chave) == ("Súmula nº 244 do TST", "integral")
    assert t.caminho == "Súmula nº 244 do TST" and t.parte == 0 and t.ordem == 0
    assert not t.texto.startswith("#") and t.texto.startswith("SUM-244")


def test_hash_estavel_e_ordem():
    a, b = trechos(CPC), trechos(CPC)
    assert [t.hash for t in a] == [t.hash for t in b]
    assert [t.ordem for t in a] == list(range(len(a)))


def test_hierarquia_por_linhas_sem_cabecalho_markdown():
    doc = ler_documento(RAIZ / CPC, RAIZ)
    corpo = (
        "# Lei X\n\nPreâmbulo.\n\n**TÍTULO II**\n\nCAPÍTULO III\n\n"
        "Art. 5º Texto do artigo cinco.\n\n"
        "O art. 7º é citado no meio do texto e não abre artigo.\n\n"
        "Art. 6º (Revogado).\n"
    )
    ts = por_chave(dividir_em_trechos(replace(doc, corpo=corpo), nome_curto="X"))
    assert set(ts) == {("preambulo", 0), ("art. 5", 0), ("art. 6", 0)}
    assert ts[("art. 5", 0)].caminho == "X › TÍTULO II › CAPÍTULO III › Art. 5"
    assert ts[("art. 6", 0)].revogado is True and not ts[("art. 5", 0)].revogado
    assert "não abre artigo" in ts[("art. 5", 0)].texto
    assert "TÍTULO II" not in ts[("preambulo", 0)].texto


def test_cabecalho_dentro_de_texto_citado_nao_entra_na_hierarquia():  # Review Focus 1
    doc = ler_documento(RAIZ / LEI_13467, RAIZ)
    corpo = (
        "# Lei Y\n\n"
        "**Art. 1º** A CLT passa a vigorar com as seguintes alterações:\n\n"
        "“Art. 75 ....................\n\n"
        "#### CAPÍTULO II-A — DO TELETRABALHO\n\n"
        "'Art.75-A. A prestação de serviços em teletrabalho.'\n\n"
        "**Art. 2º** Esta Lei entra em vigor na data de sua publicação.\n"
    )
    ts = por_chave(dividir_em_trechos(replace(doc, corpo=corpo), nome_curto="Y"))
    assert ts[("art. 2", 0)].caminho == "Y › Art. 2"
    assert "#### CAPÍTULO II-A — DO TELETRABALHO" in ts[("art. 1", 0)].texto


def test_artigo_sem_ponto_apos_art():  # CC real: "Art 1.636. O pai ou a mãe…"
    doc = ler_documento(RAIZ / CPC, RAIZ)
    corpo = (
        "# Lei Z\n\n"
        "Art. 1.635. Extingue-se o poder familiar.\n\n"
        "Art 1.636. O pai ou a mãe que contrai novas núpcias não perde o poder familiar.\n\n"
        "Arts. 22 a 24. Esta linha não abre artigo.\n\n"
        "Art5 também não abre artigo.\n"
    )
    ts = por_chave(dividir_em_trechos(replace(doc, corpo=corpo)))
    assert set(ts) == {("art. 1635", 0), ("art. 1636", 0)}
    assert "O pai ou a mãe" not in ts[("art. 1635", 0)].texto
    assert "Art5 também" in ts[("art. 1636", 0)].texto


def test_revogado_seguido_de_notas_e_artigos_agrupados():  # CLT real: arts. 21, 128, 324
    doc = ler_documento(RAIZ / CLT, RAIZ)
    corpo = (
        "# Lei W\n\n"
        "**Art. 21.** *(Revogado pela Lei nº 13.874, de 20/9/2019)*\n\n"
        "Arts. 22 a 24. *(Revogados pelo Decreto-Lei nº 926, de 10/10/1969)*\n\n"
        "##### Seção III — Da Entrega das Carteiras\n\n"
        "**Art. 128.** *(Revogado pelo Decreto-Lei nº 229, de 28/2/1967)*\n\n"
        "#### CAPÍTULO IV — DAS FÉRIAS ANUAIS\n\n"
        "*(Denominação do capítulo com redação dada pelo Decreto-Lei nº 1.535, de 13/4/1977)*\n\n"
        "**Art. 324.** (Revogado).\n\n"
        "(Vide Lei nº 2.800, de 18/6/1956)\n\n"
        "**Art. 325.** Texto vigente do artigo.\n\n"
        "*(Artigo com redação dada pela Lei nº 1, de 1/1/2000)*\n\n"
        "**Art. 326.** *(Vide Lei nº 2.800, de 18/6/1956)*\n"
    )
    ts = por_chave(dividir_em_trechos(replace(doc, corpo=corpo)))
    assert [ts[(f"art. {n}", 0)].revogado for n in (21, 128, 324)] == [True, True, True]
    assert not ts[("art. 325", 0)].revogado and not ts[("art. 326", 0)].revogado
