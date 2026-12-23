# services/ahorros.py
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas
from services import divisas as divisas_service
from services.fechas import mes_actual_utc, rango_mes_utc
from services.saldos import MAX_SALDO, iniciar_transaccion_escritura

CENTAVO = Decimal("0.01")
CERO = Decimal("0.00")
CIEN = Decimal("100.00")


def _a_moneda(valor: Decimal | int | float | None) -> Decimal:
    if valor is None:
        return CERO
    return Decimal(str(valor)).quantize(CENTAVO)


def obtener_totales_patrimonio_y_ahorro(
    db: Session,
) -> tuple[Decimal, Decimal, Decimal]:
    """Devuelve (patrimonio_total, total_ahorrado, saldo_libre_disponible) en ARS."""
    cuentas_incluidas = list(
        db.scalars(
            select(models.Cuenta).where(models.Cuenta.incluir_en_patrimonio.is_(True))
        ).all()
    )
    if not cuentas_incluidas:
        patrimonio = CERO
    elif all((c.moneda or "ARS").upper() == "ARS" for c in cuentas_incluidas):
        patrimonio = sum(
            (_a_moneda(c.saldo_actual) for c in cuentas_incluidas),
            start=CERO,
        ).quantize(CENTAVO)
    else:
        valuaciones = divisas_service.valuar_coleccion_cuentas(cuentas_incluidas)
        patrimonio = sum(
            (
                valuaciones[c.id][1]
                for c in cuentas_incluidas
                if valuaciones.get(c.id, (None, None, "sin_datos"))[1] is not None
            ),
            start=CERO,
        ).quantize(CENTAVO)

    total_ahorrado = _a_moneda(
        db.scalar(select(func.coalesce(func.sum(models.Ahorro.monto_actual), 0)))
    )
    saldo_libre = max(CERO, (patrimonio - total_ahorrado).quantize(CENTAVO))
    return patrimonio, total_ahorrado, saldo_libre


def _listar_hitos_ordenados(
    db: Session, ahorro_id: int
) -> list[models.HitoAhorro]:
    stmt = (
        select(models.HitoAhorro)
        .where(models.HitoAhorro.ahorro_id == ahorro_id)
        .order_by(models.HitoAhorro.monto_hito.asc(), models.HitoAhorro.id.asc())
    )
    return list(db.scalars(stmt).all())


def _sincronizar_hitos_ahorro(
    db: Session,
    ahorro: models.Ahorro,
    fecha_ref: datetime | None = None,
) -> list[str]:
    """Actualiza el estado alcanzado_en de cada hito según el monto_actual del ahorro."""
    ahora = fecha_ref or datetime.now(timezone.utc)
    monto_act = _a_moneda(ahorro.monto_actual)
    recien_alcanzados: list[str] = []

    for hito in _listar_hitos_ordenados(db, ahorro.id):
        if monto_act >= _a_moneda(hito.monto_hito):
            if hito.alcanzado_en is None:
                hito.alcanzado_en = ahora
                recien_alcanzados.append(hito.titulo)
        else:
            if hito.alcanzado_en is not None:
                hito.alcanzado_en = None

    return recien_alcanzados


def _construir_hito_response(
    hito: models.HitoAhorro, monto_actual: Decimal
) -> schemas.HitoAhorroResponse:
    alcanzado = monto_actual >= _a_moneda(hito.monto_hito)
    return schemas.HitoAhorroResponse(
        id=hito.id,
        ahorro_id=hito.ahorro_id,
        titulo=hito.titulo,
        monto_hito=_a_moneda(hito.monto_hito),
        alcanzado=alcanzado,
        alcanzado_en=hito.alcanzado_en if alcanzado else None,
    )


