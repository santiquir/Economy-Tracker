# routers/divisas.py
from fastapi import APIRouter, Query

import schemas
from services import divisas as divisas_service

router = APIRouter(prefix="/divisas", tags=["Divisas y Cotizaciones"])


@router.get("/cotizaciones", response_model=schemas.CotizacionesDivisasResponse)
def listar_cotizaciones(
    forzar: bool = Query(
        default=False,
        description="Si es true, intenta consultar en vivo a DolarApi ignorando el TTL del caché.",
    ),
):
    return divisas_service.obtener_cotizaciones_divisas(forzar=forzar)


@router.get("/dolares/{casa}", response_model=schemas.CotizacionIndividualResponse)
def obtener_cotizacion_dolar(
    casa: str,
    forzar: bool = Query(default=False),
):
    return divisas_service.obtener_dolar_por_casa(casa=casa, forzar=forzar)
