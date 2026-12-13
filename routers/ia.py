# routers/ia.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import ia as ia_service

router = APIRouter(prefix="/ia", tags=["Inteligencia Artificial"])


@router.get(
    "/estado",
    response_model=schemas.EstadoIAResponse,
)
def obtener_estado_ia(db: Session = Depends(get_db)):
    return ia_service.obtener_estado_ia(db)


@router.get(
    "/configuracion",
    response_model=schemas.ConfiguracionIAResponse,
)
def obtener_configuracion_ia(db: Session = Depends(get_db)):
    return ia_service.obtener_configuracion_ia(db)


@router.patch(
    "/configuracion",
    response_model=schemas.ConfiguracionIAResponse,
)
def actualizar_configuracion_ia(
    config_in: schemas.ConfiguracionIAUpdate, db: Session = Depends(get_db)
):
    return ia_service.actualizar_configuracion_ia(db, config_in)


@router.post(
    "/analizar",
    response_model=schemas.AnalisisIAResponse,
)
def analizar_finanzas(
    req: schemas.AnalisisIARequest | None = None,
    db: Session = Depends(get_db),
):
    payload = req if req is not None else schemas.AnalisisIARequest()
    return ia_service.analizar_finanzas_con_ia(db, payload)
