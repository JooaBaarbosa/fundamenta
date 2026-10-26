"""Acesso ao repositório-fonte do acervo: pastas por onda, checkout parcial e listagem."""

import subprocess
from pathlib import Path

PASTAS_ONDA: dict[int, list[str]] = {
    1: [
        "constituicao.md",
        "federal/leis-ordinarias",
        "federal/leis-complementares",
        "federal/decretos-lei",
        "jurisprudencia/stf/sumulas",
        "jurisprudencia/stf/sumulas-vinculantes",
        "jurisprudencia/stf/repercussao-geral",
        "jurisprudencia/stj/sumulas",
        "jurisprudencia/stj/repetitivos",
        "jurisprudencia/tst/sumulas",
        "jurisprudencia/tst/orientacoes-jurisprudenciais",
        "jurisprudencia/tnu/sumulas",
    ],
}


def _git(repo: Path, *args: str, entrada: bytes | None = None) -> bytes:
    resultado = subprocess.run(
        ["git", "-c", "core.longpaths=true", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        input=entrada,
    )
    return resultado.stdout


def preparar_sparse_checkout(repo: Path, onda: int) -> None:
    """Materializa no clone apenas as pastas da onda (sparse checkout sem cone)."""
    padroes = [f"/{p}" if p.endswith(".md") else f"/{p}/" for p in PASTAS_ONDA[onda]]
    _git(repo, "sparse-checkout", "set", "--no-cone", *padroes)
    # O clone do acervo não tem checkout e traz nomes inválidos no Windows (ex.: aspas),
    # então um `git checkout` completo falha. Monta o índice só com as pastas da onda.
    entradas = _git(repo, "ls-tree", "-r", "-z", "HEAD", "--", *PASTAS_ONDA[onda])
    _git(repo, "update-index", "--add", "-z", "--index-info", entrada=entradas)
    _git(repo, "checkout-index", "--all", "--force")


def listar_arquivos(repo: Path, onda: int) -> list[Path]:
    """Arquivos `*.md` das pastas da onda, sem os que começam com `_`, em ordem."""
    achados: set[Path] = set()
    for pasta in PASTAS_ONDA[onda]:
        alvo = repo / pasta
        if alvo.is_file():
            achados.add(alvo)
        elif alvo.is_dir():
            achados.update(alvo.rglob("*.md"))
    return sorted(p for p in achados if not p.name.startswith("_"))
