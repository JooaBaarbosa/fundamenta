from pathlib import Path

import pytest

from fundamenta.config import get_settings
from fundamenta.ingest import cli


def test_sem_arquivos_sai_com_erro_claro(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    get_settings.cache_clear()

    def nao_chamar(*_a: object, **_kw: object):
        raise AssertionError("não deveria abrir o banco nem carregar o embedder")

    monkeypatch.setattr(cli, "criar_engine", nao_chamar)
    monkeypatch.setattr(cli, "obter_embedder", nao_chamar)
    try:
        with pytest.raises(SystemExit) as saida:
            cli.main(["--onda", "1", "--fonte", str(tmp_path), "--sem-checkout"])
    finally:
        get_settings.cache_clear()

    mensagem = str(saida.value.code)
    assert saida.value.code not in (0, None)
    assert "Nenhum arquivo" in mensagem and str(tmp_path) in mensagem
    assert "MSYS_NO_PATHCONV=1" in mensagem
