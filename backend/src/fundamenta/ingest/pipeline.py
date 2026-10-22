"""Ingestão idempotente: arquivos do acervo -> normas, trechos e embeddings."""

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from fundamenta.apelidos import RefNorma, nome_curto
from fundamenta.embeddings import Embedder, garantir_tabela_embedding
from fundamenta.ingest.documento import NormaDoc, ler_documento
from fundamenta.ingest.trechos import TrechoDoc, dividir_em_trechos
from fundamenta.models import Norma, Trecho

log = logging.getLogger(__name__)


@dataclass
class RelatorioIngestao:
    normas: int = 0
    trechos_novos: int = 0
    trechos_alterados: int = 0
    trechos_inalterados: int = 0
    trechos_removidos: int = 0
    revogados: int = 0
    ignoradas_revogadas: int = 0
    falhas: int = 0


def _registrar_falha(arquivo_falhas: Path, arquivo: str, erro: str) -> None:
    linha = json.dumps({"arquivo": arquivo, "erro": erro}, ensure_ascii=False)
    with arquivo_falhas.open("a", encoding="utf-8") as f:
        f.write(linha + "\n")


def _unicos(trechos: list[TrechoDoc]) -> tuple[list[TrechoDoc], list[TrechoDoc]]:
    """Separa trechos de chave `(rotulo_chave, parte)` repetida: mantém o primeiro."""
    vistos: set[tuple[str, int]] = set()
    mantidos: list[TrechoDoc] = []
    duplicados: list[TrechoDoc] = []
    for t in trechos:
        chave = (t.rotulo_chave, t.parte)
        (duplicados if chave in vistos else mantidos).append(t)
        vistos.add(chave)
    return mantidos, duplicados


def _gravar_vetores(
    sessao: Session,
    tabela: str,
    embedder: Embedder,
    pendentes: list[tuple[int, str]],
    lote: int,
) -> None:
    """Embedda `(trecho_id, texto)` em lotes e grava/atualiza os vetores."""
    comando = text(
        f"INSERT INTO {tabela} (trecho_id, vetor) VALUES (:i, CAST(:v AS vector)) "
        "ON CONFLICT (trecho_id) DO UPDATE SET vetor = EXCLUDED.vetor"
    )
    for inicio in range(0, len(pendentes), lote):
        parte = pendentes[inicio : inicio + lote]
        vetores = embedder.passagens([t for _, t in parte])
        sessao.execute(
            comando, [{"i": i, "v": str(v)} for (i, _), v in zip(parte, vetores, strict=True)]
        )


def _ingerir_um(
    doc: NormaDoc,
    sessao: Session,
    embedder: Embedder,
    tabela: str,
    apelidos: Mapping[str, RefNorma],
    lote: int,
    rel: RelatorioIngestao,
) -> list[str]:
    """Ingere um documento; devolve as mensagens de duplicados (a gravar após o commit)."""
    trechos, duplicados = _unicos(dividir_em_trechos(doc, nome_curto(doc.urn, apelidos)))
    avisos = [f"trecho duplicado ignorado: {d.rotulo_chave} (parte {d.parte})" for d in duplicados]
    rel.falhas += len(avisos)

    sessao.merge(
        Norma(
            urn=doc.urn,
            titulo=doc.titulo,
            tipo=doc.tipo,
            numero=doc.numero,
            data=doc.data,
            ementa=doc.ementa,
            esfera=doc.esfera,
            uf=doc.uf,
            tribunal=doc.tribunal,
            revogada=doc.revogada,
            fonte_url=doc.fonte_url,
            caminho_arquivo=doc.caminho_arquivo,
        )
    )
    sessao.flush()
    rel.normas += 1

    existentes = {
        (t.rotulo_chave, t.parte): t
        for t in sessao.scalars(select(Trecho).where(Trecho.norma_urn == doc.urn))
    }
    atuais = {(t.rotulo_chave, t.parte) for t in trechos}
    for chave, antigo in existentes.items():
        if chave not in atuais:
            sessao.execute(delete(Trecho).where(Trecho.id == antigo.id))
            rel.trechos_removidos += 1

    pendentes: list[tuple[Trecho, str]] = []
    for t in trechos:
        atual = existentes.get((t.rotulo_chave, t.parte))
        if atual is not None and atual.hash == t.hash:
            rel.trechos_inalterados += 1
            # `ordem` e `rotulo` não entram no hash: acompanham deslocamentos sem re-embeddar.
            atual.ordem = t.ordem
            atual.rotulo = t.rotulo
            continue
        if atual is None:
            atual = Trecho(norma_urn=doc.urn, rotulo_chave=t.rotulo_chave, parte=t.parte)
            sessao.add(atual)
            rel.trechos_novos += 1
        else:
            rel.trechos_alterados += 1
        atual.rotulo = t.rotulo
        atual.ordem = t.ordem
        atual.caminho = t.caminho
        atual.texto = t.texto
        atual.revogado = t.revogado
        atual.hash = t.hash
        rel.revogados += t.revogado
        pendentes.append((atual, f"{t.caminho}\n{t.texto}"))
    sessao.flush()

    if pendentes:
        _gravar_vetores(
            sessao, tabela, embedder, [(trecho.id, texto) for trecho, texto in pendentes], lote
        )
    return avisos


def _somar(total: RelatorioIngestao, parcial: RelatorioIngestao) -> None:
    for campo in vars(total):
        setattr(total, campo, getattr(total, campo) + getattr(parcial, campo))


def ingerir_documentos(
    caminhos: Iterable[Path],
    raiz: Path,
    sessao: Session,
    embedder: Embedder,
    apelidos: Mapping[str, RefNorma],
    arquivo_falhas: Path,
    lote: int = 64,
) -> RelatorioIngestao:
    """Ingere os arquivos, um commit por documento; falhas vão para `arquivo_falhas` (JSONL)."""
    arquivo_falhas.write_text("", encoding="utf-8")
    tabela = garantir_tabela_embedding(sessao, embedder)
    sessao.commit()

    total = RelatorioIngestao()
    for caminho in caminhos:
        try:
            nome = caminho.relative_to(raiz).as_posix()
        except ValueError:
            nome = str(caminho)
        parcial = RelatorioIngestao()
        try:
            doc = ler_documento(caminho, raiz)
            if doc.esfera != "jurisprudencia" and doc.revogada:
                total.ignoradas_revogadas += 1
                continue
            avisos = _ingerir_um(doc, sessao, embedder, tabela, apelidos, lote, parcial)
            sessao.commit()
            for aviso in avisos:
                _registrar_falha(arquivo_falhas, nome, aviso)
        except Exception as erro:
            sessao.rollback()
            _registrar_falha(arquivo_falhas, nome, f"{type(erro).__name__}: {erro}")
            total.falhas += 1
            continue
        _somar(total, parcial)

    _avisar_apelidos_sem_norma(sessao, apelidos)
    return total


def _avisar_apelidos_sem_norma(sessao: Session, apelidos: Mapping[str, RefNorma]) -> None:
    presentes = set(sessao.scalars(select(Norma.urn)))
    ausentes = sorted({r.urn for r in apelidos.values()} - presentes)
    if ausentes:
        log.warning(
            "%d norma(s) com apelido ausentes do acervo (ex.: %s)", len(ausentes), ausentes[0]
        )
