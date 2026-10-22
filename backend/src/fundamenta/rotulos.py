"""Normalização de rótulos de artigos e chaves canônicas."""

import re

# URN sintética da Constituição (o arquivo do acervo não tem cabeçalho YAML).
URN_CF = "urn:lex:br:federal:constituicao:1988-10-05;1988"

_PADRAO_ARTIGO = re.compile(
    r"^(?:art(?:igo)?s?\.?\s*)?(\d+)\s*(?:[º°ª]|o(?![a-z]))?\s*(?:-\s*([a-z]+))?\s*\.?$"
)


def normalizar_artigo(texto: str) -> str:
    """Converte "Art. 7º", "art 5o", "457-A" ou "7" na forma canônica "art. N[-x]"."""
    limpo = " ".join(texto.casefold().split())
    m = _PADRAO_ARTIGO.match(limpo)
    if m is None:
        return limpo
    numero, sufixo = m.group(1), m.group(2)
    return f"art. {numero}-{sufixo}" if sufixo else f"art. {numero}"


def chave_artigo(segmento: str | None, artigo: str) -> str:
    """Chave única do artigo dentro da norma ("adct:art. 10" para segmentos)."""
    return f"{segmento}:{artigo}" if segmento else artigo
