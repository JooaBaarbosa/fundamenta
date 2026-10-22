import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from fundamenta.apelidos import carregar_apelidos
from fundamenta.embeddings import FakeEmbedder
from fundamenta.ingest.fonte import listar_arquivos
from fundamenta.ingest.pipeline import ingerir_documentos
from fundamenta.models import Trecho

pytestmark = pytest.mark.integration

RAIZ = Path(__file__).resolve().parent.parent / "fixtures" / "acervo"
CPC = "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md"


def _ingerir(sessao: Session, raiz: Path, falhas: Path):
    return ingerir_documentos(
        listar_arquivos(raiz, 1), raiz, sessao, FakeEmbedder(), carregar_apelidos(), falhas
    )


def _copia(tmp_path: Path) -> Path:
    destino = tmp_path / "acervo"
    shutil.copytree(RAIZ, destino)
    return destino


def _n_emb(sessao: Session) -> int:
    return sessao.scalar(select(func.count()).select_from(text("acervo.emb_fake"))) or 0


def test_ingestao_completa_e_idempotente(sessao: Session, tmp_path: Path):
    r1 = _ingerir(sessao, RAIZ, tmp_path / "f.jsonl")
    assert r1.ignoradas_revogadas == 1 and r1.falhas == 0 and r1.trechos_novos > 0
    assert _n_emb(sessao) == r1.trechos_novos

    r2 = _ingerir(sessao, RAIZ, tmp_path / "f.jsonl")
    assert r2.trechos_novos == 0 and r2.trechos_alterados == 0
    assert r2.trechos_inalterados == r1.trechos_novos
    assert _n_emb(sessao) == r1.trechos_novos


def test_caminho_usa_nome_curto(sessao: Session, tmp_path: Path):
    _ingerir(sessao, RAIZ, tmp_path / "f.jsonl")
    caminho = sessao.scalar(select(Trecho.caminho).where(Trecho.rotulo == "Art. 335"))
    assert caminho is not None and caminho.startswith("CPC › ")


def test_arquivo_quebrado_vai_para_relatorio(sessao: Session, tmp_path: Path):
    raiz = _copia(tmp_path)
    quebrado = raiz / "federal" / "leis-ordinarias" / "2020" / "lei-quebrada.md"
    quebrado.parent.mkdir(parents=True)
    quebrado.write_text("---\ntitulo: [aberto\n---\ncorpo\n", encoding="utf-8")
    relatorio = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    assert relatorio.falhas == 1 and relatorio.trechos_novos > 0
    linhas = (tmp_path / "f.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    registro = json.loads(linhas[0])
    assert registro["arquivo"].endswith("lei-quebrada.md") and registro["erro"]


def test_chave_duplicada_mantem_a_primeira(sessao: Session, tmp_path: Path):
    raiz = _copia(tmp_path)
    arq = raiz / CPC
    arq.write_text(
        arq.read_text(encoding="utf-8") + "\n**Art. 336.** Texto repetido do artigo.\n",
        encoding="utf-8",
    )
    relatorio = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    assert relatorio.falhas == 1
    texto = sessao.scalar(select(Trecho.texto).where(Trecho.rotulo == "Art. 336"))
    assert texto is not None and "Incumbe ao réu" in texto
    assert "Texto repetido" not in texto
    assert "duplicad" in (tmp_path / "f.jsonl").read_text(encoding="utf-8")


def test_alteracao_reembedda_so_o_trecho(sessao: Session, tmp_path: Path):
    raiz = _copia(tmp_path)
    r1 = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    arq = raiz / CPC
    arq.write_text(
        arq.read_text(encoding="utf-8").replace("Incumbe ao réu alegar", "Cabe ao réu alegar"),
        encoding="utf-8",
    )
    r2 = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    assert r2.trechos_alterados == 1 and r2.trechos_novos == 0
    assert r2.trechos_inalterados == r1.trechos_novos - 1
    assert _n_emb(sessao) == r1.trechos_novos


def test_trecho_removido_e_apagado(sessao: Session, tmp_path: Path):
    raiz = _copia(tmp_path)
    r1 = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    arq = raiz / CPC
    texto = arq.read_text(encoding="utf-8")
    inicio = texto.index("**Art. 336.**")
    arq.write_text(texto[:inicio], encoding="utf-8")
    r2 = _ingerir(sessao, raiz, tmp_path / "f.jsonl")
    assert r2.trechos_removidos == 1
    assert _n_emb(sessao) == r1.trechos_novos - 1
