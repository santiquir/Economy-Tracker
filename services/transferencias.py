# services/transferencias.py
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

import models
import schemas
from services import ahorros as ahorros_service
from services.saldos import aplicar_deltas_saldos, iniciar_transaccion_escritura


def crear_transferencia(
    db: Session, transferencia_in: schemas.TransferenciaCreate
) -> models.Transferencia:
    iniciar_transaccion_escritura(db)
    cuenta_origen = db.get(models.Cuenta, transferencia_in.cuenta_origen_id)
    if not cuenta_origen:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de origen no existe.",
        )

    cuenta_destino = db.get(models.Cuenta, transferencia_in.cuenta_destino_id)
    if not cuenta_destino:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de destino no existe.",
        )

    if (cuenta_origen.moneda or "ARS").upper() != (cuenta_destino.moneda or "ARS").upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Las transferencias directas requieren cuentas en la misma moneda "
                f"(origen: {cuenta_origen.moneda}, destino: {cuenta_destino.moneda})."
            ),
        )

    aplicar_deltas_saldos(
        db,
        {
            transferencia_in.cuenta_origen_id: -transferencia_in.monto,
            transferencia_in.cuenta_destino_id: transferencia_in.monto,
        },
    )

    if cuenta_origen.incluir_en_patrimonio and not cuenta_destino.incluir_en_patrimonio:
        patrimonio_nuevo, total_ahorrado, _ = (
            ahorros_service.obtener_totales_patrimonio_y_ahorro(db)
        )
        if total_ahorrado > Decimal("0.00") and total_ahorrado > patrimonio_nuevo:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "La transferencia hacia una cuenta excluida del patrimonio "
                    "dejaría tus ahorros reservados sin respaldo suficiente."
                ),
            )

    datos = transferencia_in.model_dump(exclude_none=True)
    nueva_transferencia = models.Transferencia(**datos)
    db.add(nueva_transferencia)

    try:
        db.commit()
        db.refresh(nueva_transferencia)
        return nueva_transferencia
    except Exception:
        db.rollback()
        raise


def listar_transferencias(
    db: Session,
    cuenta_id: int | None = None,
    cuenta_origen_id: int | None = None,
    cuenta_destino_id: int | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[models.Transferencia]:
    desde_utc = schemas.normalizar_fecha_utc(fecha_desde)
    hasta_utc = schemas.normalizar_fecha_utc(fecha_hasta)

    if desde_utc and hasta_utc and desde_utc > hasta_utc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha 'fecha_desde' no puede ser posterior a 'fecha_hasta'.",
        )

    stmt = select(models.Transferencia)

    if cuenta_id is not None:
        stmt = stmt.where(
            or_(
                models.Transferencia.cuenta_origen_id == cuenta_id,
                models.Transferencia.cuenta_destino_id == cuenta_id,
            )
        )
    if cuenta_origen_id is not None:
        stmt = stmt.where(models.Transferencia.cuenta_origen_id == cuenta_origen_id)
    if cuenta_destino_id is not None:
        stmt = stmt.where(models.Transferencia.cuenta_destino_id == cuenta_destino_id)
    if desde_utc is not None:
        stmt = stmt.where(models.Transferencia.fecha >= desde_utc)
    if hasta_utc is not None:
        stmt = stmt.where(models.Transferencia.fecha <= hasta_utc)

    stmt = (
        stmt.order_by(
            models.Transferencia.fecha.desc(), models.Transferencia.id.desc()
        )
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def obtener_transferencia(
    db: Session, transferencia_id: int
) -> models.Transferencia:
    tr = db.get(models.Transferencia, transferencia_id)
    if not tr:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La transferencia con ID {transferencia_id} no existe.",
        )
    return tr


def actualizar_transferencia(
    db: Session, transferencia_id: int, transferencia_in: schemas.TransferenciaUpdate
) -> models.Transferencia:
    iniciar_transaccion_escritura(db)
    tr = obtener_transferencia(db, transferencia_id)
    datos = transferencia_in.model_dump(exclude_unset=True)

    nuevo_origen_id = datos.get("cuenta_origen_id", tr.cuenta_origen_id)
    nuevo_destino_id = datos.get("cuenta_destino_id", tr.cuenta_destino_id)
    nuevo_monto = datos.get("monto", tr.monto)

    if nuevo_origen_id == nuevo_destino_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta de origen y destino deben ser diferentes.",
        )

    cuenta_origen = db.get(models.Cuenta, nuevo_origen_id)
    if not cuenta_origen:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de origen no existe.",
        )

    cuenta_destino = db.get(models.Cuenta, nuevo_destino_id)
    if not cuenta_destino:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de destino no existe.",
        )

    if (cuenta_origen.moneda or "ARS").upper() != (cuenta_destino.moneda or "ARS").upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Las transferencias directas requieren cuentas en la misma moneda "
                f"(origen: {cuenta_origen.moneda}, destino: {cuenta_destino.moneda})."
            ),
        )

    origen_anterior = db.get(models.Cuenta, tr.cuenta_origen_id)
    destino_anterior = db.get(models.Cuenta, tr.cuenta_destino_id)

    deltas: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    deltas[tr.cuenta_origen_id] += tr.monto
    deltas[tr.cuenta_destino_id] -= tr.monto
    deltas[nuevo_origen_id] -= nuevo_monto
    deltas[nuevo_destino_id] += nuevo_monto

    aplicar_deltas_saldos(db, deltas)

    involucra_excluida = any(
        cta is not None and not cta.incluir_en_patrimonio
        for cta in (cuenta_origen, cuenta_destino, origen_anterior, destino_anterior)
    )
    if involucra_excluida:
        patrimonio_nuevo, total_ahorrado, _ = (
            ahorros_service.obtener_totales_patrimonio_y_ahorro(db)
        )
        if total_ahorrado > Decimal("0.00") and total_ahorrado > patrimonio_nuevo:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "La modificación dejaría tus ahorros reservados sin respaldo "
                    "suficiente en las cuentas incluidas en el patrimonio."
                ),
            )

    for campo, valor in datos.items():
        setattr(tr, campo, valor)

    try:
        db.commit()
        db.refresh(tr)
        return tr
    except Exception:
        db.rollback()
        raise


def eliminar_transferencia(db: Session, transferencia_id: int) -> None:
    tr = obtener_transferencia(db, transferencia_id)

    aplicar_deltas_saldos(
        db,
        {
            tr.cuenta_origen_id: tr.monto,
            tr.cuenta_destino_id: -tr.monto,
        },
    )
    db.delete(tr)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