def _construir_resumen_ahorro(
    ahorro: models.Ahorro,
    hitos_ordenados: list[models.HitoAhorro],
) -> schemas.AhorroResumenItem:
    monto_act = _a_moneda(ahorro.monto_actual)
    tiene_meta = ahorro.monto_objetivo is not None
    monto_obj = _a_moneda(ahorro.monto_objetivo) if tiene_meta else None

    porcentaje_progreso: Decimal | None = None
    monto_faltante_meta: Decimal | None = None
    completado = False
    if monto_obj is not None and monto_obj > CERO:
        porcentaje_progreso = min(
            CIEN, ((monto_act / monto_obj) * CIEN).quantize(CENTAVO)
        )
        monto_faltante_meta = max(CERO, (monto_obj - monto_act).quantize(CENTAVO))
        completado = monto_act >= monto_obj

    hitos_totales = len(hitos_ordenados)
    hitos_alcanzados = sum(
        1 for h in hitos_ordenados if monto_act >= _a_moneda(h.monto_hito)
    )

    proximo = next(
        (h for h in hitos_ordenados if monto_act < _a_moneda(h.monto_hito)),
        None,
    )
    proximo_titulo: str | None = None
    proximo_monto: Decimal | None = None
    faltante_proximo: Decimal | None = None
    porcentaje_proximo: Decimal | None = None
    if proximo is not None:
        proximo_titulo = proximo.titulo
        proximo_monto = _a_moneda(proximo.monto_hito)
        faltante_proximo = max(CERO, (proximo_monto - monto_act).quantize(CENTAVO))
        porcentaje_proximo = min(
            CIEN, ((monto_act / proximo_monto) * CIEN).quantize(CENTAVO)
        )

    return schemas.AhorroResumenItem(
        id=ahorro.id,
        nombre=ahorro.nombre,
        descripcion=ahorro.descripcion,
        icono=ahorro.icono,
        color=ahorro.color,
        tiene_meta=tiene_meta,
        monto_actual=monto_act,
        monto_objetivo=monto_obj,
        porcentaje_progreso=porcentaje_progreso,
        monto_faltante_meta=monto_faltante_meta,
        completado=completado,
        hitos_totales=hitos_totales,
        hitos_alcanzados=hitos_alcanzados,
        proximo_hito_titulo=proximo_titulo,
        proximo_hito_monto=proximo_monto,
        monto_faltante_proximo_hito=faltante_proximo,
        porcentaje_proximo_hito=porcentaje_proximo,
        creado_en=ahorro.creado_en,
    )


def _construir_detalle_ahorro(
    db: Session, ahorro: models.Ahorro
) -> schemas.AhorroDetalleResponse:
    hitos = _listar_hitos_ordenados(db, ahorro.id)
    resumen = _construir_resumen_ahorro(ahorro, hitos)
    monto_act = _a_moneda(ahorro.monto_actual)
    return schemas.AhorroDetalleResponse(
        **resumen.model_dump(),
        hitos=[_construir_hito_response(h, monto_act) for h in hitos],
    )


def _generar_hitos_iniciales(
    ahorro_in: schemas.AhorroCreate,
) -> list[tuple[str, Decimal]]:
    if ahorro_in.hitos:
        return [(h.titulo, _a_moneda(h.monto_hito)) for h in ahorro_in.hitos]

    if not ahorro_in.generar_hitos_automaticos:
        return []

    if ahorro_in.monto_objetivo is not None:
        obj = _a_moneda(ahorro_in.monto_objetivo)
        generados: list[tuple[str, Decimal]] = []
        vistos: set[Decimal] = set()
        for pct, etiqueta in (
            (Decimal("0.25"), "25% de la meta"),
            (Decimal("0.50"), "Mitad de camino (50%)"),
            (Decimal("0.75"), "Último tramo (75%)"),
            (Decimal("1.00"), "Meta cumplida (100%)"),
        ):
            val = (obj * pct).quantize(CENTAVO)
            if val > CERO and val not in vistos:
                vistos.add(val)
                generados.append((etiqueta, val))
        return generados

    return [
        ("Primer paso", Decimal("50000.00")),
        ("Base firme", Decimal("150000.00")),
        ("Colchón sólido", Decimal("300000.00")),
        ("Medio millón", Decimal("500000.00")),
        ("Primer millón", Decimal("1000000.00")),
    ]


