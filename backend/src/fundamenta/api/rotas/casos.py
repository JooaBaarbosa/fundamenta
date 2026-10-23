"""CRUD de casos; cada usuário só enxerga os seus (caso alheio responde 404)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fundamenta.api.deps import get_sessao, usuario_atual
from fundamenta.api.esquemas import CasoIn, CasoOut, CasoPatch, MensagemOut
from fundamenta.api.servico_mensagens import Ativos
from fundamenta.models import Caso, Mensagem, Usuario

router = APIRouter(prefix="/casos", tags=["casos"])

_ESCAPE = "\\"
CASO_EM_USO = "Aguarde a resposta terminar antes de excluir o caso."


def get_ativos(request: Request) -> Ativos:
    return request.app.state.ativos


def _padrao_contem(texto: str) -> str:
    """`%texto%` com `\\`, `%` e `_` do usuário escapados (valem como literais)."""
    for especial in (_ESCAPE, "%", "_"):
        texto = texto.replace(especial, _ESCAPE + especial)
    return f"%{texto}%"


def _caso_do_usuario(sessao: Session, usuario: Usuario, caso_id: int) -> Caso:
    caso = sessao.scalar(select(Caso).where(Caso.id == caso_id, Caso.usuario_id == usuario.id))
    if caso is None:
        raise HTTPException(status_code=404, detail="Caso não encontrado.")
    return caso


@router.get("", response_model=list[CasoOut])
def listar(
    q: str | None = None,
    arquivados: bool = False,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> list[Caso]:
    consulta = select(Caso).where(Caso.usuario_id == usuario.id)
    if not arquivados:
        consulta = consulta.where(Caso.arquivado.is_(False))
    if q:
        consulta = consulta.where(
            func.unaccent(Caso.titulo).ilike(func.unaccent(_padrao_contem(q)), escape=_ESCAPE)
        )
    return list(sessao.scalars(consulta.order_by(Caso.atualizado_em.desc(), Caso.id.desc())))


@router.post("", status_code=201, response_model=CasoOut)
def criar(
    dados: CasoIn,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> Caso:
    caso = Caso(usuario_id=usuario.id, titulo=dados.titulo)
    sessao.add(caso)
    sessao.commit()
    return caso


@router.patch("/{caso_id}", response_model=CasoOut)
def atualizar(
    caso_id: int,
    dados: CasoPatch,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> Caso:
    caso = _caso_do_usuario(sessao, usuario, caso_id)
    if dados.titulo is not None:
        caso.titulo = dados.titulo
    if dados.arquivado is not None:
        caso.arquivado = dados.arquivado
    caso.atualizado_em = func.now()
    sessao.commit()
    return caso


@router.delete("/{caso_id}", status_code=204)
def excluir(
    caso_id: int,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ativos: Ativos = Depends(get_ativos),
) -> None:
    caso = _caso_do_usuario(sessao, usuario, caso_id)
    # a resposta em curso grava o uso ligado à mensagem do caso: excluir agora o perderia
    if ativos.caso_ativo(usuario.id, caso.id):
        raise HTTPException(status_code=409, detail=CASO_EM_USO)
    sessao.delete(caso)
    sessao.commit()


@router.get("/{caso_id}/mensagens", response_model=list[MensagemOut])
def mensagens(
    caso_id: int,
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> list[Mensagem]:
    caso = _caso_do_usuario(sessao, usuario, caso_id)
    return list(
        sessao.scalars(
            select(Mensagem)
            .where(Mensagem.caso_id == caso.id)
            .order_by(Mensagem.criado_em, Mensagem.id)
        )
    )
