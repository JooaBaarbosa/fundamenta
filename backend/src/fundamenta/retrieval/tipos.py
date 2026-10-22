"""Tipos da recuperação."""

from dataclasses import dataclass
from typing import Literal

TipoFonte = Literal["legislacao", "jurisprudencia"]


@dataclass(frozen=True)
class TrechoRecuperado:
    """Trecho do acervo; em artigos em partes, `texto` junta todas e `id` é o da parte 0."""

    id: int
    norma_urn: str
    titulo_norma: str
    rotulo: str
    rotulo_chave: str
    caminho: str
    texto: str
    revogado: bool
    fonte_url: str
    tipo_fonte: TipoFonte
    tribunal: str | None