def crear_ahorro(
    db: Session, ahorro_in: schemas.AhorroCreate
) -> schemas.AhorroDetalleResponse:
    iniciar_transaccion_escritura(db)
    deposito_inicial = _a_moneda(ahorro_in.deposito_inicial)
    if deposito_inicial > CERO:
        _, _, saldo_libre = obtener_totales_patrimonio_y_ahorro(db)
        if deposito_inicial > saldo_libre:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Saldo libre insuficiente para el depósito inicial. "
                    f"Disponible fuera de ahorros: {saldo_libre}."
                ),
            )

    ahora = datetime.now(timezone.utc)
    nuevo = models.Ahorro(
        nombre=ahorro_in.nombre,
        descripcion=ahorro_in.descripcion,
        icono=ahorro_in.icono,
        color=ahorro_in.color,
        monto_objetivo=(
            _a_moneda(ahorro_in.monto_objetivo)
            if ahorro_in.monto_objetivo is not None
            else None
        ),
        monto_actual=deposito_inicial,
        creado_en=ahora,
    )
    db.add(nuevo)

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un ahorro con ese nombre.",
        )

    for titulo_h, monto_h in _generar_hitos_iniciales(ahorro_in):
        alcanzado = ahora if deposito_inicial >= monto_h else None
        db.add(
            models.HitoAhorro(
                ahorro_id=nuevo.id,
                titulo=titulo_h,
                monto_hito=monto_h,
                alcanzado_en=alcanzado,
            )
        )

    if deposito_inicial > CERO:
        db.add(
            models.MovimientoAhorro(
                ahorro_id=nuevo.id,
                fecha=ahora,
                tipo="DEPOSITO",
                monto=deposito_inicial,
                motivo="Depósito inicial",
            )
        )

    try:
        if deposito_inicial > CERO:
            patrimonio, total_ahorrado, _ = obtener_totales_patrimonio_y_ahorro(db)
            if total_ahorrado > patrimonio:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="El ahorro total no puede superar tu patrimonio actual.",
                )
        db.commit()
        db.refresh(nuevo)
        return _construir_detalle_ahorro(db, nuevo)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un ahorro con ese nombre.",
        )


def _obtener_ahorro_orm(db: Session, ahorro_id: int) -> models.Ahorro:
    ahorro = db.get(models.Ahorro, ahorro_id)
    if not ahorro:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El ahorro con ID {ahorro_id} no existe.",
        )
    return ahorro


def listar_ahorros(db: Session) -> list[schemas.AhorroDetalleResponse]:
    ahorros = list(
        db.scalars(select(models.Ahorro).order_by(models.Ahorro.id.asc())).all()
    )
    if not ahorros:
        return []
    hitos_todos = list(
        db.scalars(
            select(models.HitoAhorro).order_by(
                models.HitoAhorro.monto_hito.asc(), models.HitoAhorro.id.asc()
            )
        ).all()
    )
    por_ahorro: dict[int, list[models.HitoAhorro]] = {a.id: [] for a in ahorros}
    for h in hitos_todos:
        if h.ahorro_id in por_ahorro:
            por_ahorro[h.ahorro_id].append(h)

    resultado: list[schemas.AhorroDetalleResponse] = []
    for a in ahorros:
        hitos = por_ahorro[a.id]
        resumen = _construir_resumen_ahorro(a, hitos)
        monto_act = _a_moneda(a.monto_actual)
        resultado.append(
            schemas.AhorroDetalleResponse(
                **resumen.model_dump(),
                hitos=[_construir_hito_response(h, monto_act) for h in hitos],
            )
        )
    return resultado


def obtener_ahorro(
    db: Session, ahorro_id: int
) -> schemas.AhorroDetalleResponse:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    return _construir_detalle_ahorro(db, ahorro)


def actualizar_ahorro(
    db: Session, ahorro_id: int, ahorro_in: schemas.AhorroUpdate
) -> schemas.AhorroDetalleResponse:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    datos = ahorro_in.model_dump(exclude_unset=True)
    quitar_meta = bool(datos.pop("quitar_meta", False))

    for campo, valor in datos.items():
        if campo == "monto_objetivo":
            ahorro.monto_objetivo = _a_moneda(valor) if valor is not None else None
        else:
            setattr(ahorro, campo, valor)

    if quitar_meta:
        ahorro.monto_objetivo = None

    try:
        db.commit()
        db.refresh(ahorro)
        return _construir_detalle_ahorro(db, ahorro)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un ahorro con ese nombre.",
        )


def eliminar_ahorro(db: Session, ahorro_id: int) -> None:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    db.delete(ahorro)
    db.commit()


