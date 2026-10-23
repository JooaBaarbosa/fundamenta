"""Leitura de trechos do acervo (painel de fontes)."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException

from fundamenta.api.deps import get_acervo, usuario_atual
from fundamenta.api.esquemas import TrechoComAvisoOut, TrechoOut, VizinhosOut
from fundamenta.retrieval.busca import Acervo
from fundamenta.retrieval.tipos import TrechoRecuperado

AVISO = (
    "Conteúdo informativo gerado por IA a partir de conversões automáticas; "
    "confira a fonte oficial e o Diário Oficial."
)

router = APIRouter(prefix="/acervo", tags=["acervo"], dependencies=[Depends(usuario_atual)])


def _trecho(acervo: Acervo, trecho_id: int) -> TrechoRecuperado:
    trecho = acervo.trecho(trecho_id)
    if trecho is None:
        raise HTTPException(status_code=404, detail="Trecho não encontrado.")
    return trecho


def _out(trecho: TrechoRecuperado | None) -> TrechoOut | None:
    return TrechoOut.model_validate(trecho) if trecho is not None else None


@router.get("/trechos/{trecho_id}", response_model=TrechoComAvisoOut)
def trecho(trecho_id: int, acervo: Acervo = Depends(get_acervo)) -> TrechoComAvisoOut:
    return TrechoComAvisoOut(**asdict(_trecho(acervo, trecho_id)), aviso=AVISO)


@router.get("/trechos/{trecho_id}/vizinhos", response_model=VizinhosOut)
def vizinhos(trecho_id: int, acervo: Acervo = Depends(get_acervo)) -> VizinhosOut:
    _trecho(acervo, trecho_id)
    anterior, proximo = acervo.vizinhos(trecho_id)
    return VizinhosOut(anterior=_out(anterior), proximo=_out(proximo))
