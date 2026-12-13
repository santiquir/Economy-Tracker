# services/cuentas.py
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas


def crear_cuenta(db: Session, cuenta_in: schemas.CuentaCreate) -> models.Cuenta:
    nueva_cuenta = models.Cuenta(**cuenta_in.model_dump())
    db.add(nueva_cuenta)
    try:
        db.commit()
        db.refresh(nueva_cuenta)
        return nueva_cuenta
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta con ese nombre.",
        )


def listar_cuentas(db: Session) -> list[models.Cuenta]:
    stmt = select(models.Cuenta).order_by(models.Cuenta.id.asc())
    return list(db.scalars(stmt).all())


def obtener_cuenta(db: Session, cuenta_id: int) -> models.Cuenta:
    cuenta = db.get(models.Cuenta, cuenta_id)
    if not cuenta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {cuenta_id} no existe.",
        )
    return cuenta


def actualizar_cuenta(
    db: Session, cuenta_id: int, cuenta_in: schemas.CuentaUpdate
) -> models.Cuenta:
    cuenta = obtener_cuenta(db, cuenta_id)
    datos = cuenta_in.model_dump(exclude_unset=True)
    for campo, valor in datos.items():
        setattr(cuenta, campo, valor)

    try:
        db.commit()
        db.refresh(cuenta)
        return cuenta
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta con ese nombre.",
        )


def eliminar_cuenta(db: Session, cuenta_id: int) -> None:
    cuenta = obtener_cuenta(db, cuenta_id)
    db.delete(cuenta)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar la cuenta porque tiene "
                "transacciones o transferencias asociadas."
            ),
        )
