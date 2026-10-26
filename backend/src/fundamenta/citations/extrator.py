"""Extrator de citações jurídicas em texto livre (puro, sem banco).

Reconhece artigos ("art. 7º, XXIX, da CF/88"), leis ("Lei nº 13.467, de 2017") e
jurisprudência (súmulas, temas, OJs). Os ids `[T123]` não são tratados aqui.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from fundamenta.apelidos import RefNorma, normalizar_nome
from fundamenta.rotulos import normalizar_artigo

TipoLei = Literal["lei", "lei complementar", "decreto-lei", "decreto"]


@dataclass(frozen=True)
class RefLei:
    tipo: TipoLei
    numero: str  # sem pontos
    ano: int | None


@dataclass(frozen=True)
class RefJuris:
    """`numero` em minúsculas, igual ao campo `numero` do arquivo (URN `jur:...`)."""

    tribunal: str
    tipo_slug: str
    numero: str


@dataclass(frozen=True)
class CitacaoTexto:
    texto: str
    inicio: int
    fim: int
    norma: RefNorma | RefLei | None
    artigo: str | None
    juris: RefJuris | None


# --- padrões (aplicados ao texto sem acentos, com o mesmo comprimento do original) ---

_NUM = r"\d{1,3}(?:\.\d{3})+|\d+"
_ORD = r"(?:[º°ª]|o(?!\w))?"
_SUF = r"(?:-(?P<suf>[a-z])\b)?"
_NR = r"(?:n[º°o]?\.?\s*)?"

_ARTIGO = re.compile(
    rf"(?<!\w)(?P<kw>art(?:igo)?s?)\.?\s*(?P<num>{_NUM}){_ORD}{_SUF}", re.IGNORECASE
)
_ARTIGO_CONT = re.compile(rf"\s*(?:,|e|ou)\s*(?P<num>{_NUM}){_ORD}{_SUF}(?![\w§])", re.IGNORECASE)

_ROMANO = r"(?-i:[IVXLCDM]+)\b"
_LETRA = r"(?-i:[a-z])\b\)?"
_TOKEN = (
    r"(?:§§?\s*\d+[º°ª]?(?:-[a-z]\b)?(?:\s*(?:,|e)\s*\d+[º°ª]?)*"
    r"|(?:§|paragrafo|par\.)\s*unico"
    r"|caput"
    rf"|(?:incisos?|inc\.)\s*(?:{_ROMANO}|\d+)"
    rf"|(?:alineas?|al\.)\s*{_LETRA}"
    rf"|{_ROMANO}"
    rf"|{_LETRA})"
)
# Incisos, parágrafos e alíneas entre o artigo e a norma, mais o conector "da/do/na...".
_PREFIXO = re.compile(
    rf"(?:\s*(?:,|;|e)?\s*{_TOKEN})*\s*,?\s*(?:d[aoe]s?|n[ao]s?)\s+", re.IGNORECASE
)

_LEI = re.compile(
    r"(?<!\w)(?P<tipo>lei\s+complementar|lei\s+compl\.?|lc|decreto[-\s]?lei|dec\.?-lei|decreto|lei)"
    rf"\s*{_NR}(?P<num>\d{{1,3}}(?:\.\d{{3}})+|\d{{3,}}|\d{{2}}(?=/\d))"
    r"(?:\s*/\s*(?P<ano1>\d{4}|\d{2})(?!\d)"
    r"|\s*,?\s*de\s+(?:\d{1,2}[º°]?\s+de\s+[a-z]+\s+de\s+)?(?P<ano2>\d{4}))?",
    re.IGNORECASE,
)

_TRIBUNAIS = {
    "stf": "STF",
    "stj": "STJ",
    "tst": "TST",
    "tse": "TSE",
    "tnu": "TNU",
    "stm": "STM",
    "supremo tribunal federal": "STF",
    "superior tribunal de justica": "STJ",
    "tribunal superior do trabalho": "TST",
}
_TRIB = (
    r"(?:(?:[ce]\.|colendo|egregio|excelso)\s*)?"
    r"(?P<trib>stf|stj|tst|tse|tnu|stm|supremo\s+tribunal\s+federal"
    r"|superior\s+tribunal\s+de\s+justica|tribunal\s+superior\s+do\s+trabalho)\b"
)
_DE = r"(?:\s*,\s*|\s*)(?:d[oa]s?\s+|/\s*)?"
_IT = r"(?:(?-i:[IVX]+)|\d+)"
_ITENS = rf"(?:\s*,?\s*(?:itens|item|incisos?)\s*{_IT}(?:\s*(?:,|e)\s*{_IT})*)?"

_SUMULA = re.compile(
    rf"(?<!\w)(?:sumulas?|sum\.)\s*{_NR}(?P<num>\d+){_ITENS}{_DE}{_TRIB}", re.IGNORECASE
)
_SUMULA_VINCULANTE = re.compile(
    rf"(?<!\w)(?:sumulas?\s+vinculantes?|sum\.\s*vinc\.|(?-i:SV))\s*{_NR}(?P<num>\d+)(?!\d)"
    r"(?:\s*d[oa]\s+(?:stf|supremo\s+tribunal\s+federal)\b)?",
    re.IGNORECASE,
)
_TEMA = re.compile(
    rf"(?<!\w)tema\s+(?P<rep>repetitivo\s+)?{_NR}(?P<num>{_NUM})(?!\d)"
    r"(?P<rg>\s+d[ae]\s+repercussao\s+geral)?"
    rf"(?:{_DE}{_TRIB})?",
    re.IGNORECASE,
)
_ORGAO = r"(?:sb?di\s?-?\s?(?P<di>1|2|ii|i)(?!\w)|(?P<sdc>sdc)\b)"
_OJ = re.compile(
    r"(?<!\w)(?:oj|o\.j\.|orientacao\s+jurisprudencial)\s*"
    rf"{_NR}(?P<t1>transitoria\s+)?(?P<num>\d+)\b{_DE}(?:[ce]\.\s*)?{_ORGAO}"
    r"(?P<t2>\s*-?\s*transitoria\b)?(?:\s*,?\s*d[oa]\s+tst\b)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _Padroes:
    apelidos: Mapping[str, RefNorma]  # referência forte: mantém válido o id() usado no cache
    regex: re.Pattern[str]


_CACHE: dict[int, _Padroes] = {}
_CACHE_MAX = 8


def _padroes(apelidos: Mapping[str, RefNorma]) -> _Padroes:
    """Compila uma única vez, por mapeamento, a alternância de apelidos (mais longos primeiro)."""
    em_cache = _CACHE.get(id(apelidos))
    if em_cache is not None and em_cache.apelidos is apelidos:
        return em_cache
    chaves = sorted((c for c in apelidos if c), key=len, reverse=True)
    alternancia = "|".join(r"\s+".join(re.escape(p) for p in c.split()) for c in chaves)
    regex = re.compile(rf"(?<!\w)(?:{alternancia})(?!\w)" if alternancia else r"(?!)", re.I)
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    novo = _Padroes(apelidos, regex)
    _CACHE[id(apelidos)] = novo
    return novo


def _sem_acentos(texto: str) -> str:
    """Remove acentos preservando o comprimento (e, portanto, as posições)."""
    if texto.isascii():
        return texto
    saida: list[str] = []
    for c in texto:
        d = unicodedata.normalize("NFD", c)
        if len(d) > 1 and all(unicodedata.combining(x) for x in d[1:]):
            saida.append(d[0])
        else:
            saida.append(c)
    return "".join(saida)


def _ref_lei(m: re.Match[str]) -> RefLei:
    bruto = re.sub(r"[\s.-]+", " ", m.group("tipo").lower())
    tipo: TipoLei
    if bruto.startswith(("lei c", "lc")):
        tipo = "lei complementar"
    elif bruto.startswith(("decreto lei", "dec lei")):
        tipo = "decreto-lei"
    elif bruto.startswith("decreto"):
        tipo = "decreto"
    else:
        tipo = "lei"
    ano_txt = m.group("ano1") or m.group("ano2")
    ano: int | None = None
    if ano_txt:
        ano = int(ano_txt)
        if len(ano_txt) == 2:
            ano += 1900 if ano > 30 else 2000
    return RefLei(tipo, m.group("num").replace(".", ""), ano)


def _norma_alias(m: re.Match[str], apelidos: Mapping[str, RefNorma]) -> RefNorma | None:
    texto = m.group(0)
    chave = normalizar_nome(texto)
    # Siglas curtas ("CP", "CC", "LIA") só valem em maiúsculas: evita "lia", "cf." etc.
    if len(chave) <= 5 and " " not in chave and texto != texto.upper():
        return None
    return apelidos.get(chave)


def _norma_em(f: str, pos: int, pad: _Padroes) -> tuple[RefNorma | RefLei, int] | None:
    """Norma que começa exatamente em `pos` (lei genérica tem prioridade sobre apelido)."""
    m = _LEI.match(f, pos)
    if m:
        return _ref_lei(m), m.end()
    a = pad.regex.match(f, pos)
    if a:
        ref = _norma_alias(a, pad.apelidos)
        if ref is not None:
            return ref, a.end()
    return None


def _tribunal(m: re.Match[str]) -> str | None:
    trib = m.group("trib")
    return _TRIBUNAIS[re.sub(r"\s+", " ", trib.lower())] if trib else None


def _juris(m: re.Match[str], tipo: str) -> RefJuris | None:
    num = m.group("num").replace(".", "")
    if tipo == "sumula":
        trib = _tribunal(m)
        return RefJuris(trib, "sumula", num) if trib else None
    if tipo == "sv":
        return RefJuris("STF", "sumula-vinculante", num)
    if tipo == "tema":
        trib = _tribunal(m) or ("STJ" if m.group("rep") else "STF" if m.group("rg") else None)
        if trib == "STF":
            return RefJuris("STF", "tema-de-repercussao-geral", num)
        if trib == "STJ":
            return RefJuris("STJ", "tema-repetitivo", num)
        return None
    # OJ: o campo `numero` dos arquivos é "SDI1-191", "SDI1T-5", "SDI2-3", "SDC-13".
    if m.group("sdc"):
        orgao = "sdc"
    else:
        digito = {"i": "1", "ii": "2"}.get(m.group("di").lower(), m.group("di"))
        orgao = f"sdi{digito}"
        if m.group("t1") or m.group("t2"):
            orgao += "t"
    return RefJuris("TST", "orientacao-jurisprudencial", f"{orgao}-{num}")


_QUEBRA_PARAGRAFO = re.compile(r"\n[^\S\n]*\n")
_UNIDADE = re.compile(
    r"\s*(?:dias?|mes(?:es)?|anos?|semanas?|horas?|minutos?|reais|real|%|por\s+cento"
    r"|vezes|euros?|dolares?)\b|\s*%",
    re.IGNORECASE,
)


def _artigo_plausivel(m: re.Match[str], f: str, fim: int) -> bool:
    """ "artigo N" por extenso, sem norma logo depois, exige marcador de artigo.

    Marcador: ordinal ou sufixo ("5º", "391-A") ou pontuação logo após o número.
    Número seguido de unidade ("15 dias", "20 reais") nunca é artigo.
    """
    if _UNIDADE.match(f, fim):
        return False
    return m.end() > m.end("num") or f[fim : fim + 1] in (",", ".", ";")


def _artigo(num: str, suf: str | None) -> str:
    return normalizar_artigo(f"art. {num.replace('.', '')}" + (f"-{suf}" if suf else ""))


def extrair_citacoes(texto: str, apelidos: Mapping[str, RefNorma]) -> list[CitacaoTexto]:
    """Extrai citações em ordem de aparição.

    Artigo sem norma explícita herda a última norma citada antes dele no texto
    (ou `None` se não houver). Incisos, parágrafos e alíneas são descartados.
    """
    pad = _padroes(apelidos)
    f = _sem_acentos(texto)

    # (início, prioridade, tipo, match); no mesmo início vence a prioridade menor.
    eventos: list[tuple[int, int, str, re.Match[str]]] = []
    for prio, tipo, rx in (
        (0, "artigo", _ARTIGO),
        (0, "sv", _SUMULA_VINCULANTE),
        (0, "sumula", _SUMULA),
        (0, "tema", _TEMA),
        (0, "oj", _OJ),
        (1, "lei", _LEI),
        (2, "alias", pad.regex),
    ):
        eventos.extend((m.start(), prio, tipo, m) for m in rx.finditer(f))
    eventos.sort(key=lambda e: (e[0], e[1]))

    saida: list[CitacaoTexto] = []
    ultima: RefNorma | RefLei | None = None
    ultima_fim = 0
    cursor = 0

    def emitir(
        ini: int,
        fim: int,
        norma: RefNorma | RefLei | None,
        artigo: str | None,
        juris: RefJuris | None,
    ) -> None:
        saida.append(CitacaoTexto(texto[ini:fim], ini, fim, norma, artigo, juris))

    for inicio, _, tipo, m in eventos:
        if inicio < cursor:
            continue
        if ultima is not None and _QUEBRA_PARAGRAFO.search(f, ultima_fim, inicio):
            ultima = None  # a herança não atravessa parágrafos
        if tipo == "artigo":
            artigos = [_artigo(m.group("num"), m.group("suf"))]
            fim = m.end()
            if m.group("kw").lower().endswith("s"):  # "arts. 5º e 7º"
                while (c := _ARTIGO_CONT.match(f, fim)) is not None:
                    artigos.append(_artigo(c.group("num"), c.group("suf")))
                    fim = c.end()
            norma = ultima
            pre = _PREFIXO.match(f, fim)
            achada = _norma_em(f, pre.end(), pad) if pre is not None else None
            if achada is not None:
                norma, fim = achada
                ultima, ultima_fim = norma, fim
            elif m.group("kw").lower().startswith("artigo") and not _artigo_plausivel(m, f, fim):
                continue
            for artigo in artigos:
                emitir(inicio, fim, norma, artigo, None)
            cursor = fim
        elif tipo in ("lei", "alias"):
            ref = _ref_lei(m) if tipo == "lei" else _norma_alias(m, pad.apelidos)
            if ref is None:
                continue
            ultima, ultima_fim = ref, m.end()
            emitir(inicio, m.end(), ref, None, None)
            cursor = m.end()
        else:
            juris = _juris(m, tipo)
            if juris is None:
                continue
            emitir(inicio, m.end(), None, None, juris)
            cursor = m.end()
    return saida