def listar_movimientos_ahorro(
    db: Session, ahorro_id: int, limit: int = 100
) -> list[models.MovimientoAhorro]:
    _obtener_ahorro_orm(db, ahorro_id)
    stmt = (
        select(models.MovimientoAhorro)
        .where(models.MovimientoAhorro.ahorro_id == ahorro_id)
        .order_by(
            models.MovimientoAhorro.fecha.desc(), models.MovimientoAhorro.id.desc()
        )
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def registrar_movimiento_ahorro(
    db: Session,
    ahorro_id: int,
    mov_in: schemas.MovimientoAhorroCreate,
) -> schemas.OperacionAhorroResponse:
    iniciar_transaccion_escritura(db)
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    nombre_ahorro = ahorro.nombre
    monto = _a_moneda(mov_in.monto)
    fecha_ef = mov_in.fecha or datetime.now(timezone.utc)

    if mov_in.tipo == "DEPOSITO":
        _, _, saldo_libre = obtener_totales_patrimonio_y_ahorro(db)
        if monto > saldo_libre:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Saldo libre insuficiente para depositar en este ahorro. "
                    f"Disponible fuera de ahorros: {saldo_libre}."
                ),
            )
        nuevo_expr = func.round(models.Ahorro.monto_actual + monto, 2)
        stmt = (
            update(models.Ahorro)
            .where(models.Ahorro.id == ahorro_id)
            .where(nuevo_expr <= MAX_SALDO)
            .values(monto_actual=nuevo_expr)
            .execution_options(synchronize_session=False)
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.rollback()
            existe = db.scalar(select(models.Ahorro.id).where(models.Ahorro.id == ahorro_id))
            if existe is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"El ahorro con ID {ahorro_id} no existe.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El saldo del ahorro excede el límite permitido.",
            )
    else:
        nuevo_expr = func.round(models.Ahorro.monto_actual - monto, 2)
        stmt = (
            update(models.Ahorro)
            .where(models.Ahorro.id == ahorro_id)
            .where(nuevo_expr >= 0)
            .values(monto_actual=nuevo_expr)
            .execution_options(synchronize_session=False)
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.rollback()
            saldo_disp = db.scalar(
                select(models.Ahorro.monto_actual).where(models.Ahorro.id == ahorro_id)
            )
            if saldo_disp is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"El ahorro con ID {ahorro_id} no existe.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Saldo insuficiente en el ahorro '{nombre_ahorro}'. "
                    f"Disponible: {_a_moneda(saldo_disp)}."
                ),
            )

    db.expire(ahorro)
    db.refresh(ahorro)

    patrimonio, total_ahorrado, saldo_libre_post = obtener_totales_patrimonio_y_ahorro(db)
    if total_ahorrado > patrimonio:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El total ahorrado no puede superar tu patrimonio disponible.",
        )

    mov = models.MovimientoAhorro(
        ahorro_id=ahorro_id,
        fecha=fecha_ef,
        tipo=mov_in.tipo,
        monto=monto,
        motivo=mov_in.motivo,
    )
    db.add(mov)
    recien_alcanzados = _sincronizar_hitos_ahorro(db, ahorro, fecha_ef)

    try:
        db.commit()
        db.refresh(mov)
        db.refresh(ahorro)
    except Exception:
        db.rollback()
        raise

    return schemas.OperacionAhorroResponse(
        ahorro=_construir_detalle_ahorro(db, ahorro),
        movimiento=schemas.MovimientoAhorroResponse.model_validate(mov),
        hitos_recien_alcanzados=recien_alcanzados,
        saldo_libre_disponible=saldo_libre_post,
    )


def agregar_hito_ahorro(
    db: Session, ahorro_id: int, hito_in: schemas.HitoAhorroInput
) -> schemas.AhorroDetalleResponse:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    cant_hitos = db.scalar(
        select(func.count(models.HitoAhorro.id)).where(
            models.HitoAhorro.ahorro_id == ahorro_id
        )
    )
    if (cant_hitos or 0) >= 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cada ahorro admite como máximo 30 hitos.",
        )
    monto_hito = _a_moneda(hito_in.monto_hito)
    ahora = datetime.now(timezone.utc)
    alcanzado = ahora if _a_moneda(ahorro.monto_actual) >= monto_hito else None

    db.add(
        models.HitoAhorro(
            ahorro_id=ahorro_id,
            titulo=hito_in.titulo,
            monto_hito=monto_hito,
            alcanzado_en=alcanzado,
        )
    )
    db.commit()
    db.refresh(ahorro)
    return _construir_detalle_ahorro(db, ahorro)


