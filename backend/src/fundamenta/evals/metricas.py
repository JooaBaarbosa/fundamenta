"""Métricas de avaliação: recall@k, rank recíproco e as da avaliação de ponta a ponta."""

import unicodedata
from collections.abc import Collection, Sequence

FRASE_SEM_BASE = "não encontrei no acervo"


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


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acentos e com espaços colapsados."""
    base = unicodedata.normalize("NFKD", texto.casefold())
    sem_acento = "".join(c for c in base if not unicodedata.combining(c))
    return " ".join(sem_acento.split())


def diz_sem_base(resposta: str) -> bool:
    """A resposta contém "não encontrei no acervo" (sem diferenciar caixa nem acentos)."""
    return _normalizar(FRASE_SEM_BASE) in _normalizar(resposta)


def acerto_fora_do_acervo(resposta: str, fora_do_acervo: bool) -> bool:
    """Acerta quando a resposta diz "não encontrei no acervo" se, e somente se, o item é fora."""
    return diz_sem_base(resposta) == fora_do_acervo


def fracao_esperadas_citadas(esperadas: Collection[str], citadas: Collection[str]) -> float:
    """Fração das citações esperadas ("urn#chave") cujo trecho a resposta citou."""
    if not esperadas:
        return 0.0
    return len(set(esperadas) & set(citadas)) / len(set(esperadas))
