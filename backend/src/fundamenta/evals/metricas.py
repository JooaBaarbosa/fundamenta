"""Métricas de recuperação: recall@k e rank recíproco."""

from collections.abc import Sequence


def recall_em_k(recuperados: Sequence[str], alvos: set[str], k: int) -> float:
    """Fração dos alvos presentes entre os `k` primeiros recuperados."""
    if not alvos:
        return 0.0
    return len(alvos & set(recuperados[:k])) / len(alvos)


def rr(recuperados: Sequence[str], alvos: set[str]) -> float:
    """Inverso da posição (a partir de 1) do primeiro alvo recuperado; 0 se nenhum."""
    for posicao, item in enumerate(recuperados, start=1):
        if item in alvos:
            return 1 / posicao
    return 0.0
