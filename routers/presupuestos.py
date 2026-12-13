# routers/presupuestos.py
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import presupuestos as presupuestos_service

router = APIRouter(prefix="/presupuestos", tags=["Presupuestos"])


@router.post(
    "/",
    response_model=schemas.PresupuestoResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_presupuesto(
    presupuesto_in: schemas.PresupuestoCreate, db: Session = Depends(get_db)
):
    return presupuestos_service.crear_presupuesto(db, presupuesto_in)


@router.get(
    "/",
    response_model=list[schemas.PresupuestoResponse],
)
def listar_presupuestos(
    mes_anio: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    categoria_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    return presupuestos_service.listar_presupuestos(
        db=db, mes_anio=mes_anio, categoria_id=categoria_id
    )


@router.get(
    "/resumen",
    response_model=list[schemas.PresupuestoEstadoResponse],
)
def obtener_resumen_presupuestos(
    mes_anio: str = Query(min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN),
    db: Session = Depends(get_db),
):
    return presupuestos_service.obtener_resumen_presupuestos(db, mes_anio)


@router.get(
    "/{presupuesto_id}",
    response_model=schemas.PresupuestoResponse,
)
def obtener_presupuesto(presupuesto_id: int, db: Session = Depends(get_db)):
    return presupuestos_service.obtener_presupuesto(db, presupuesto_id)


@router.patch(
    "/{presupuesto_id}",
    response_model=schemas.PresupuestoResponse,
)
def actualizar_presupuesto(
    presupuesto_id: int,
    presupuesto_in: schemas.PresupuestoUpdate,
    db: Session = Depends(get_db),
):
    return presupuestos_service.actualizar_presupuesto(
        db, presupuesto_id, presupuesto_in
    )


@router.delete(
    "/{presupuesto_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_presupuesto(presupuesto_id: int, db: Session = Depends(get_db)):
    presupuestos_service.eliminar_presupuesto(db, presupuesto_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
