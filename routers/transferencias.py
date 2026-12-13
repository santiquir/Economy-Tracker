# routers/transferencias.py
from datetime import datetime
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import transferencias as transferencias_service

router = APIRouter(prefix="/transferencias", tags=["Transferencias"])


@router.post(
    "/",
    response_model=schemas.TransferenciaResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_transferencia(
    transferencia_in: schemas.TransferenciaCreate, db: Session = Depends(get_db)
):
    return transferencias_service.crear_transferencia(db, transferencia_in)


@router.get(
    "/",
    response_model=list[schemas.TransferenciaResponse],
)
def listar_transferencias(
    cuenta_id: int | None = Query(default=None, gt=0),
    cuenta_origen_id: int | None = Query(default=None, gt=0),
    cuenta_destino_id: int | None = Query(default=None, gt=0),
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return transferencias_service.listar_transferencias(
        db=db,
        cuenta_id=cuenta_id,
        cuenta_origen_id=cuenta_origen_id,
        cuenta_destino_id=cuenta_destino_id,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{transferencia_id}",
    response_model=schemas.TransferenciaResponse,
)
def obtener_transferencia(transferencia_id: int, db: Session = Depends(get_db)):
    return transferencias_service.obtener_transferencia(db, transferencia_id)


@router.patch(
    "/{transferencia_id}",
    response_model=schemas.TransferenciaResponse,
)
def actualizar_transferencia(
    transferencia_id: int,
    transferencia_in: schemas.TransferenciaUpdate,
    db: Session = Depends(get_db),
):
    return transferencias_service.actualizar_transferencia(
        db, transferencia_id, transferencia_in
    )


@router.delete(
    "/{transferencia_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_transferencia(transferencia_id: int, db: Session = Depends(get_db)):
    transferencias_service.eliminar_transferencia(db, transferencia_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
