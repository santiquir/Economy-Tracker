# services/fechas.py
from datetime import datetime, timezone
from fastapi import HTTPException, status


def mes_actual_utc() -> str:
    """Devuelve el mes actual en formato YYYY-MM según reloj UTC."""
    return datetime.now(timezone.utc).strftime("%Y-%m")


def rango_mes_utc(mes_anio: str) -> tuple[datetime, datetime]:
    """Devuelve el intervalo half-open [inicio, fin) en UTC para un mes YYYY-MM."""
    anio, mes = map(int, mes_anio.split("-"))
    inicio = datetime(anio, mes, 1, 0, 0, 0, tzinfo=timezone.utc)
    if mes == 12:
        fin = datetime(anio + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    else:
        fin = datetime(anio, mes + 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    return inicio, fin


def desplazar_mes(mes_anio: str, delta_meses: int) -> str:
    """Desplaza una clave YYYY-MM en una cantidad entera de meses."""
    anio, mes = map(int, mes_anio.split("-"))
    total = (anio * 12 + (mes - 1)) + delta_meses
    nuevo_anio, nuevo_mes_idx = divmod(total, 12)
    nuevo_mes = nuevo_mes_idx + 1

    if nuevo_anio < 1 or nuevo_anio > 9998:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El rango de meses solicitado está fuera del límite soportado.",
        )

    return f"{nuevo_anio:04d}-{nuevo_mes:02d}"
