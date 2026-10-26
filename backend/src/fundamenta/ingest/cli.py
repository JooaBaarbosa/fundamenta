"""Comando `fundamenta-ingest`: carrega o acervo (uma onda) no banco."""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from tqdm import tqdm

from fundamenta.apelidos import carregar_apelidos
from fundamenta.config import get_settings
from fundamenta.db import criar_engine, fabrica_sessao
from fundamenta.embeddings import obter_embedder
from fundamenta.ingest.fonte import PASTAS_ONDA, listar_arquivos, preparar_sparse_checkout
from fundamenta.ingest.pipeline import RelatorioIngestao, ingerir_documentos

ARQUIVO_FALHAS = Path("ingest-relatorio.jsonl")


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="fundamenta-ingest", description="Ingere o acervo jurídico.")
    p.add_argument("--onda", type=int, required=True, choices=sorted(PASTAS_ONDA))
    p.add_argument("--fonte", type=Path, required=True, help="clone local do repositório do acervo")
    p.add_argument("--modelo", choices=["e5-small", "bge-m3", "fake"], default=None)
    p.add_argument("--limite", type=int, default=None, help="processa só os N primeiros arquivos")
    p.add_argument("--sem-checkout", action="store_true", help="não altera o sparse checkout")
    return p.parse_args(argv)


def _resumo(r: RelatorioIngestao) -> str:
    return "\n".join(
        [
            "Resumo da ingestão",
            f"  normas:               {r.normas}",
            f"  trechos novos:        {r.trechos_novos}",
            f"  trechos alterados:    {r.trechos_alterados}",
            f"  trechos inalterados:  {r.trechos_inalterados}",
            f"  trechos removidos:    {r.trechos_removidos}",
            f"  trechos revogados:    {r.revogados}",
            f"  normas revogadas ignoradas: {r.ignoradas_revogadas}",
            f"  falhas:               {r.falhas} (detalhes em {ARQUIVO_FALHAS})",
        ]
    )


def main(argv: Sequence[str] | None = None) -> None:
    args = _argumentos(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config = get_settings()

    if not args.sem_checkout:
        preparar_sparse_checkout(args.fonte, args.onda)
    arquivos = listar_arquivos(args.fonte, args.onda)
    if args.limite is not None:
        arquivos = arquivos[: args.limite]
    if not arquivos:
        raise SystemExit(
            f"Nenhum arquivo do acervo (onda {args.onda}) encontrado em {args.fonte}. "
            "Confira o caminho de --fonte; no Git Bash do Windows, um caminho como /acervo é "
            "convertido em caminho do Windows: prefixe o comando com MSYS_NO_PATHCONV=1."
        )

    embedder = obter_embedder(args.modelo or config.embedding_model)
    engine = criar_engine(config.database_url)
    try:
        with fabrica_sessao(engine)() as sessao:
            relatorio = ingerir_documentos(
                tqdm(arquivos, desc="Ingestão", unit="arq"),
                args.fonte,
                sessao,
                embedder,
                carregar_apelidos(),
                ARQUIVO_FALHAS,
            )
    finally:
        engine.dispose()
    print(_resumo(relatorio))


if __name__ == "__main__":
    main()
