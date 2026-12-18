# routers/transacciones.py
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import transacciones as transacciones_service

router = APIRouter(prefix="/transacciones", tags=["Transacciones"])


@router.post(
    "/",
    response_model=schemas.TransaccionResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_transaccion(
    transaccion_in: schemas.TransaccionCreate, db: Session = Depends(get_db)
):
    return transacciones_service.crear_transaccion(db, transaccion_in)


@router.get(
    "/",
    response_model=list[schemas.TransaccionResponse],
)
def listar_transacciones(
    cuenta_id: int | None = Query(default=None, gt=0),
    categoria_id: int | None = Query(default=None, gt=0),
    tipo: Literal["INGRESO", "EGRESO"] | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return transacciones_service.listar_transacciones(
        db=db,
        cuenta_id=cuenta_id,
        categoria_id=categoria_id,
        tipo=tipo,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{transaccion_id}",
    response_model=schemas.TransaccionResponse,
)
def obtener_transaccion(transaccion_id: int, db: Session = Depends(get_db)):
    return transacciones_service.obtener_transaccion(db, transaccion_id)


@router.patch(
    "/{transaccion_id}",
    response_model=schemas.TransaccionResponse,
)
def actualizar_transaccion(
    transaccion_id: int,
    transaccion_in: schemas.TransaccionUpdate,
    db: Session = Depends(get_db),
):
    return transacciones_service.actualizar_transaccion(
        db, transaccion_id, transaccion_in
    )


@router.delete(
    "/{transaccion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_transaccion(
    transaccion_id: int,
    confirmar_uso_ahorros: bool = Query(default=False),
    ahorro_origen_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    transacciones_service.eliminar_transaccion(
        db,
        transaccion_id,
        confirmar_uso_ahorros=confirmar_uso_ahorros,
        ahorro_origen_id=ahorro_origen_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
