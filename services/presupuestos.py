# services/presupuestos.py
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas
from services.fechas import rango_mes_utc


def crear_presupuesto(
    db: Session, presupuesto_in: schemas.PresupuestoCreate
) -> models.Presupuesto:
    if not db.get(models.Categoria, presupuesto_in.categoria_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {presupuesto_in.categoria_id} no existe.",
        )

    nuevo_presupuesto = models.Presupuesto(**presupuesto_in.model_dump())
    db.add(nuevo_presupuesto)
    try:
        db.commit()
        db.refresh(nuevo_presupuesto)
        return nuevo_presupuesto
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un presupuesto para esta categoría en el mes indicado.",
        )


def listar_presupuestos(
    db: Session,
    mes_anio: str | None = None,
    categoria_id: int | None = None,
) -> list[models.Presupuesto]:
    stmt = select(models.Presupuesto)

    if mes_anio is not None:
        stmt = stmt.where(models.Presupuesto.mes_anio == mes_anio)
    if categoria_id is not None:
        stmt = stmt.where(models.Presupuesto.categoria_id == categoria_id)

    stmt = stmt.order_by(
        models.Presupuesto.mes_anio.desc(), models.Presupuesto.categoria_id.asc()
    )
    return list(db.scalars(stmt).all())


def obtener_presupuesto(db: Session, presupuesto_id: int) -> models.Presupuesto:
    presupuesto = db.get(models.Presupuesto, presupuesto_id)
    if not presupuesto:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El presupuesto con ID {presupuesto_id} no existe.",
        )
    return presupuesto


def actualizar_presupuesto(
    db: Session, presupuesto_id: int, presupuesto_in: schemas.PresupuestoUpdate
) -> models.Presupuesto:
    presupuesto = obtener_presupuesto(db, presupuesto_id)
    datos = presupuesto_in.model_dump(exclude_unset=True)

    nueva_categoria_id = datos.get("categoria_id", presupuesto.categoria_id)
    if nueva_categoria_id != presupuesto.categoria_id and not db.get(
        models.Categoria, nueva_categoria_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {nueva_categoria_id} no existe.",
        )

    for campo, valor in datos.items():
        setattr(presupuesto, campo, valor)

    try:
        db.commit()
        db.refresh(presupuesto)
        return presupuesto
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un presupuesto para esta categoría en el mes indicado.",
        )


def eliminar_presupuesto(db: Session, presupuesto_id: int) -> None:
    presupuesto = obtener_presupuesto(db, presupuesto_id)
    db.delete(presupuesto)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def obtener_resumen_presupuestos(
    db: Session, mes_anio: str
) -> list[schemas.PresupuestoEstadoResponse]:
    inicio, fin = rango_mes_utc(mes_anio)

    stmt = (
        select(
            models.Presupuesto,
            models.Categoria.nombre,
            func.coalesce(func.sum(models.Transaccion.monto), Decimal("0.00")),
        )
        .join(
            models.Categoria,
            models.Presupuesto.categoria_id == models.Categoria.id,
        )
        .outerjoin(
            models.Transaccion,
            and_(
                models.Transaccion.categoria_id == models.Presupuesto.categoria_id,
                models.Transaccion.tipo == "EGRESO",
                models.Transaccion.fecha >= inicio,
                models.Transaccion.fecha < fin,
            ),
        )
        .where(models.Presupuesto.mes_anio == mes_anio)
        .group_by(models.Presupuesto.id, models.Categoria.nombre)
        .order_by(models.Categoria.nombre.asc())
    )

    resultados = db.execute(stmt).all()
    resumen: list[schemas.PresupuestoEstadoResponse] = []

    for presupuesto, categoria_nombre, total_gastado in resultados:
        monto_gastado = Decimal(total_gastado).quantize(Decimal("0.01"))
        monto_limite = presupuesto.monto_limite.quantize(Decimal("0.01"))
        monto_disponible = (monto_limite - monto_gastado).quantize(Decimal("0.01"))
        porcentaje = (
            (monto_gastado / monto_limite) * Decimal("100")
        ).quantize(Decimal("0.01"))

        resumen.append(
            schemas.PresupuestoEstadoResponse(
                presupuesto_id=presupuesto.id,
                categoria_id=presupuesto.categoria_id,
                categoria_nombre=categoria_nombre,
                mes_anio=presupuesto.mes_anio,
                monto_limite=monto_limite,
                monto_gastado=monto_gastado,
                monto_disponible=monto_disponible,
                porcentaje_consumido=porcentaje,
                excedido=monto_gastado > monto_limite,
            )
        )

    return resumen
