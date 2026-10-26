"""Leitura de um documento do acervo: cabeçalho YAML + corpo Markdown."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from fundamenta.rotulos import URN_CF

Esfera = Literal["federal", "estadual", "municipal", "jurisprudencia"]

_ESFERAS: dict[str, Esfera] = {
    "federal": "federal",
    "estaduais": "estadual",
    "municipais": "municipal",
    "jurisprudencia": "jurisprudencia",
}
_OBRIGATORIOS = ("titulo", "tipo", "fonte")
_CAMINHO_CF = "constituicao.md"
_FONTE_CF = re.compile(r"^>\s*Fonte:\s*\[[^\]]*\]\((?P<url>[^)\s]+)\)", re.MULTILINE)


class DocumentoInvalido(Exception):
    """Arquivo do acervo sem cabeçalho válido ou sem campos obrigatórios."""


@dataclass(frozen=True)
class NormaDoc:
    urn: str
    titulo: str
    tipo: str
    numero: str
    data: date | None
    ementa: str | None
    esfera: Esfera
    uf: str | None
    tribunal: str | None
    revogada: bool
    fonte_url: str
    caminho_arquivo: str
    corpo: str


def slug(texto: str) -> str:
    """Minúsculas, sem acentos, com hífens: "Tema de repercussão" -> "tema-de-repercussao"."""
    base = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def _separar_cabecalho(texto: str) -> tuple[str, str] | None:
    """Devolve (yaml, corpo) se o texto abre com um bloco `---`; senão None."""
    linhas = texto.split("\n")
    if linhas[0].strip() != "---":
        return None
    for i in range(1, len(linhas)):
        if linhas[i].strip() == "---":
            return "\n".join(linhas[1:i]), "\n".join(linhas[i + 1 :])
    raise DocumentoInvalido("cabeçalho YAML não foi fechado com '---'")


def _como_data(valor: Any) -> date | None:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str) and valor.strip():
        try:
            return date.fromisoformat(valor.strip())
        except ValueError:
            return None
    return None


def _como_texto(valor: Any) -> str | None:
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _constituicao(texto: str, caminho: str) -> NormaDoc:
    achado = _FONTE_CF.search(texto)
    primeira = texto.lstrip().split("\n", 1)[0].removeprefix("#").strip()
    return NormaDoc(
        urn=URN_CF,
        titulo=primeira or "Constituição da República Federativa do Brasil de 1988",
        tipo="Constituição",
        numero="1988",
        data=date(1988, 10, 5),
        ementa=None,
        esfera="federal",
        uf=None,
        tribunal=None,
        revogada=False,
        fonte_url=achado["url"] if achado else "",
        caminho_arquivo=caminho,
        corpo=texto,
    )


def ler_documento(caminho: Path, raiz: Path) -> NormaDoc:
    """Lê um arquivo do acervo e devolve a norma (ou decisão) com o corpo em Markdown."""
    relativo = caminho.relative_to(raiz).as_posix()
    texto = caminho.read_text(encoding="utf-8").lstrip("\ufeff").replace("\r\n", "\n")

    partes = _separar_cabecalho(texto)
    if partes is None:
        if relativo == _CAMINHO_CF:
            return _constituicao(texto, relativo)
        raise DocumentoInvalido(f"{relativo}: arquivo sem cabeçalho YAML")

    bruto, corpo = partes
    try:
        cab = yaml.safe_load(bruto)
    except yaml.YAMLError as erro:
        raise DocumentoInvalido(f"{relativo}: cabeçalho YAML inválido ({erro})") from erro
    if not isinstance(cab, dict):
        raise DocumentoInvalido(f"{relativo}: cabeçalho YAML não é um mapa")

    faltando = [c for c in _OBRIGATORIOS if _como_texto(cab.get(c)) is None]
    if faltando:
        raise DocumentoInvalido(f"{relativo}: campos obrigatórios ausentes: {', '.join(faltando)}")

    esfera = _ESFERAS.get(relativo.split("/", 1)[0])
    if esfera is None:
        raise DocumentoInvalido(f"{relativo}: esfera desconhecida na pasta de origem")

    titulo = str(cab["titulo"]).strip()
    tipo = str(cab["tipo"]).strip()
    numero = _como_texto(cab.get("numero")) or ""
    tribunal = _como_texto(cab.get("tribunal"))
    uf = _como_texto(cab.get("uf"))
    urn = _como_texto(cab.get("urn"))

    if esfera == "jurisprudencia":
        if tribunal is None or not numero:
            raise DocumentoInvalido(f"{relativo}: jurisprudência exige 'tribunal' e 'numero'")
        urn = f"jur:{tribunal.lower()}:{slug(tipo)}:{numero.lower()}"
    elif urn is None:
        urn = f"{esfera}:{relativo.removesuffix('.md')}"

    return NormaDoc(
        urn=urn,
        titulo=titulo,
        tipo=tipo,
        numero=numero,
        data=_como_data(cab.get("data")),
        ementa=_como_texto(cab.get("ementa")),
        esfera=esfera,
        uf=uf,
        tribunal=tribunal,
        revogada=cab.get("revogada") is True,
        fonte_url=str(cab["fonte"]).strip(),
        caminho_arquivo=relativo,
        corpo=corpo,
    )
