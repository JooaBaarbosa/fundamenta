"""Confere, offline, se cada alvo de `perguntas.yaml` existe no corpus e não está revogado.

Para cada alvo `"{urn}#{rotulo_chave}"` o script localiza o arquivo da norma no clone do acervo
(sem banco, sem embeddings), lê com `ler_documento`, divide com `dividir_em_trechos` e verifica que
o `rotulo_chave` existe e que nenhum trecho dele está revogado. Normas apelidadas (tabela de
`apelidos.yaml`) são divididas com o mesmo `nome_curto` da ingestão.

Uso (a partir de `backend/`):

    uv run python evals/recuperacao/verificar_alvos.py --fonte C:/caminho/para/leis [--verboso]

Com `--casos`, confere também as `citacoes_esperadas` de
`evals/ponta_a_ponta/casos.yaml` (Task 21), com as mesmas regras.

Sai com código 1 se algum alvo falhar (arquivo ausente, chave inexistente ou revogada).
"""

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

from fundamenta.apelidos import carregar_apelidos, nome_curto
from fundamenta.ingest.documento import NormaDoc, ler_documento
from fundamenta.ingest.trechos import dividir_em_trechos
from fundamenta.rotulos import URN_CF

PERGUNTAS = Path(__file__).resolve().parent / "perguntas.yaml"
CASOS = Path(__file__).resolve().parents[1] / "ponta_a_ponta" / "casos.yaml"
_URN_LEX = re.compile(
    r"^urn:lex:br:federal:(?P<slug>[a-z.]+):(?P<data>\d{4})-\d{2}-\d{2};(?P<num>\w+)$"
)
_PASTAS = {
    "lei": ("leis-ordinarias", "lei"),
    "decreto.lei": ("decretos-lei", "del"),
    "lei.complementar": ("leis-complementares", "lcp"),
}


def localizar(fonte: Path, urn: str) -> Path | None:
    """Caminho do arquivo da norma/decisão no clone, ou None."""
    if urn == URN_CF:
        return fonte / "constituicao.md"
    if urn.startswith("jur:"):
        _, tribunal, _, numero = urn.split(":", 3)
        for candidato in sorted((fonte / "jurisprudencia" / tribunal).glob(f"*/*-{numero}.md")):
            if _urn_do_arquivo(candidato, fonte) == urn:
                return candidato
        return None
    m = _URN_LEX.match(urn)
    if m is None or m["slug"] not in _PASTAS:
        return None
    pasta, prefixo = _PASTAS[m["slug"]]
    data = urn.split(":")[-1].split(";")[0]
    caminho = fonte / "federal" / pasta / m["data"] / f"{prefixo}-{m['num']}-{data}.md"
    return caminho if caminho.exists() else None


def _urn_do_arquivo(caminho: Path, fonte: Path) -> str:
    return ler_documento(caminho, fonte).urn


def alvos_de(item: dict) -> list[str]:
    """Alvos do item: `alvos` (perguntas de recuperação) ou `citacoes_esperadas` (casos)."""
    return item.get("alvos") or item.get("citacoes_esperadas") or []


def verificar(fonte: Path, perguntas: list[dict], verboso: bool) -> int:
    apelidos = carregar_apelidos()
    por_norma: dict[str, set[str]] = defaultdict(set)
    for p in perguntas:
        for alvo in alvos_de(p):
            urn, _, chave = alvo.partition("#")
            por_norma[urn].add(chave)

    falhas = 0
    docs: dict[str, tuple[NormaDoc, dict[str, bool]]] = {}
    for urn, chaves in sorted(por_norma.items()):
        caminho = localizar(fonte, urn)
        if caminho is None:
            print(f"FALHA  {urn}: arquivo não encontrado no corpus")
            falhas += len(chaves)
            continue
        doc = ler_documento(caminho, fonte)
        if doc.urn != urn:
            print(f"FALHA  {urn}: o arquivo {doc.caminho_arquivo} tem a URN {doc.urn}")
            falhas += len(chaves)
            continue
        trechos = dividir_em_trechos(doc, nome_curto(urn, apelidos))
        revogado: dict[str, bool] = {}
        textos: dict[str, str] = {}
        for t in trechos:
            revogado[t.rotulo_chave] = revogado.get(t.rotulo_chave, False) or t.revogado
            textos.setdefault(t.rotulo_chave, t.texto)
        docs[urn] = (doc, revogado)
        if doc.revogada:
            print(f"AVISO  {urn}: norma marcada como revogada (não será ingerida)")
            falhas += len(chaves)
            continue
        for chave in sorted(chaves):
            if chave not in revogado:
                print(f"FALHA  {urn}#{chave}: chave inexistente em {doc.caminho_arquivo}")
                falhas += 1
            elif revogado[chave]:
                print(f"FALHA  {urn}#{chave}: trecho revogado")
                falhas += 1
            elif verboso:
                resumo = " ".join(textos[chave].split())[:110]
                print(f"ok     {doc.titulo[:38]:38} {chave:12} {resumo}")

    total = sum(len(alvos_de(p)) for p in perguntas)
    ids = {a for p in perguntas for a in alvos_de(p)}
    print(
        f"\n{len(perguntas)} perguntas, {total} alvos ({len(ids)} distintos) em {len(por_norma)} "
        f"normas: {len(ids) - falhas} ok, {falhas} com falha"
    )
    return falhas


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--fonte", type=Path, required=True, help="raiz do clone do acervo (com checkout)"
    )
    p.add_argument("--perguntas", type=Path, default=PERGUNTAS)
    p.add_argument(
        "--casos", action="store_true", help="confere também evals/ponta_a_ponta/casos.yaml"
    )
    p.add_argument("--verboso", action="store_true", help="mostra o início do texto de cada alvo")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]  # console do Windows
    perguntas = yaml.safe_load(args.perguntas.read_text(encoding="utf-8"))
    if args.casos:
        perguntas += yaml.safe_load(CASOS.read_text(encoding="utf-8"))
    sys.exit(1 if verificar(args.fonte, perguntas, args.verboso) else 0)


if __name__ == "__main__":
    main()
