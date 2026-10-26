"""Tabela de apelidos de normas (CPC, CLT, "Código Civil"...) -> URN."""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import yaml


@dataclass(frozen=True)
class RefNorma:
    urn: str
    segmento: str | None
    nome: str


def normalizar_nome(texto: str) -> str:
    """Casefold, sem acentos, espaços colapsados e sem pontuação final."""
    decomposto = unicodedata.normalize("NFD", texto.casefold())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    colapsado = re.sub(r"\s+", " ", sem_acento).strip()
    return colapsado.rstrip(".,;:").strip()


def carregar_apelidos(caminho: Path | None = None) -> dict[str, RefNorma]:
    """Carrega o YAML de apelidos (padrão: o arquivo empacotado em `fundamenta.data`)."""
    if caminho is None:
        bruto = (resources.files("fundamenta.data") / "apelidos.yaml").read_text(encoding="utf-8")
    else:
        bruto = caminho.read_text(encoding="utf-8")
    resultado: dict[str, RefNorma] = {}
    for item in yaml.safe_load(bruto):
        ref = RefNorma(urn=item["urn"], segmento=item.get("segmento"), nome=item["nome"])
        for apelido in item["apelidos"]:
            chave = normalizar_nome(apelido)
            if chave in resultado and resultado[chave] != ref:
                raise ValueError(f"Apelido duplicado e ambíguo: {apelido!r}")
            resultado[chave] = ref
    return resultado


def nome_curto(urn: str, apelidos: Mapping[str, RefNorma]) -> str | None:
    """Nome curto da norma: da primeira RefNorma com essa URN e sem segmento."""
    for ref in apelidos.values():
        if ref.urn == urn and ref.segmento is None:
            return ref.nome
    return None
