"""Busca híbrida (vetorial + textual, fundida por RRF) e leitura de artigos."""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Literal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from fundamenta.apelidos import RefNorma, normalizar_nome
from fundamenta.citations.extrator import RefLei, extrair_citacoes
from fundamenta.embeddings import Embedder, tabela_embedding
from fundamenta.models import Norma, Trecho
from fundamenta.retrieval.tipos import TipoFonte, TrechoRecuperado
from fundamenta.rotulos import chave_artigo, normalizar_artigo

Modo = Literal["hibrida", "vetorial", "textual"]

_CANDIDATOS = 50
_SLUG_LEI = {
    "lei": "lei",
    "lei complementar": "lei.complementar",
    "decreto-lei": "decreto.lei",
    "decreto": "decreto",
}
_SUFIXO_PARTE = re.compile(r" \(parte \d+\)$")


def fundir_rrf(listas: Sequence[Sequence[int]], k: int = 60, limite: int = 8) -> list[int]:
    """Reciprocal Rank Fusion; empates mantêm a ordem de primeira aparição."""
    pontos: dict[int, float] = defaultdict(float)
    for lista in listas:
        for posicao, item in enumerate(lista):
            pontos[item] += 1.0 / (k + posicao + 1)
    # dict preserva a ordem de inserção e sorted é estável
    return sorted(pontos, key=lambda i: -pontos[i])[:limite]