def actualizar_hito_ahorro(
    db: Session,
    ahorro_id: int,
    hito_id: int,
    hito_in: schemas.HitoAhorroUpdate,
) -> schemas.AhorroDetalleResponse:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    hito = db.get(models.HitoAhorro, hito_id)
    if not hito or hito.ahorro_id != ahorro_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El hito con ID {hito_id} no existe en este ahorro.",
        )

    datos = hito_in.model_dump(exclude_unset=True)
    for campo, valor in datos.items():
        if campo == "monto_hito":
            hito.monto_hito = _a_moneda(valor)
        else:
            setattr(hito, campo, valor)

    _sincronizar_hitos_ahorro(db, ahorro)
    db.commit()
    db.refresh(ahorro)
    return _construir_detalle_ahorro(db, ahorro)


def eliminar_hito_ahorro(
    db: Session, ahorro_id: int, hito_id: int
) -> schemas.AhorroDetalleResponse:
    ahorro = _obtener_ahorro_orm(db, ahorro_id)
    hito = db.get(models.HitoAhorro, hito_id)
    if not hito or hito.ahorro_id != ahorro_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El hito con ID {hito_id} no existe en este ahorro.",
        )

    db.delete(hito)
    db.commit()
    db.refresh(ahorro)
    return _construir_detalle_ahorro(db, ahorro)


def verificar_o_absorber_deficit_ahorros(
    db: Session,
    *,
    confirmar_uso_ahorros: bool,
    motivo_operacion: str,
    ahorro_origen_id: int | None = None,
    fecha_operacion: datetime | None = None,
) -> list[dict]:
    """
    Se invoca después de aplicar deltas sobre Cuenta y antes del commit final.
    Si total_ahorrado > patrimonio_resultante:
      - Sin confirmación: revierte la transacción pendiente y lanza HTTP 409 con
        código ADVERTENCIA_USO_AHORROS para que el usuario decida.
      - Con confirmación: descuenta el déficit de los ahorros (priorizando ahorro_origen_id,
        luego ahorros sin meta y luego el resto), registra USO_GASTO y sincroniza hitos.
    """
    nuevo_patrimonio, total_ahorrado, _ = obtener_totales_patrimonio_y_ahorro(db)
    if total_ahorrado <= nuevo_patrimonio:
        return []

    faltante = (total_ahorrado - nuevo_patrimonio).quantize(CENTAVO)
    ahorros_con_saldo = list(
        db.scalars(
            select(models.Ahorro)
            .where(models.Ahorro.monto_actual > 0)
            .order_by(models.Ahorro.id.asc())
        ).all()
    )

    if not confirmar_uso_ahorros:
        disponibles_payload = [
            {
                "id": a.id,
                "nombre": a.nombre,
                "icono": a.icono,
                "monto_actual": str(_a_moneda(a.monto_actual)),
                "tiene_meta": a.monto_objetivo is not None,
            }
            for a in ahorros_con_saldo
        ]
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "codigo": "ADVERTENCIA_USO_AHORROS",
                "mensaje": (
                    f"Esta operación supera tu saldo libre disponible y consumirá "
                    f"${faltante} de tus ahorros."
                ),
                "patrimonio_resultante": str(nuevo_patrimonio),
                "total_ahorrado": str(total_ahorrado),
                "saldo_libre_disponible": "0.00",
                "monto_faltante_ahorros": str(faltante),
                "ahorros_disponibles": disponibles_payload,
            },
        )

    if ahorro_origen_id is not None:
        preferido = db.get(models.Ahorro, ahorro_origen_id)
        if not preferido:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"El ahorro de origen con ID {ahorro_origen_id} no existe.",
            )

    sin_meta = sorted(
        [a for a in ahorros_con_saldo if a.monto_objetivo is None and a.id != ahorro_origen_id],
        key=lambda a: a.id,
        reverse=True,
    )
    con_meta = sorted(
        [a for a in ahorros_con_saldo if a.monto_objetivo is not None and a.id != ahorro_origen_id],
        key=lambda a: a.id,
        reverse=True,
    )
    orden_descuento: list[models.Ahorro] = []
    if ahorro_origen_id is not None:
        primero = next((a for a in ahorros_con_saldo if a.id == ahorro_origen_id), None)
        if primero is not None:
            orden_descuento.append(primero)
    orden_descuento.extend(sin_meta)
    orden_descuento.extend(con_meta)

    restante = faltante
    ahora = datetime.now(timezone.utc)
    fecha_mov = fecha_operacion or ahora
    motivo_uso = f"Gasto cubierto con ahorros: {motivo_operacion}".strip()[:255]
    afectados: list[dict] = []

    for ahorro in orden_descuento:
        if restante <= CERO:
            break
        saldo_a = _a_moneda(ahorro.monto_actual)
        if saldo_a <= CERO:
            continue
        descuento = min(saldo_a, restante).quantize(CENTAVO)
        nuevo_monto = (saldo_a - descuento).quantize(CENTAVO)

        stmt = (
            update(models.Ahorro)
            .where(models.Ahorro.id == ahorro.id)
            .where(models.Ahorro.monto_actual >= descuento)
            .values(monto_actual=nuevo_monto)
            .execution_options(synchronize_session=False)
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Conflicto concurrente al descontar saldo de ahorros. Reintentá la operación.",
            )
        db.expire(ahorro)
        db.refresh(ahorro)

        db.add(
            models.MovimientoAhorro(
                ahorro_id=ahorro.id,
                fecha=fecha_mov,
                tipo="USO_GASTO",
                monto=descuento,
                motivo=motivo_uso,
            )
        )
        _sincronizar_hitos_ahorro(db, ahorro, fecha_mov)
        restante = (restante - descuento).quantize(CENTAVO)
        afectados.append(
            {
                "ahorro_id": ahorro.id,
                "nombre": ahorro.nombre,
                "monto_descontado": str(descuento),
            }
        )

    return afectados


