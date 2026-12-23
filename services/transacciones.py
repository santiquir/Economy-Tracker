# services/transacciones.py
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
import schemas
from services import ahorros as ahorros_service
from services.saldos import aplicar_deltas_saldos, iniciar_transaccion_escritura


def _signo_monto(tipo: str, monto: Decimal) -> Decimal:
    return monto if tipo == "INGRESO" else -monto


def crear_transaccion(
    db: Session, transaccion_in: schemas.TransaccionCreate
) -> models.Transaccion:
    iniciar_transaccion_escritura(db)
    cuenta = db.get(models.Cuenta, transaccion_in.cuenta_id)
    if not cuenta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {transaccion_in.cuenta_id} no existe.",
        )

    if not db.get(models.Categoria, transaccion_in.categoria_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {transaccion_in.categoria_id} no existe.",
        )

    delta = _signo_monto(transaccion_in.tipo, transaccion_in.monto)
    aplicar_deltas_saldos(db, {transaccion_in.cuenta_id: delta})

    if cuenta.incluir_en_patrimonio:
        ahorros_service.verificar_o_absorber_deficit_ahorros(
            db,
            confirmar_uso_ahorros=transaccion_in.confirmar_uso_ahorros,
            motivo_operacion=transaccion_in.motivo,
            ahorro_origen_id=transaccion_in.ahorro_origen_id,
            fecha_operacion=transaccion_in.fecha,
        )

    datos_transaccion = transaccion_in.model_dump(
        exclude_none=True,
        exclude={"confirmar_uso_ahorros", "ahorro_origen_id"},
    )
    nueva_transaccion = models.Transaccion(**datos_transaccion)
    db.add(nueva_transaccion)

    try:
        db.commit()
        db.refresh(nueva_transaccion)
        return nueva_transaccion
    except Exception:
        db.rollback()
        raise


def listar_transacciones(
    db: Session,
    cuenta_id: int | None = None,
    categoria_id: int | None = None,
    tipo: Literal["INGRESO", "EGRESO"] | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[models.Transaccion]:
    desde_utc = schemas.normalizar_fecha_utc(fecha_desde)
    hasta_utc = schemas.normalizar_fecha_utc(fecha_hasta)

    if desde_utc and hasta_utc and desde_utc > hasta_utc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha 'fecha_desde' no puede ser posterior a 'fecha_hasta'.",
        )

    stmt = select(models.Transaccion)

    if cuenta_id is not None:
        stmt = stmt.where(models.Transaccion.cuenta_id == cuenta_id)
    if categoria_id is not None:
        stmt = stmt.where(models.Transaccion.categoria_id == categoria_id)
    if tipo is not None:
        stmt = stmt.where(models.Transaccion.tipo == tipo)
    if desde_utc is not None:
        stmt = stmt.where(models.Transaccion.fecha >= desde_utc)
    if hasta_utc is not None:
        stmt = stmt.where(models.Transaccion.fecha <= hasta_utc)

    stmt = (
        stmt.order_by(models.Transaccion.fecha.desc(), models.Transaccion.id.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def obtener_transaccion(db: Session, transaccion_id: int) -> models.Transaccion:
    tx = db.get(models.Transaccion, transaccion_id)
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La transacción con ID {transaccion_id} no existe.",
        )
    return tx


def actualizar_transaccion(
    db: Session, transaccion_id: int, transaccion_in: schemas.TransaccionUpdate
) -> models.Transaccion:
    iniciar_transaccion_escritura(db)
    tx = obtener_transaccion(db, transaccion_id)
    datos = transaccion_in.model_dump(exclude_unset=True)
    confirmar_uso = bool(datos.pop("confirmar_uso_ahorros", False))
    ahorro_origen_id = datos.pop("ahorro_origen_id", None)

    nuevo_cuenta_id = datos.get("cuenta_id", tx.cuenta_id)
    nuevo_categoria_id = datos.get("categoria_id", tx.categoria_id)
    nuevo_tipo = datos.get("tipo", tx.tipo)
    nuevo_monto = datos.get("monto", tx.monto)

    if nuevo_categoria_id != tx.categoria_id and not db.get(
        models.Categoria, nuevo_categoria_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {nuevo_categoria_id} no existe.",
        )

    cuenta_anterior = db.get(models.Cuenta, tx.cuenta_id)
    cuenta_nueva = (
        cuenta_anterior
        if nuevo_cuenta_id == tx.cuenta_id
        else db.get(models.Cuenta, nuevo_cuenta_id)
    )
    if not cuenta_nueva:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {nuevo_cuenta_id} no existe.",
        )

    deltas: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    deltas[tx.cuenta_id] -= _signo_monto(tx.tipo, tx.monto)
    deltas[nuevo_cuenta_id] += _signo_monto(nuevo_tipo, nuevo_monto)

    aplicar_deltas_saldos(db, deltas)

    afecta_patrimonio = bool(
        (cuenta_anterior and cuenta_anterior.incluir_en_patrimonio)
        or cuenta_nueva.incluir_en_patrimonio
    )
    if afecta_patrimonio:
        motivo_op = datos.get("motivo", tx.motivo)
        fecha_op = datos.get("fecha", tx.fecha)
        ahorros_service.verificar_o_absorber_deficit_ahorros(
            db,
            confirmar_uso_ahorros=confirmar_uso,
            motivo_operacion=f"Edición de movimiento ({motivo_op})",
            ahorro_origen_id=ahorro_origen_id,
            fecha_operacion=fecha_op,
        )

    for campo, valor in datos.items():
        setattr(tx, campo, valor)

    try:
        db.commit()
        db.refresh(tx)
        return tx
    except Exception:
        db.rollback()
        raise


def eliminar_transaccion(
    db: Session,
    transaccion_id: int,
    confirmar_uso_ahorros: bool = False,
    ahorro_origen_id: int | None = None,
) -> None:
    iniciar_transaccion_escritura(db)
    tx = obtener_transaccion(db, transaccion_id)
    cuenta = db.get(models.Cuenta, tx.cuenta_id)
    delta_reversion = -_signo_monto(tx.tipo, tx.monto)

    aplicar_deltas_saldos(db, {tx.cuenta_id: delta_reversion})
    if cuenta and cuenta.incluir_en_patrimonio:
        ahorros_service.verificar_o_absorber_deficit_ahorros(
            db,
            confirmar_uso_ahorros=confirmar_uso_ahorros,
            motivo_operacion=f"Eliminación de movimiento ({tx.motivo})",
            ahorro_origen_id=ahorro_origen_id,
        )
    db.delete(tx)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
