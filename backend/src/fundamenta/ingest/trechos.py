"""Divisão do corpo de uma norma em trechos citáveis (um por artigo)."""

import hashlib
import re
from dataclasses import dataclass

from fundamenta.ingest.documento import NormaDoc
from fundamenta.rotulos import chave_artigo, normalizar_artigo

# Início de artigo: só no começo da linha, com negrito opcional ("**Art. 1º**", "**Art**. 1º",
# "**Art. 1º.**", "Art.2º", "Art 1.636.", "Art. 59-A.").
# Linhas citadas ("“Art. 2º", '"Art. 4º-A') e "Arts. 22 a 24." não casam.
_INICIO_ARTIGO = re.compile(
    r"^\*{0,2}Art(?:\*\*)?(?:\.\s*|\s+)(?:\*\*\s*)?"
    r"(?P<num>\d{1,3}(?:\.\d{3})+|\d+)(?!\d)\s*(?:[º°ª]|o(?![a-zà-ú]))?"
    r"(?:\s*-\s*(?P<suf>[A-Za-z]{1,3})(?![A-Za-zà-ú]))?"
)
_CABECALHO_MD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_NIVEIS_HIERARQUIA = ("PARTE", "LIVRO", "TÍTULO", "CAPÍTULO", "SEÇÃO", "SUBSEÇÃO")
_LINHA_HIERARQUIA = re.compile(
    r"^\**\s*(?i:(?P<nivel>PARTE|LIVRO|TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO))\s+"
    r"(?:[IVXLCDM]+(?:-[A-Z])?|(?i:ÚNIC[OA]|PRELIMINAR|GERAL|ESPECIAL))\b"
)
_PARAGRAFO = re.compile(r"^\**\s*(?:§|Parágrafo único)")
_REVOGADO = re.compile(r"[*_\s]*\(\s*Revogad[oa]\b[^()]*\)[\s.;*_]*")
_NOTA = re.compile(r"[*_\s]*\([^\n]*\)[\s.;*_]*")
_ARTIGOS_AGRUPADOS = re.compile(r"\**Arts\.?\s+\d")
_ADCT = "DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS"
_ASPAS = ("“", '"', "'", "‘")


@dataclass(frozen=True)
class TrechoDoc:
    rotulo: str
    rotulo_chave: str
    parte: int
    ordem: int
    caminho: str
    texto: str
    revogado: bool

    @property
    def hash(self) -> str:
        return hashlib.sha256(f"{self.caminho}\n{self.texto}".encode()).hexdigest()


@dataclass
class _Artigo:
    chave: str
    segmento: int
    pilha: tuple[str, ...]
    linhas: list[str]


@dataclass
class _Segmento:
    adct: bool
    artigos: int = 0


def dividir_em_trechos(
    doc: NormaDoc, nome_curto: str | None = None, max_tokens: int = 1500
) -> list[TrechoDoc]:
    """Divide a norma em trechos por artigo (jurisprudência vira um trecho só)."""
    if doc.esfera == "jurisprudencia":
        texto = re.sub(r"^\s*# [^\n]*", "", doc.corpo, count=1).strip()
        return [TrechoDoc(doc.titulo, "integral", 0, 0, doc.titulo, texto, False)]

    preambulo, artigos, segmentos = _analisar(doc.corpo)
    nomes = _nomear_segmentos(segmentos)
    raiz = nome_curto or doc.titulo
    trechos: list[TrechoDoc] = []

    texto_preambulo = "\n".join(preambulo).strip()
    if texto_preambulo:
        caminho = f"{raiz} › Preâmbulo"
        trechos.append(TrechoDoc("Preâmbulo", "preambulo", 0, 0, caminho, texto_preambulo, False))

    for artigo in artigos:
        segmento = nomes[artigo.segmento]
        rotulo = _prefixo(segmento) + "Art. " + artigo.chave.removeprefix("art. ").upper()
        chave = chave_artigo(segmento, artigo.chave)
        revogado = _revogado(artigo.linhas)
        partes = _partes(artigo.linhas, max_tokens)
        for parte, texto in enumerate(partes):
            exibido = f"{rotulo} (parte {parte + 1})" if len(partes) > 1 else rotulo
            caminho = " › ".join([raiz, *artigo.pilha, exibido])
            trechos.append(TrechoDoc(exibido, chave, parte, len(trechos), caminho, texto, revogado))
    return trechos