def obtener_resumen_ahorros(
    db: Session, mes_anio: str | None = None
) -> schemas.ResumenAhorrosDashboard:
    mes_efectivo = mes_anio or mes_actual_utc()
    inicio, fin = rango_mes_utc(mes_efectivo)

    patrimonio, total_ahorrado, saldo_libre = obtener_totales_patrimonio_y_ahorro(db)
    porcentaje_pat = (
        min(CIEN, ((total_ahorrado / patrimonio) * CIEN).quantize(CENTAVO))
        if patrimonio > CERO
        else CERO
    )

    ahorros_orm = list(
        db.scalars(select(models.Ahorro).order_by(models.Ahorro.id.asc())).all()
    )
    hitos_todos = list(
        db.scalars(
            select(models.HitoAhorro).order_by(
                models.HitoAhorro.monto_hito.asc(), models.HitoAhorro.id.asc()
            )
        ).all()
    )
    hitos_por_ahorro: dict[int, list[models.HitoAhorro]] = {a.id: [] for a in ahorros_orm}
    for h in hitos_todos:
        if h.ahorro_id in hitos_por_ahorro:
            hitos_por_ahorro[h.ahorro_id].append(h)

    detalle = [_construir_resumen_ahorro(a, hitos_por_ahorro[a.id]) for a in ahorros_orm]

    stmt_movs = (
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            models.MovimientoAhorro.tipo == "DEPOSITO",
                            models.MovimientoAhorro.monto,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            models.MovimientoAhorro.tipo == "RETIRO",
                            models.MovimientoAhorro.monto,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            models.MovimientoAhorro.tipo == "USO_GASTO",
                            models.MovimientoAhorro.monto,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (models.MovimientoAhorro.tipo == "USO_GASTO", 1),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .where(models.MovimientoAhorro.fecha >= inicio)
        .where(models.MovimientoAhorro.fecha < fin)
    )
    dep_mes, ret_mes, uso_mes, cant_alertas = db.execute(stmt_movs).one()

    return schemas.ResumenAhorrosDashboard(
        patrimonio_total=patrimonio,
        total_ahorrado=total_ahorrado,
        saldo_libre_disponible=saldo_libre,
        porcentaje_patrimonio_ahorrado=porcentaje_pat,
        cantidad_ahorros=len(detalle),
        cantidad_con_meta=sum(1 for d in detalle if d.tiene_meta),
        cantidad_sin_meta=sum(1 for d in detalle if not d.tiene_meta),
        cantidad_metas_completadas=sum(1 for d in detalle if d.completado),
        depositado_mes_periodo=_a_moneda(dep_mes),
        retirado_mes_periodo=_a_moneda(ret_mes),
        usado_por_gastos_mes_periodo=_a_moneda(uso_mes),
        cantidad_alertas_uso_ahorro_mes=int(cant_alertas or 0),
        detalle=detalle,
    )
