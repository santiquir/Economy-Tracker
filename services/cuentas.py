# services/cuentas.py
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas
from services import ahorros as ahorros_service
from services import divisas as divisas_service
from services.saldos import iniciar_transaccion_escritura


def _serializar_cuenta_response(
    cuenta: models.Cuenta,
    valuacion: tuple[Decimal | None, Decimal | None, schemas.OrigenValuacionCuentaLiteral],
) -> schemas.CuentaResponse:
    tasa_ars, saldo_eq_ars, origen = valuacion
    return schemas.CuentaResponse(
        id=cuenta.id,
        nombre=cuenta.nombre,
        tipo=cuenta.tipo,
        moneda=cuenta.moneda,  # type: ignore[arg-type]
        referencia_cotizacion=cuenta.referencia_cotizacion,  # type: ignore[arg-type]
        incluir_en_patrimonio=bool(cuenta.incluir_en_patrimonio),
        saldo_actual=Decimal(str(cuenta.saldo_actual)).quantize(Decimal("0.01")),
        tasa_ars=tasa_ars,
        saldo_equivalente_ars=saldo_eq_ars,
        origen_cotizacion=origen,
    )


def _serializar_lista_cuentas(
    cuentas: list[models.Cuenta],
    *,
    forzar_cotizacion: bool = False,
) -> list[schemas.CuentaResponse]:
    if not cuentas:
        return []
    valuaciones = divisas_service.valuar_coleccion_cuentas(
        cuentas, forzar_cotizacion=forzar_cotizacion
    )
    return [
        _serializar_cuenta_response(
            c, valuaciones.get(c.id, (None, None, "sin_datos"))
        )
        for c in cuentas
    ]


def crear_cuenta(
    db: Session, cuenta_in: schemas.CuentaCreate
) -> schemas.CuentaResponse:
    datos = cuenta_in.model_dump()
    moneda_norm, ref_norm = schemas.normalizar_moneda_y_referencia(
        datos["moneda"], datos.get("referencia_cotizacion")
    )
    datos["moneda"] = moneda_norm
    datos["referencia_cotizacion"] = ref_norm

    nueva_cuenta = models.Cuenta(**datos)
    db.add(nueva_cuenta)
    try:
        db.commit()
        db.refresh(nueva_cuenta)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta con ese nombre.",
        )
    return _serializar_lista_cuentas([nueva_cuenta])[0]


def listar_cuentas(
    db: Session, *, forzar_cotizacion: bool = False
) -> list[schemas.CuentaResponse]:
    stmt = select(models.Cuenta).order_by(models.Cuenta.id.asc())
    cuentas = list(db.scalars(stmt).all())
    return _serializar_lista_cuentas(cuentas, forzar_cotizacion=forzar_cotizacion)


def _obtener_cuenta_orm(db: Session, cuenta_id: int) -> models.Cuenta:
    cuenta = db.get(models.Cuenta, cuenta_id)
    if not cuenta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {cuenta_id} no existe.",
        )
    return cuenta


def obtener_cuenta(
    db: Session, cuenta_id: int, *, forzar_cotizacion: bool = False
) -> schemas.CuentaResponse:
    cuenta = _obtener_cuenta_orm(db, cuenta_id)
    return _serializar_lista_cuentas([cuenta], forzar_cotizacion=forzar_cotizacion)[0]


def actualizar_cuenta(
    db: Session, cuenta_id: int, cuenta_in: schemas.CuentaUpdate
) -> schemas.CuentaResponse:
    iniciar_transaccion_escritura(db)
    cuenta = _obtener_cuenta_orm(db, cuenta_id)
    datos = cuenta_in.model_dump(exclude_unset=True)

    if "moneda" in datos or "referencia_cotizacion" in datos:
        nueva_moneda = datos.get("moneda", cuenta.moneda)
        nueva_ref = (
            datos["referencia_cotizacion"]
            if "referencia_cotizacion" in datos
            else cuenta.referencia_cotizacion
        )
        try:
            moneda_norm, ref_norm = schemas.normalizar_moneda_y_referencia(
                nueva_moneda, nueva_ref
            )
        except ValueError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        datos["moneda"] = moneda_norm
        datos["referencia_cotizacion"] = ref_norm

    for campo, valor in datos.items():
        setattr(cuenta, campo, valor)

    try:
        db.flush()
        patrimonio_nuevo, total_ahorrado, _ = (
            ahorros_service.obtener_totales_patrimonio_y_ahorro(db)
        )
        if total_ahorrado > Decimal("0.00") and total_ahorrado > patrimonio_nuevo:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No se puede aplicar el cambio porque el patrimonio incluido restante "
                    "quedaría por debajo de tus ahorros reservados. "
                    "Retirá o liberá primero ese monto en Ahorros."
                ),
            )
        db.commit()
        db.refresh(cuenta)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta con ese nombre.",
        )

    return _serializar_lista_cuentas([cuenta])[0]


def eliminar_cuenta(db: Session, cuenta_id: int) -> None:
    iniciar_transaccion_escritura(db)
    cuenta = _obtener_cuenta_orm(db, cuenta_id)
    if cuenta.incluir_en_patrimonio:
        total_ahorrado = Decimal(
            str(
                db.scalar(select(func.coalesce(func.sum(models.Ahorro.monto_actual), 0)))
                or 0
            )
        )
        if total_ahorrado > Decimal("0.00"):
            cuentas_restantes = list(
                db.scalars(
                    select(models.Cuenta)
                    .where(models.Cuenta.incluir_en_patrimonio.is_(True))
                    .where(models.Cuenta.id != cuenta.id)
                ).all()
            )
            if not cuentas_restantes:
                patrimonio_restante = Decimal("0.00")
            elif all((c.moneda or "ARS").upper() == "ARS" for c in cuentas_restantes):
                patrimonio_restante = sum(
                    (Decimal(str(c.saldo_actual or 0)) for c in cuentas_restantes),
                    start=Decimal("0.00"),
                )
            else:
                vals = divisas_service.valuar_coleccion_cuentas(cuentas_restantes)
                patrimonio_restante = sum(
                    (
                        vals[c.id][1]
                        for c in cuentas_restantes
                        if vals.get(c.id, (None, None, "sin_datos"))[1] is not None
                    ),
                    start=Decimal("0.00"),
                )
            if total_ahorrado > patrimonio_restante:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "No se puede eliminar la cuenta porque su saldo respalda tus ahorros reservados. "
                        "Retirá o liberá primero ese monto en Ahorros."
                    ),
                )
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
