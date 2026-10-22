from datetime import date
from pathlib import Path

import pytest

from fundamenta.ingest.documento import DocumentoInvalido, ler_documento, slug
from fundamenta.rotulos import URN_CF

RAIZ = Path(__file__).parent.parent / "fixtures" / "acervo"


def test_lei_federal():
    d = ler_documento(RAIZ / "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md", RAIZ)
    assert d.urn == "urn:lex:br:federal:lei:2015-03-16;13105"
    assert (d.tipo, d.numero, d.data, d.esfera) == (
        "Lei Ordinária",
        "13105",
        date(2015, 3, 16),
        "federal",
    )
    assert d.revogada is False and d.uf is None and d.tribunal is None
    assert d.caminho_arquivo == "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md"
    assert d.corpo.lstrip().startswith("# Lei nº 13.105")
    assert "titulo:" not in d.corpo
    assert d.fonte_url == "https://normas.leg.br/?urn=urn:lex:br:federal:lei:2015-03-16;13105"
    assert d.ementa == "Código de Processo Civil."


def test_constituicao_sem_cabecalho():
    d = ler_documento(RAIZ / "constituicao.md", RAIZ)
    assert d.urn == URN_CF and d.tipo == "Constituição" and d.data == date(1988, 10, 5)
    assert d.titulo == "Constituição da República Federativa do Brasil de 1988"
    assert d.esfera == "federal" and d.numero == "1988" and d.revogada is False
    assert d.fonte_url.startswith("https://www.planalto.gov.br/ccivil_03/constituicao/")
    assert d.corpo.startswith("# Constituição da República")


def test_jurisprudencia_gera_urn_sintetica():
    d = ler_documento(RAIZ / "jurisprudencia/tst/sumulas/sumula-244.md", RAIZ)
    assert d.urn == "jur:tst:sumula:244" and d.esfera == "jurisprudencia" and d.tribunal == "TST"
    d2 = ler_documento(RAIZ / "jurisprudencia/stf/repercussao-geral/tema-497.md", RAIZ)
    assert d2.urn == "jur:stf:tema-de-repercussao-geral:497" and d2.tribunal == "STF"
    assert d2.data is None
    d3 = ler_documento(RAIZ / "jurisprudencia/tst/orientacoes-jurisprudenciais/oj-sdc-13.md", RAIZ)
    assert d3.urn == "jur:tst:orientacao-jurisprudencial:sdc-13"
    assert d3.revogada is True


def test_lei_revogada():
    d = ler_documento(RAIZ / "federal/leis-ordinarias/1999/lei-revogada.md", RAIZ)
    assert d.revogada is True and d.urn == "urn:lex:br:federal:lei:1999-01-19;9780"


def test_decreto_lei_urn():
    d = ler_documento(RAIZ / "federal/decretos-lei/1943/del-5452-1943-05-01.md", RAIZ)
    assert d.urn == "urn:lex:br:federal:decreto.lei:1943-05-01;5452"
    assert d.tipo == "Decreto-Lei"


def test_estadual_sem_urn_usa_uf_e_urn_derivada(tmp_path):
    pasta = tmp_path / "estaduais" / "AC" / "leis" / "1971"
    pasta.mkdir(parents=True)
    arq = pasta / "lei-1.md"
    arq.write_text(
        '---\ntitulo: "Lei 1"\nuf: "AC"\ntipo: "Lei"\nnumero: 1\ndata: 1971-07-05\n'
        'fonte: "https://x"\n---\n# Lei 1\n',
        encoding="utf-8",
    )
    d = ler_documento(arq, tmp_path)
    assert d.esfera == "estadual" and d.uf == "AC" and d.numero == "1"
    assert d.urn == "estadual:estaduais/AC/leis/1971/lei-1"


def test_cabecalho_quebrado(tmp_path):
    (tmp_path / "x.md").write_text("---\ntitulo: [\n---\n# x", encoding="utf-8")
    with pytest.raises(DocumentoInvalido):
        ler_documento(tmp_path / "x.md", tmp_path)


@pytest.mark.parametrize("faltando", ["titulo", "tipo", "fonte"])
def test_campo_obrigatorio_ausente(tmp_path, faltando):
    campos = {"titulo": "T", "tipo": "Lei", "fonte": "https://x"}
    del campos[faltando]
    cab = "".join(f'{k}: "{v}"\n' for k, v in campos.items())
    pasta = tmp_path / "federal"
    pasta.mkdir()
    (pasta / "x.md").write_text(f"---\n{cab}---\n# x", encoding="utf-8")
    with pytest.raises(DocumentoInvalido, match=faltando):
        ler_documento(pasta / "x.md", tmp_path)


def test_sem_cabecalho_fora_da_constituicao(tmp_path):
    (tmp_path / "x.md").write_text("# x", encoding="utf-8")
    with pytest.raises(DocumentoInvalido):
        ler_documento(tmp_path / "x.md", tmp_path)


def test_data_vazia_vira_none(tmp_path):
    pasta = tmp_path / "federal"
    pasta.mkdir()
    (pasta / "x.md").write_text(
        '---\ntitulo: "T"\ntipo: "Lei"\nnumero: "1"\ndata:\nurn: "u:1"\nfonte: "f"\n---\n# x',
        encoding="utf-8",
    )
    assert ler_documento(pasta / "x.md", tmp_path).data is None


def test_slug():
    assert slug("Tema de repercussão geral") == "tema-de-repercussao-geral"
    assert slug("Súmula") == "sumula"
    assert slug("  Orientação  Jurisprudencial ") == "orientacao-jurisprudencial"
