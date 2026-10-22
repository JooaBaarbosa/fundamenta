from pathlib import Path

from fundamenta.ingest.fonte import PASTAS_ONDA, listar_arquivos

RAIZ = Path(__file__).resolve().parent.parent / "fixtures" / "acervo"


def test_onda_1_tem_as_pastas_da_especificacao():
    assert PASTAS_ONDA[1][0] == "constituicao.md"
    assert len(PASTAS_ONDA[1]) == 12
    assert "jurisprudencia/tnu/sumulas" in PASTAS_ONDA[1]


def test_listar_arquivos_inclui_cf_e_sumula():
    achados = {p.relative_to(RAIZ).as_posix() for p in listar_arquivos(RAIZ, 1)}
    assert "constituicao.md" in achados
    assert "jurisprudencia/tst/sumulas/sumula-244.md" in achados


def test_listar_arquivos_ignora_prefixo_underscore_e_ordena(tmp_path: Path):
    pasta = tmp_path / "federal" / "leis-ordinarias"
    pasta.mkdir(parents=True)
    (pasta / "b.md").write_text("x", encoding="utf-8")
    (pasta / "a.md").write_text("x", encoding="utf-8")
    (pasta / "_indice.md").write_text("x", encoding="utf-8")
    (pasta / "nota.txt").write_text("x", encoding="utf-8")
    assert [p.name for p in listar_arquivos(tmp_path, 1)] == ["a.md", "b.md"]
