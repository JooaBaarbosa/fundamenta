"""Embeddings locais (modelo real e falso para testes), com uma tabela por modelo."""

import hashlib
import math
import re
import unicodedata
from collections.abc import Sequence
from typing import Literal, Protocol

from sqlalchemy import text
from sqlalchemy.orm import Session


class Embedder(Protocol):
    nome: str
    dim: int

    def passagens(self, textos: Sequence[str]) -> list[list[float]]: ...

    def consulta(self, texto: str) -> list[float]: ...


MODELOS: dict[str, tuple[str, int, str, str]] = {
    "e5-small": ("intfloat/multilingual-e5-small", 384, "query: ", "passage: "),
    "bge-m3": ("BAAI/bge-m3", 1024, "", ""),
}


class SentenceTransformerEmbedder:
    """Embedder real; o modelo só é baixado/carregado no primeiro uso."""

    def __init__(self, nome: Literal["e5-small", "bge-m3"]):
        self.nome = nome
        self._repo, self.dim, self._prefixo_consulta, self._prefixo_passagem = MODELOS[nome]
        self._modelo = None

    def _carregar(self):
        if self._modelo is None:
            from sentence_transformers import SentenceTransformer

            self._modelo = SentenceTransformer(self._repo)
        return self._modelo

    def _codificar(self, textos: list[str]) -> list[list[float]]:
        vetores = self._carregar().encode(textos, normalize_embeddings=True)
        return [[float(x) for x in v] for v in vetores]

    def passagens(self, textos: Sequence[str]) -> list[list[float]]:
        return self._codificar([self._prefixo_passagem + t for t in textos])

    def consulta(self, texto: str) -> list[float]:
        return self._codificar([self._prefixo_consulta + texto])[0]


def _tokens(texto: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.findall(r"\w+", sem_acento)


class FakeEmbedder:
    """Hashing de tokens em `dim` posições, normalizado; palavras em comum aproximam textos."""

    nome = "fake"

    def __init__(self, dim: int = 64):
        self.dim = dim

    def _vetor(self, texto: str) -> list[float]:
        v = [0.0] * self.dim
        for token in _tokens(texto):
            indice = int.from_bytes(hashlib.sha256(token.encode()).digest()[:8]) % self.dim
            v[indice] += 1.0
        norma = math.sqrt(sum(x * x for x in v))
        return [x / norma for x in v] if norma else v

    def passagens(self, textos: Sequence[str]) -> list[list[float]]:
        return [self._vetor(t) for t in textos]

    def consulta(self, texto: str) -> list[float]:
        return self._vetor(texto)


def obter_embedder(nome: str) -> Embedder:
    if nome == "fake":
        return FakeEmbedder()
    if nome == "e5-small" or nome == "bge-m3":
        return SentenceTransformerEmbedder(nome)
    raise ValueError(f"Embedder desconhecido: {nome!r}")


def tabela_embedding(embedder: Embedder) -> str:
    sufixo = embedder.nome.lower().replace("-", "_")
    if not re.fullmatch(r"[a-z0-9_]+", sufixo):
        raise ValueError(f"Nome de embedder inválido: {embedder.nome!r}")
    return f"acervo.emb_{sufixo}"


def garantir_tabela_embedding(sessao: Session, embedder: Embedder) -> str:
    """Cria (se não existir) a tabela de vetores do modelo e seu índice HNSW cosseno."""
    tabela = tabela_embedding(embedder)
    dim = int(embedder.dim)
    sessao.execute(
        text(
            f"CREATE TABLE IF NOT EXISTS {tabela} ("
            "trecho_id bigint PRIMARY KEY REFERENCES acervo.trechos(id) ON DELETE CASCADE, "
            f"vetor vector({dim}))"
        )
    )
    indice = tabela.split(".")[1] + "_vetor_idx"
    sessao.execute(
        text(
            f"CREATE INDEX IF NOT EXISTS {indice} ON {tabela} USING hnsw (vetor vector_cosine_ops)"
        )
    )
    return tabela
