"""Custo acumulado do usuário e global, frente aos tetos."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from fundamenta.api.deps import get_sessao, get_settings_dep, usuario_atual
from fundamenta.api.esquemas import UsoOut
from fundamenta.budget.medidor import Medidor
from fundamenta.config import Settings
from fundamenta.models import Usuario

router = APIRouter(prefix="/uso", tags=["uso"])


@router.get("", response_model=UsoOut)
def uso(
    sessao: Session = Depends(get_sessao),
    usuario: Usuario = Depends(usuario_atual),
    settings: Settings = Depends(get_settings_dep),
) -> UsoOut:
    return UsoOut.model_validate(Medidor(sessao, settings).resumo(usuario.id))
