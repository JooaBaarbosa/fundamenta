"""Comando `fundamenta-eval`: avaliações do Fundamenta."""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import cast, get_args

from fundamenta.agent.agente import Agente
from fundamenta.agent.ferramentas import ExecutorFerramentas
from fundamenta.apelidos import carregar_apelidos
from fundamenta.budget.medidor import Medidor
from fundamenta.config import get_settings
from fundamenta.db import criar_engine, fabrica_sessao
from fundamenta.embeddings import obter_embedder
from fundamenta.evals import ponta_a_ponta
from fundamenta.evals.recuperacao import K, avaliar_recuperacao, carregar_perguntas, formatar_tabela
from fundamenta.llm.claude import ClaudeClient
from fundamenta.llm.tipos import UsoTokens
from fundamenta.retrieval.busca import Acervo, Modo

# src/fundamenta/evals/cli.py -> raiz do backend (parents[3]) e do repositório (parents[4])
_BACKEND = Path(__file__).resolve().parents[3]
PERGUNTAS_PADRAO = _BACKEND / "evals" / "recuperacao" / "perguntas.yaml"
CASOS_PADRAO = _BACKEND / "evals" / "ponta_a_ponta" / "casos.yaml"
SAIDA_PADRAO = _BACKEND.parent / "docs" / "eval"


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="fundamenta-eval", description="Avaliações do Fundamenta.")
    sub = p.add_subparsers(dest="comando", required=True)
    r = sub.add_parser("recuperacao", help="recall@8 e MRR da busca no acervo ingerido")
    r.add_argument("--modelo", choices=["e5-small", "bge-m3", "fake"], default="e5-small")
    r.add_argument("--modos", default="hibrida,vetorial,textual", help="separados por vírgula")
    r.add_argument("--perguntas", type=Path, default=PERGUNTAS_PADRAO)
    r.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    e = sub.add_parser(
        "ponta-a-ponta",
        help="agente + verificador de citações + juiz sobre perguntas e casos (gasta API)",
    )
    e.add_argument("--modelo", choices=["haiku", "sonnet"], default="haiku")
    e.add_argument("--embedding", choices=["e5-small", "bge-m3", "fake"], default="e5-small")
    e.add_argument("--sem-juiz", action="store_true", help="não julga o suporte das afirmações")
    e.add_argument("--amostra-juiz", type=int, default=ponta_a_ponta.AMOSTRA_JUIZ)
    e.add_argument(
        "--estimar", action="store_true", help="só imprime o custo previsto, sem chamar a API"
    )
    e.add_argument("--casos", type=Path, default=CASOS_PADRAO)
    e.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    return p.parse_args(argv)


def _modos(texto: str) -> list[Modo]:
    validos = get_args(Modo)
    modos = [m.strip() for m in texto.split(",") if m.strip()]
    invalidos = [m for m in modos if m not in validos]
    if invalidos or not modos:
        raise SystemExit(f"Modos inválidos: {invalidos or texto!r}; use {', '.join(validos)}")
    return cast("list[Modo]", modos)


def _gravar(saida: Path, nome: str, relatorio: str) -> Path:
    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / nome
    destino.write_text(relatorio, encoding="utf-8")
    return destino


def _ponta_a_ponta(args: argparse.Namespace) -> None:
    itens = ponta_a_ponta.carregar_itens(args.casos)
    com_juiz = not args.sem_juiz
    if args.estimar:
        print(
            ponta_a_ponta.descrever_estimativa(len(itens), args.modelo, args.amostra_juiz, com_juiz)
        )
        return

    settings = get_settings()
    if not settings.anthropic_api_key:
        raise SystemExit("Configure ANTHROPIC_API_KEY para rodar a avaliação de ponta a ponta.")
    claude = ClaudeClient(settings.anthropic_api_key)
    engine = criar_engine(settings.database_url)
    rel = ponta_a_ponta.RelatorioE2E()
    try:
        with fabrica_sessao(engine)() as sessao:
            medidor = Medidor(sessao, settings)

            def apos(modelo: str, uso: UsoTokens) -> None:
                medidor.registrar(None, None, modelo, uso)
                sessao.commit()  # o gasto é gravado a cada chamada: nunca se perde

            acervo = Acervo(sessao, obter_embedder(args.embedding), carregar_apelidos())
            agente = Agente(claude, ExecutorFerramentas(acervo), settings)
            ponta_a_ponta.avaliar_ponta_a_ponta(
                itens,
                agente,
                acervo,
                claude if com_juiz else None,
                args.amostra_juiz,
                aprofundado=args.modelo == "sonnet",
                antes_de_chamar=lambda: medidor.verificar(None),
                apos_chamar=apos,
                relatorio=rel,
            )
    except BaseException:
        rel.parcial = True  # erro inesperado: o relatório do que foi medido ainda é gravado
        raise
    finally:
        engine.dispose()
        _escrever_relatorio_e2e(args, itens, rel)


def _escrever_relatorio_e2e(
    args: argparse.Namespace, itens: list[ponta_a_ponta.Item], rel: ponta_a_ponta.RelatorioE2E
) -> None:
    if not rel.itens:
        # falhou antes de medir qualquer item: não há o que relatar, e um relatório vazio
        # sobrescreveria o de uma rodada anterior do mesmo dia
        print("Nenhum item foi avaliado; nenhum relatório gravado.", file=sys.stderr)
        return
    hoje = date.today().isoformat()
    aviso = (
        "\n> **Relatório parcial**: a avaliação não terminou (orçamento esgotado, erro em "
        "algum item ou interrupção); as métricas cobrem só o que foi medido.\n"
        if rel.parcial
        else ""
    )
    texto = (
        f"# Avaliação de ponta a ponta ({args.modelo}, {hoje})\n{aviso}\n"
        f"{len(itens)} itens (perguntas e casos); citações conferidas pelo verificador "
        f"determinístico e amostra de até {args.amostra_juiz} pares julgada pelo Haiku.\n\n"
        f"{ponta_a_ponta.formatar_tabela(rel)}\n\n## Por item\n\n"
        f"{ponta_a_ponta.formatar_itens(rel)}\n"
    )
    destino = _gravar(args.saida, f"ponta-a-ponta-{args.modelo}-{hoje}.md", texto)
    print(ponta_a_ponta.formatar_tabela(rel))
    print(f"\nRelatório gravado em {destino}")


def main(argv: Sequence[str] | None = None) -> None:
    args = _argumentos(argv)
    if args.comando == "ponta-a-ponta":
        _ponta_a_ponta(args)
        return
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
    destino = _gravar(args.saida, f"recuperacao-{args.modelo}-{hoje}.md", relatorio)
    print(tabela)
    print(f"\nRelatório gravado em {destino}")


if __name__ == "__main__":
    main()
