"""Envio de mensagem num caso, com a resposta em streaming SSE."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.api import servico_mensagens
from fundamenta.api.deps import (
    FabricaAcervo,
    get_fabrica_acervo,
    get_fabrica_sessao,
    get_llm,
    get_sessao,
    get_settings_dep,
    usuario_atual,
)
from fundamenta.api.esquemas import MensagemIn
from fundamenta.api.rotas.casos import _caso_do_usuario
from fundamenta.config import Settings
from fundamenta.llm.tipos import LLMClient
from fundamenta.models import Usuario

router = APIRouter(prefix="/casos", tags=["mensagens"])


def get_ativos(request: Request) -> servico_mensagens.Ativos:
    return request.app.state.ativos


@router.post("/{caso_id}/mensagens", response_class=StreamingResponse)
def enviar(
    caso_id: int,
    dados: MensagemIn,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
    settings: Settings = Depends(get_settings_dep),
    llm: LLMClient | None = Depends(get_llm),
    fabrica: sessionmaker[Session] = Depends(get_fabrica_sessao),
    fabrica_acervo: FabricaAcervo = Depends(get_fabrica_acervo),
    ativos: servico_mensagens.Ativos = Depends(get_ativos),
) -> StreamingResponse:
    caso = _caso_do_usuario(sessao, usuario, caso_id)
    eventos = servico_mensagens.processar(
        sessao=sessao,
        caso=caso,
        usuario_id=usuario.id,
        dados=dados,
        llm=llm,
        settings=settings,
        fabrica=fabrica,
        fabrica_acervo=fabrica_acervo,
        ativos=ativos,
    )
    return StreamingResponse(
        eventos,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
