# services/saldos.py
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

import models


MAX_SALDO = Decimal("9999999999.99")


def iniciar_transaccion_escritura(db: Session) -> None:
    """Inicia transacción inmediata en SQLite para evitar deadlocks al escalar DEFERRED -> WRITE."""
    if not db.in_transaction() and db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def aplicar_deltas_saldos(db: Session, deltas: dict[int, Decimal]) -> None:
    """
    Aplica variaciones netas de saldo sobre una o más cuentas de forma atómica en SQL.
    Rechaza con HTTP 400 cualquier operación que deje saldo negativo o supere el máximo.
    """
    deltas_activos = [
        (cuenta_id, delta)
        for cuenta_id, delta in sorted(deltas.items())
        if delta != Decimal("0.00")
    ]
    if not deltas_activos:
        return

    # Verificar existencia de todas las cuentas involucradas antes de modificar saldos
    cuentas: dict[int, models.Cuenta] = {}
    for cuenta_id, _ in deltas_activos:
        cuenta = db.get(models.Cuenta, cuenta_id)
        if not cuenta:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"La cuenta con ID {cuenta_id} no existe.",
            )
        cuentas[cuenta_id] = cuenta

    for cuenta_id, delta in deltas_activos:
        cuenta = cuentas[cuenta_id]
        nombre_cuenta = cuenta.nombre
        nuevo_saldo_expr = func.round(models.Cuenta.saldo_actual + delta, 2)

        stmt = (
            update(models.Cuenta)
            .where(models.Cuenta.id == cuenta_id)
            .where(nuevo_saldo_expr >= 0)
            .where(nuevo_saldo_expr <= MAX_SALDO)
            .values(saldo_actual=nuevo_saldo_expr)
            .execution_options(synchronize_session=False)
        )
        result = db.execute(stmt)

        if result.rowcount != 1:
            db.rollback()
            saldo_disp = db.scalar(
                select(models.Cuenta.saldo_actual).where(models.Cuenta.id == cuenta_id)
            )
            if saldo_disp is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"La cuenta con ID {cuenta_id} no existe.",
                )
            if saldo_disp + delta < Decimal("0.00"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Saldo insuficiente en la cuenta '{nombre_cuenta}'. "
                        f"Saldo disponible: {saldo_disp}."
                    ),
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El saldo resultante en la cuenta '{nombre_cuenta}' "
                    "excede el límite permitido."
                ),
            )

        db.expire(cuenta)