class Acervo:
    def __init__(self, sessao: Session, embedder: Embedder, apelidos: Mapping[str, RefNorma]):
        self._s = sessao
        self._embedder = embedder
        self._apelidos = apelidos

    # --- busca ---

    def buscar(
        self,
        consulta: str,
        *,
        tipo_fonte: TipoFonte | None = None,
        tribunal: str | None = None,
        norma_urn: str | None = None,
        incluir_revogados: bool = False,
        limite: int = 8,
        modo: Modo = "hibrida",
    ) -> list[TrechoRecuperado]:
        def passa(t: TrechoRecuperado) -> bool:
            return (
                (tipo_fonte is None or t.tipo_fonte == tipo_fonte)
                and (tribunal is None or (t.tribunal or "").lower() == tribunal.lower())
                and (norma_urn is None or t.norma_urn == norma_urn)
                and (incluir_revogados or not t.revogado)
            )

        resultado: list[TrechoRecuperado] = []
        vistos: set[tuple[str, str]] = set()

        def adicionar(t: TrechoRecuperado) -> None:
            if (t.norma_urn, t.rotulo_chave) not in vistos:
                vistos.add((t.norma_urn, t.rotulo_chave))
                resultado.append(t)

        for t in self._citados(consulta):
            if passa(t):
                adicionar(t)

        if consulta.strip():
            filtros, params = self._filtros(tipo_fonte, tribunal, norma_urn, incluir_revogados)
            listas: list[list[int]] = []
            if modo in ("hibrida", "vetorial"):
                listas.append(self._ids_vetoriais(consulta, filtros, params))
            if modo in ("hibrida", "textual"):
                listas.append(self._ids_textuais(consulta, filtros, params))
            fundidos = fundir_rrf(listas, limite=2 * _CANDIDATOS)
            for urn, chave in self._chaves_em_ordem(fundidos):
                if len(resultado) >= limite:
                    break
                if (urn, chave) in vistos:
                    continue
                t = self._montar(urn, chave)
                if t is not None:
                    adicionar(t)
        return resultado[:limite]

    @staticmethod
    def _filtros(
        tipo_fonte: TipoFonte | None,
        tribunal: str | None,
        norma_urn: str | None,
        incluir_revogados: bool,
    ) -> tuple[str, dict[str, object]]:
        clausulas: list[str] = []
        params: dict[str, object] = {}
        if tipo_fonte == "jurisprudencia":
            clausulas.append("n.esfera = 'jurisprudencia'")
        elif tipo_fonte == "legislacao":
            clausulas.append("n.esfera IS DISTINCT FROM 'jurisprudencia'")
        if tribunal is not None:
            clausulas.append("lower(n.tribunal) = lower(:tribunal)")
            params["tribunal"] = tribunal
        if norma_urn is not None:
            clausulas.append("t.norma_urn = :norma_urn")
            params["norma_urn"] = norma_urn
        if not incluir_revogados:
            clausulas.append("NOT t.revogado")
        return "".join(f" AND {c}" for c in clausulas), params

    def _ids_vetoriais(self, consulta: str, filtros: str, params: dict[str, object]) -> list[int]:
        vetor = self._embedder.consulta(consulta)
        if not any(vetor):  # vetor nulo não tem direção: cosseno indefinido
            return []
        tabela = tabela_embedding(self._embedder)
        linhas = self._s.execute(
            text(
                f"SELECT t.id FROM {tabela} e "
                "JOIN acervo.trechos t ON t.id = e.trecho_id "
                "JOIN acervo.normas n ON n.urn = t.norma_urn "
                f"WHERE true{filtros} "
                "ORDER BY e.vetor <=> CAST(:v AS vector), t.id LIMIT :lim"
            ),
            {**params, "v": str(vetor), "lim": _CANDIDATOS},
        )
        return [r[0] for r in linhas]

    def _ids_textuais(self, consulta: str, filtros: str, params: dict[str, object]) -> list[int]:
        linhas = self._s.execute(
            text(
                "SELECT t.id FROM acervo.trechos t "
                "JOIN acervo.normas n ON n.urn = t.norma_urn, "
                "websearch_to_tsquery('acervo.pt', :q) q "
                f"WHERE t.tsv @@ q{filtros} "
                "ORDER BY ts_rank_cd(t.tsv, q) DESC, t.id LIMIT :lim"
            ),
            {**params, "q": consulta, "lim": _CANDIDATOS},
        )
        return [r[0] for r in linhas]

    def _citados(self, consulta: str) -> list[TrechoRecuperado]:
        achados: list[TrechoRecuperado] = []
        for c in extrair_citacoes(consulta, self._apelidos):
            t: TrechoRecuperado | None = None
            if c.juris is not None:
                urn = f"jur:{c.juris.tribunal.lower()}:{c.juris.tipo_slug}:{c.juris.numero}"
                t = self.buscar_por_chave(urn, "integral")
            elif c.artigo is not None and c.norma is not None:
                if isinstance(c.norma, RefLei):
                    urn, segmento = self.urn_por_numero(c.norma), None
                else:
                    urn, segmento = c.norma.urn, c.norma.segmento
                if urn is not None:
                    t = self.buscar_por_chave(
                        urn, chave_artigo(segmento, normalizar_artigo(c.artigo))
                    )
            if t is not None:
                achados.append(t)
        return achados

    # --- leitura ---

    def urn_da_norma(self, norma: str) -> str:
        """URN de um apelido ("CPC", "Lei 8.078/1990"...); outro texto é tratado como URN."""
        ref = self._apelidos.get(normalizar_nome(norma))
        return ref.urn if ref is not None else norma.strip()

    def ler_artigo(self, norma: str, artigo: str) -> TrechoRecuperado | None:
        ref = self._apelidos.get(normalizar_nome(norma))
        urn, segmento = (ref.urn, ref.segmento) if ref is not None else (norma, None)
        return self.buscar_por_chave(urn, chave_artigo(segmento, normalizar_artigo(artigo)))

    def buscar_por_chave(self, urn: str, rotulo_chave: str) -> TrechoRecuperado | None:
        return self._montar(urn, rotulo_chave)

    def trecho(self, id: int) -> TrechoRecuperado | None:
        linha = self._s.execute(
            select(Trecho.norma_urn, Trecho.rotulo_chave).where(Trecho.id == id)
        ).first()
        return self._montar(linha[0], linha[1]) if linha else None

    def vizinhos(self, id: int) -> tuple[TrechoRecuperado | None, TrechoRecuperado | None]:
        atual = self._s.execute(
            select(Trecho.norma_urn, Trecho.ordem).where(Trecho.id == id)
        ).first()
        if atual is None:
            return None, None
        base = select(Trecho.norma_urn, Trecho.rotulo_chave).where(
            Trecho.norma_urn == atual[0], Trecho.parte == 0, Trecho.rotulo_chave != "preambulo"
        )
        ant = self._s.execute(
            base.where(Trecho.ordem < atual[1]).order_by(Trecho.ordem.desc()).limit(1)
        ).first()
        prox = self._s.execute(
            base.where(Trecho.ordem > atual[1]).order_by(Trecho.ordem).limit(1)
        ).first()
        return (
            self._montar(ant[0], ant[1]) if ant else None,
            self._montar(prox[0], prox[1]) if prox else None,
        )

    def existe_norma(self, urn: str) -> bool:
        return self._s.scalar(select(Norma.urn).where(Norma.urn == urn)) is not None

    def revogada(self, urn: str) -> bool:
        return bool(self._s.scalar(select(Norma.revogada).where(Norma.urn == urn)))

    def urn_por_numero(self, ref: RefLei) -> str | None:
        slug = _SLUG_LEI[ref.tipo]
        ano = f"{ref.ano}-" if ref.ano is not None else ""
        padrao = f"urn:lex:br:%:{slug}:{ano}%;{ref.numero}"
        return self._s.scalar(
            select(Norma.urn)
            .where(Norma.urn.like(padrao))
            .order_by(Norma.data.desc().nulls_last(), Norma.urn.desc())
            .limit(1)
        )

    # --- montagem ---

    def _chaves_em_ordem(self, ids: Sequence[int]) -> list[tuple[str, str]]:
        """Ids de trechos (qualquer parte) -> (norma, rotulo_chave) únicos, na ordem dada."""
        if not ids:
            return []
        chaves = {
            r[0]: (r[1], r[2])
            for r in self._s.execute(
                select(Trecho.id, Trecho.norma_urn, Trecho.rotulo_chave).where(Trecho.id.in_(ids))
            )
        }
        return list(dict.fromkeys(chaves[i] for i in ids if i in chaves))

    def _montar(self, urn: str, rotulo_chave: str) -> TrechoRecuperado | None:
        partes = list(
            self._s.scalars(
                select(Trecho)
                .where(Trecho.norma_urn == urn, Trecho.rotulo_chave == rotulo_chave)
                .order_by(Trecho.parte)
            )
        )
        norma = self._s.get(Norma, urn)
        if not partes or norma is None:
            return None
        primeira = partes[0]
        texto = primeira.texto
        rotulo = primeira.rotulo
        if len(partes) > 1:
            # cada parte repete o caput (1ª linha da parte 0); ele aparece uma só vez
            prefixo = f"{primeira.texto.split(chr(10), 1)[0]}\n\n"
            corpo = [primeira.texto, *(p.texto.removeprefix(prefixo) for p in partes[1:])]
            texto = "\n\n".join(corpo)
            rotulo = _SUFIXO_PARTE.sub("", rotulo)
        return TrechoRecuperado(
            id=primeira.id,
            norma_urn=urn,
            titulo_norma=norma.titulo,
            rotulo=rotulo,
            rotulo_chave=rotulo_chave,
            caminho=_SUFIXO_PARTE.sub("", primeira.caminho),
            texto=texto,
            revogado=any(p.revogado for p in partes),
            fonte_url=norma.fonte_url or "",
            tipo_fonte="jurisprudencia" if norma.esfera == "jurisprudencia" else "legislacao",
            tribunal=norma.tribunal,
        )