def _analisar(corpo: str) -> tuple[list[str], list[_Artigo], list[_Segmento]]:
    """1ª passada: separa preâmbulo e artigos, acompanhando hierarquia e segmentos."""
    linhas = corpo.split("\n")
    markdown = any(
        (m := _CABECALHO_MD.match(linha)) is not None and len(m[1]) >= 2 for linha in linhas
    )
    pilha: dict[int, str] = {}
    preambulo: list[str] = []
    artigos: list[_Artigo] = []
    segmentos: list[_Segmento] = []
    ultimo_cabecalho = ""
    # Artigo que já citou texto entre aspas (lei que altera outra): cabeçalhos seguintes
    # pertencem ao texto citado, não à hierarquia desta norma, até o próximo artigo próprio.
    citando = False

    for linha in linhas:
        cabecalho = None if citando else _cabecalho(linha, markdown)
        if cabecalho is not None:
            nivel, titulo = cabecalho
            for n in [n for n in pilha if n >= nivel]:
                del pilha[n]
            if nivel >= 2:
                pilha[nivel] = titulo
            ultimo_cabecalho = titulo
            continue

        m = _INICIO_ARTIGO.match(linha.lstrip())
        if m is None:
            if _em_maiusculas(linha):
                ultimo_cabecalho = linha
            if artigos:
                artigos[-1].linhas.append(linha)
                citando = citando or linha.lstrip(" *").startswith(_ASPAS)
            else:
                preambulo.append(linha)
            continue

        citando = False

        numero = m["num"].replace(".", "")
        if not segmentos or (numero == "1" and m["suf"] is None):
            segmentos.append(_Segmento(adct=_ADCT in ultimo_cabecalho.upper()))
        segmentos[-1].artigos += 1
        sufixo = f"-{m['suf']}" if m["suf"] else ""
        chave = normalizar_artigo(f"{numero}{sufixo}")
        pilha_atual = tuple(pilha[n] for n in sorted(pilha))
        artigos.append(_Artigo(chave, len(segmentos) - 1, pilha_atual, [linha]))
    return preambulo, artigos, segmentos


def _cabecalho(linha: str, markdown: bool) -> tuple[int, str] | None:
    """(nível, texto) se a linha é cabeçalho; nível 1 é o H1 (zera a hierarquia)."""
    m = _CABECALHO_MD.match(linha)
    if m is not None:
        return len(m[1]), m[2].replace("**", "").strip()
    if not markdown:
        h = _LINHA_HIERARQUIA.match(linha)
        if h is not None:
            return 2 + _NIVEIS_HIERARQUIA.index(h["nivel"].upper()), linha.replace("*", "").strip()
    return None


def _em_maiusculas(linha: str) -> bool:
    texto = linha.replace("*", "").strip()
    return any(c.isalpha() for c in texto) and texto == texto.upper()


def _nomear_segmentos(segmentos: list[_Segmento]) -> list[str | None]:
    """2ª passada: o maior segmento é o principal; os demais ganham prefixo."""
    candidatos = [i for i, s in enumerate(segmentos) if not s.adct] or list(range(len(segmentos)))
    principal = max(candidatos, key=lambda i: segmentos[i].artigos, default=0)
    nomes: list[str | None] = []
    preliminares = anexos = 0
    for i, segmento in enumerate(segmentos):
        if i == principal:
            nomes.append(None)
        elif segmento.adct:
            nomes.append("adct")
        elif i < principal:
            preliminares += 1
            nomes.append("preliminar" if preliminares == 1 else f"preliminar-{preliminares}")
        else:
            anexos += 1
            nomes.append(f"anexo-{anexos}")
    return nomes


def _prefixo(segmento: str | None) -> str:
    if segmento is None:
        return ""
    if segmento == "adct":
        return "ADCT, "
    return segmento.replace("-", " ").capitalize() + ", "


def _revogado(linhas: list[str]) -> bool:
    m = _INICIO_ARTIGO.match(linhas[0].lstrip())
    assert m is not None
    corpo = [linhas[0].lstrip()[m.end() :].lstrip("*. "), *linhas[1:]]
    conteudo = [linha.strip() for linha in corpo if linha.strip()]
    # Linhas seguintes que são só nota entre parênteses ou "Arts. 22 a 24. …" não contam.
    return (
        bool(conteudo)
        and _REVOGADO.fullmatch(conteudo[0]) is not None
        and all(_NOTA.fullmatch(linha) or _ARTIGOS_AGRUPADOS.match(linha) for linha in conteudo[1:])
    )


def _partes(linhas: list[str], max_tokens: int) -> list[str]:
    """Quebra artigo longo em limites de parágrafo; cada parte repete o caput."""
    texto = "\n".join(linhas).strip()
    if len(texto) // 4 <= max_tokens:
        return [texto]
    blocos: list[list[str]] = [[]]
    for linha in linhas:
        if _PARAGRAFO.match(linha):
            blocos.append([])
        blocos[-1].append(linha)
    if len(blocos) == 1:
        return [texto]
    textos = ["\n".join(b).strip() for b in blocos]
    caput = textos[0].split("\n", 1)[0]
    partes = [textos[0]]
    for bloco in textos[1:]:
        candidato = f"{partes[-1]}\n\n{bloco}"
        if len(candidato) // 4 <= max_tokens:
            partes[-1] = candidato
        else:
            partes.append(f"{caput}\n\n{bloco}")
    return partes
