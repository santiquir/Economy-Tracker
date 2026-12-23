# routers/reportes.py
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import reportes as reportes_service

router = APIRouter(prefix="/reportes", tags=["Reportes"])


@router.get(
    "/patrimonio",
    response_model=schemas.PatrimonioResponse,
)
def obtener_patrimonio(
    forzar_cotizacion: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return reportes_service.obtener_patrimonio(db, forzar_cotizacion=forzar_cotizacion)


@router.get(
    "/flujo",
    response_model=schemas.FlujoPeriodoResponse,
)
def obtener_flujo_periodo(
    mes_anio: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    cuenta_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    return reportes_service.obtener_flujo_periodo(
        db=db,
        mes_anio=mes_anio,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        cuenta_id=cuenta_id,
    )


@router.get(
    "/categorias",
    response_model=schemas.DistribucionCategoriasResponse,
)
def obtener_distribucion_categorias(
    mes_anio: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    tipo: Literal["EGRESO", "INGRESO"] = "EGRESO",
    cuenta_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    return reportes_service.obtener_distribucion_categorias(
        db=db,
        mes_anio=mes_anio,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        tipo=tipo,
        cuenta_id=cuenta_id,
    )


@router.get(
    "/evolucion",
    response_model=schemas.EvolucionMensualResponse,
)
def obtener_evolucion_mensual(
    meses: int = Query(default=6, ge=1, le=24),
    mes_hasta: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    cuenta_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    return reportes_service.obtener_evolucion_mensual(
        db=db,
        meses=meses,
        mes_hasta=mes_hasta,
        cuenta_id=cuenta_id,
    )


@router.get(
    "/dashboard",
    response_model=schemas.DashboardResponse,
)
def obtener_dashboard(
    mes_anio: str | None = Query(
        default=None, min_length=7, max_length=7, pattern=schemas.MES_ANIO_PATTERN
    ),
    meses_evolucion: int = Query(default=6, ge=1, le=24),
    limite_recientes: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    return reportes_service.obtener_dashboard(
        db=db,
        mes_anio=mes_anio,
        meses_evolucion=meses_evolucion,
        limite_recientes=limite_recientes,
    )
