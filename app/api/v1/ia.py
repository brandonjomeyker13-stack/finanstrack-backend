from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import usuario_actual
from app.db.session import get_db
from app.models import Usuario
from app.schemas.ia import IaOut, IaTextoIn
from app.services import ia_service

router = APIRouter(prefix="/ia", tags=["ia"])


def _ctx(
    usuario: Usuario = Depends(usuario_actual),
    db: Session = Depends(get_db),
):
    return db, usuario


@router.post("/texto", response_model=IaOut)
def texto(datos: IaTextoIn, ctx=Depends(_ctx)):
    db, usuario = ctx
    return ia_service.desde_texto(db, usuario, datos.texto)


@router.post("/audio", response_model=IaOut)
def audio(archivo: UploadFile = File(...), ctx=Depends(_ctx)):
    db, usuario = ctx
    datos = archivo.file.read()
    return ia_service.desde_audio(db, usuario, datos, archivo.content_type or "audio/webm")
