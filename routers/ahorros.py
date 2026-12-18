# routers/ahorros.py
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import ahorros as ahorros_service

router = APIRouter(prefix="/ahorros", tags=["Ahorros"])


@router.get(
    "/resumen",
    response_model=schemas.ResumenAhorrosDashboard,
)
def obtener_resumen_ahorros(
    mes_anio: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    db: Session = Depends(get_db),
):
    return ahorros_service.obtener_resumen_ahorros(db, mes_anio=mes_anio)


@router.get(
    "/",
    response_model=list[schemas.AhorroDetalleResponse],
)
def listar_ahorros(db: Session = Depends(get_db)):
    return ahorros_service.listar_ahorros(db)


@router.post(
    "/",
    response_model=schemas.AhorroDetalleResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_ahorro(
    ahorro_in: schemas.AhorroCreate, db: Session = Depends(get_db)
):
    return ahorros_service.crear_ahorro(db, ahorro_in)


@router.get(
    "/{ahorro_id}",
    response_model=schemas.AhorroDetalleResponse,
)
def obtener_ahorro(ahorro_id: int, db: Session = Depends(get_db)):
    return ahorros_service.obtener_ahorro(db, ahorro_id)


@router.patch(
    "/{ahorro_id}",
    response_model=schemas.AhorroDetalleResponse,
)
def actualizar_ahorro(
    ahorro_id: int,
    ahorro_in: schemas.AhorroUpdate,
    db: Session = Depends(get_db),
):
    return ahorros_service.actualizar_ahorro(db, ahorro_id, ahorro_in)


@router.delete(
    "/{ahorro_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_ahorro(ahorro_id: int, db: Session = Depends(get_db)):
    ahorros_service.eliminar_ahorro(db, ahorro_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{ahorro_id}/movimientos",
    response_model=list[schemas.MovimientoAhorroResponse],
)
def listar_movimientos_ahorro(
    ahorro_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return ahorros_service.listar_movimientos_ahorro(db, ahorro_id, limit=limit)


@router.post(
    "/{ahorro_id}/movimientos",
    response_model=schemas.OperacionAhorroResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_movimiento_ahorro(
    ahorro_id: int,
    mov_in: schemas.MovimientoAhorroCreate,
    db: Session = Depends(get_db),
):
    return ahorros_service.registrar_movimiento_ahorro(db, ahorro_id, mov_in)


@router.post(
    "/{ahorro_id}/hitos",
    response_model=schemas.AhorroDetalleResponse,
    status_code=status.HTTP_201_CREATED,
)
def agregar_hito_ahorro(
    ahorro_id: int,
    hito_in: schemas.HitoAhorroInput,
    db: Session = Depends(get_db),
):
    return ahorros_service.agregar_hito_ahorro(db, ahorro_id, hito_in)


@router.patch(
    "/{ahorro_id}/hitos/{hito_id}",
    response_model=schemas.AhorroDetalleResponse,
)
def actualizar_hito_ahorro(
    ahorro_id: int,
    hito_id: int,
    hito_in: schemas.HitoAhorroUpdate,
    db: Session = Depends(get_db),
):
    return ahorros_service.actualizar_hito_ahorro(db, ahorro_id, hito_id, hito_in)


@router.delete(
    "/{ahorro_id}/hitos/{hito_id}",
    response_model=schemas.AhorroDetalleResponse,
)
def eliminar_hito_ahorro(
    ahorro_id: int,
    hito_id: int,
    db: Session = Depends(get_db),
):
    return ahorros_service.eliminar_hito_ahorro(db, ahorro_id, hito_id)
