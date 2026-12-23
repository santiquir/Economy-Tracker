# routers/cuentas.py
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import cuentas as cuentas_service

router = APIRouter(prefix="/cuentas", tags=["Cuentas"])


@router.post(
    "/",
    response_model=schemas.CuentaResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_cuenta(cuenta_in: schemas.CuentaCreate, db: Session = Depends(get_db)):
    return cuentas_service.crear_cuenta(db, cuenta_in)


@router.get(
    "/",
    response_model=list[schemas.CuentaResponse],
)
def listar_cuentas(
    forzar_cotizacion: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return cuentas_service.listar_cuentas(db, forzar_cotizacion=forzar_cotizacion)


@router.get(
    "/{cuenta_id}",
    response_model=schemas.CuentaResponse,
)
def obtener_cuenta(
    cuenta_id: int,
    forzar_cotizacion: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return cuentas_service.obtener_cuenta(
        db, cuenta_id, forzar_cotizacion=forzar_cotizacion
    )


@router.patch(
    "/{cuenta_id}",
    response_model=schemas.CuentaResponse,
)
def actualizar_cuenta(
    cuenta_id: int, cuenta_in: schemas.CuentaUpdate, db: Session = Depends(get_db)
):
    return cuentas_service.actualizar_cuenta(db, cuenta_id, cuenta_in)


@router.delete(
    "/{cuenta_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_cuenta(cuenta_id: int, db: Session = Depends(get_db)):
    cuentas_service.eliminar_cuenta(db, cuenta_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
