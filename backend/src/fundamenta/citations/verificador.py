"""Verificador determinístico de citações: rotula cada citação com um selo."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from fundamenta.apelidos import RefNorma
from fundamenta.citations.extrator import CitacaoTexto, RefLei, extrair_citacoes
from fundamenta.retrieval.tipos import TrechoRecuperado
from fundamenta.rotulos import chave_artigo

Selo = Literal["verificada", "revogada", "fora_do_acervo", "nao_fundamentada"]
Origem = Literal["id", "texto"]

# selo, nome no singular e no plural (para o resumo por extenso)
_NOMES: tuple[tuple[Selo, str, str], ...] = (
    ("verificada", "verificada", "verificadas"),
    ("revogada", "revogada", "revogadas"),
    ("fora_do_acervo", "fora do acervo", "fora do acervo"),
    ("nao_fundamentada", "não fundamentada", "não fundamentadas"),
)
_ID = re.compile(r"\[T(\d+)\]|\"T(\d+)\"")


class ResolvedorAcervo(Protocol):
    def existe_norma(self, urn: str) -> bool: ...

    def revogada(self, urn: str) -> bool: ...

    def urn_por_numero(self, ref: RefLei) -> str | None: ...

    def buscar_por_chave(self, urn: str, rotulo_chave: str) -> TrechoRecuperado | None: ...

    def trecho(self, id: int) -> TrechoRecuperado | None: ...


@dataclass(frozen=True)
class CitacaoVerificada:
    rotulo: str
    selo: Selo
    trecho_id: int | None
    origem: Origem


@dataclass
class RelatorioCitacoes:
    citacoes: list[CitacaoVerificada] = field(default_factory=list)

    @property
    def contagem(self) -> dict[Selo, int]:
        return {selo: sum(c.selo == selo for c in self.citacoes) for selo, _, _ in _NOMES}

    def resumo(self) -> str:
        """Ex.: "2 citações · 1 verificada · 1 revogada" (só os selos presentes)."""
        total = len(self.citacoes)
        partes = [f"{total} citação" if total == 1 else f"{total} citações"]
        contagem = self.contagem
        for selo, singular, plural in _NOMES:
            if n := contagem[selo]:
                partes.append(f"{n} {singular if n == 1 else plural}")
        return " · ".join(partes)


def ids_citados(texto: str) -> list[int]:
    """Ids `[T123]` e `"T123"` na ordem de aparição, sem repetição."""
    vistos: dict[int, None] = {}
    for m in _ID.finditer(texto):
        vistos.setdefault(int(m.group(1) or m.group(2)), None)
    return list(vistos)


def _por_id(id: int, ids_recuperados: set[int], resolvedor: ResolvedorAcervo) -> CitacaoVerificada:
    t = resolvedor.trecho(id)
    if id not in ids_recuperados:
        selo: Selo = "nao_fundamentada"
    else:
        selo = "revogada" if t is not None and t.revogado else "verificada"
    rotulo = f"{t.titulo_norma}, {t.rotulo}" if t is not None else f"T{id}"
    return CitacaoVerificada(rotulo, selo, id, "id")


def _urn(c: CitacaoTexto, resolvedor: ResolvedorAcervo) -> str | None:
    if c.juris is not None:
        return f"jur:{c.juris.tribunal.lower()}:{c.juris.tipo_slug}:{c.juris.numero}"
    if isinstance(c.norma, RefNorma):
        return c.norma.urn
    if isinstance(c.norma, RefLei):
        return resolvedor.urn_por_numero(c.norma)
    return None


def _por_texto(
    c: CitacaoTexto, ids_recuperados: set[int], resolvedor: ResolvedorAcervo
) -> tuple[tuple[object, ...], CitacaoVerificada] | None:
    """Devolve (chave de deduplicação, citação) ou `None` se não há norma/jurisprudência."""
    if c.norma is None and c.juris is None:
        return None
    urn = _urn(c, resolvedor)
    if urn is None or not resolvedor.existe_norma(urn):
        return ("fora", c.texto), CitacaoVerificada(c.texto, "fora_do_acervo", None, "texto")
    if c.juris is not None:
        chave = "integral"
    elif c.artigo is None:
        selo: Selo = "revogada" if resolvedor.revogada(urn) else "verificada"
        return ("norma", urn), CitacaoVerificada(c.texto, selo, None, "texto")
    elif isinstance(c.norma, RefNorma):
        chave = chave_artigo(c.norma.segmento, c.artigo)
    else:
        chave = c.artigo
    trecho = resolvedor.buscar_por_chave(urn, chave)
    if trecho is None:
        return ("art", urn, chave), CitacaoVerificada(c.texto, "nao_fundamentada", None, "texto")
    if trecho.revogado:
        selo = "revogada"
    else:
        selo = "verificada" if trecho.id in ids_recuperados else "nao_fundamentada"
    return ("trecho", trecho.id), CitacaoVerificada(c.texto, selo, trecho.id, "texto")


def verificar(
    textos: Sequence[str],
    ids_recuperados: set[int],
    resolvedor: ResolvedorAcervo,
    apelidos: Mapping[str, RefNorma],
) -> RelatorioCitacoes:
    """Rotula as citações por id e por texto; deduplica mantendo a origem `id` quando há as duas."""
    unicas: dict[tuple[object, ...], CitacaoVerificada] = {}
    for texto in textos:
        for id in ids_citados(texto):
            unicas[("trecho", id)] = _por_id(id, ids_recuperados, resolvedor)
        for c in extrair_citacoes(texto, apelidos):
            achado = _por_texto(c, ids_recuperados, resolvedor)
            if achado is not None:
                chave, citacao = achado
                unicas.setdefault(chave, citacao)
    return RelatorioCitacoes(list(unicas.values()))
