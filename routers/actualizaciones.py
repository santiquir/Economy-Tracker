# routers/actualizaciones.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import actualizaciones as actualizaciones_service

router = APIRouter(prefix="/actualizaciones", tags=["Actualizaciones"])


@router.get(
    "/estado",
    response_model=schemas.EstadoActualizacionResponse,
)
def obtener_estado_actualizacion(
    forzar: bool = Query(default=False),
):
    return actualizaciones_service.obtener_estado_actualizacion(forzar=forzar)


@router.get(
    "/configuracion",
    response_model=schemas.ConfiguracionActualizacion,
)
def obtener_configuracion_actualizacion():
    return actualizaciones_service.obtener_configuracion_actualizacion()


@router.patch(
    "/configuracion",
    response_model=schemas.ConfiguracionActualizacion,
)
def actualizar_configuracion_actualizacion(
    config_in: schemas.ConfiguracionActualizacionUpdate,
):
    return actualizaciones_service.actualizar_configuracion_actualizacion(config_in)


@router.post(
    "/aplicar",
    response_model=schemas.AplicarActualizacionResponse,
)
def aplicar_actualizacion(
    req: schemas.AplicarActualizacionRequest | None = None,
    db: Session = Depends(get_db),
):
    return actualizaciones_service.aplicar_actualizacion(
        db, req or schemas.AplicarActualizacionRequest()
    )
