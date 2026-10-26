"""Avaliação de recuperação: recall@8 e MRR por modo de busca."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from fundamenta.evals.metricas import recall_em_k, rr
from fundamenta.retrieval.busca import Acervo, Modo

K = 8


@dataclass(frozen=True)
class Pergunta:
    id: str
    pergunta: str
    alvos: frozenset[str]  # "{urn}#{rotulo_chave}"
    area: str


def carregar_perguntas(caminho: Path) -> list[Pergunta]:
    itens = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    return [Pergunta(str(i["id"]), i["pergunta"], frozenset(i["alvos"]), i["area"]) for i in itens]


def avaliar_recuperacao(
    acervo: Acervo, perguntas: Sequence[Pergunta], modos: Sequence[Modo]
) -> dict[str, dict[str, float]]:
    """Média de recall@8 e MRR sobre as perguntas, para cada modo de busca."""
    if not perguntas:
        raise ValueError("Nenhuma pergunta para avaliar")
    resultado: dict[str, dict[str, float]] = {}
    for modo in modos:
        recalls: list[float] = []
        rrs: list[float] = []
        for p in perguntas:
            achados = acervo.buscar(p.pergunta, limite=K, modo=modo)
            ids = [f"{t.norma_urn}#{t.rotulo_chave}" for t in achados]
            recalls.append(recall_em_k(ids, set(p.alvos), K))
            rrs.append(rr(ids, set(p.alvos)))
        resultado[modo] = {
            f"recall@{K}": sum(recalls) / len(recalls),
            "MRR": sum(rrs) / len(rrs),
        }
    return resultado


def formatar_tabela(resultado: dict[str, dict[str, float]]) -> str:
    linhas = [f"| Modo | recall@{K} | MRR |", "|---|---|---|"]
    for modo, m in resultado.items():
        linhas.append(f"| {modo} | {m[f'recall@{K}']:.3f} | {m['MRR']:.3f} |")
    return "\n".join(linhas)
