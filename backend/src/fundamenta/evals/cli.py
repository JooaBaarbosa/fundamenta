"""Comando `fundamenta-eval`: avaliações do Fundamenta."""

import argparse
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import cast, get_args

from fundamenta.apelidos import carregar_apelidos
from fundamenta.config import get_settings
from fundamenta.db import criar_engine, fabrica_sessao
from fundamenta.embeddings import obter_embedder
from fundamenta.evals.recuperacao import K, avaliar_recuperacao, carregar_perguntas, formatar_tabela
from fundamenta.retrieval.busca import Acervo, Modo

# src/fundamenta/evals/cli.py -> raiz do backend (parents[3]) e do repositório (parents[4])
_BACKEND = Path(__file__).resolve().parents[3]
PERGUNTAS_PADRAO = _BACKEND / "evals" / "recuperacao" / "perguntas.yaml"
SAIDA_PADRAO = _BACKEND.parent / "docs" / "eval"


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="fundamenta-eval", description="Avaliações do Fundamenta.")
    sub = p.add_subparsers(dest="comando", required=True)
    r = sub.add_parser("recuperacao", help="recall@8 e MRR da busca no acervo ingerido")
    r.add_argument("--modelo", choices=["e5-small", "bge-m3", "fake"], default="e5-small")
    r.add_argument("--modos", default="hibrida,vetorial,textual", help="separados por vírgula")
    r.add_argument("--perguntas", type=Path, default=PERGUNTAS_PADRAO)
    r.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    return p.parse_args(argv)


def _modos(texto: str) -> list[Modo]:
    validos = get_args(Modo)
    modos = [m.strip() for m in texto.split(",") if m.strip()]
    invalidos = [m for m in modos if m not in validos]
    if invalidos or not modos:
        raise SystemExit(f"Modos inválidos: {invalidos or texto!r}; use {', '.join(validos)}")
    return cast("list[Modo]", modos)


def main(argv: Sequence[str] | None = None) -> None:
    args = _argumentos(argv)
    modos = _modos(args.modos)
    perguntas = carregar_perguntas(args.perguntas)
    engine = criar_engine(get_settings().database_url)
    try:
        with fabrica_sessao(engine)() as sessao:
            acervo = Acervo(sessao, obter_embedder(args.modelo), carregar_apelidos())
            resultado = avaliar_recuperacao(acervo, perguntas, modos)
    finally:
        engine.dispose()

    tabela = formatar_tabela(resultado)
    hoje = date.today().isoformat()
    relatorio = (
        f"# Avaliação de recuperação ({args.modelo}, {hoje})\n\n"
        f"{len(perguntas)} perguntas; recall@{K} e MRR por modo de busca.\n\n{tabela}\n"
    )
    args.saida.mkdir(parents=True, exist_ok=True)
    destino = args.saida / f"recuperacao-{args.modelo}-{hoje}.md"
    destino.write_text(relatorio, encoding="utf-8")
    print(tabela)
    print(f"\nRelatório gravado em {destino}")


if __name__ == "__main__":
    main()
