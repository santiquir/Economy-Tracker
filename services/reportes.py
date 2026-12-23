# services/reportes.py
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Literal
from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

import models
import schemas
from services import ahorros as ahorros_service
from services import divisas as divisas_service
from services import presupuestos as presupuestos_service
from services.fechas import desplazar_mes, mes_actual_utc, rango_mes_utc


CERO = Decimal("0.00")
CENTAVO = Decimal("0.01")
CIEN = Decimal("100")


def _a_moneda(valor: Decimal | int | float | str | None) -> Decimal:
    if valor is None:
        return CERO
    if isinstance(valor, Decimal):
        return valor.quantize(CENTAVO)
    return Decimal(str(valor)).quantize(CENTAVO)


def _calcular_porcentaje(parte: Decimal, total: Decimal) -> Decimal:
    if total == CERO:
        return CERO
    return ((parte / total) * CIEN).quantize(CENTAVO)


def _calcular_tasa_ahorro(ingresos: Decimal, balance_neto: Decimal) -> Decimal | None:
    if ingresos <= CERO:
        return None
    return ((balance_neto / ingresos) * CIEN).quantize(CENTAVO)


def _calcular_variacion_porcentual(
    actual: Decimal, anterior: Decimal
) -> Decimal | None:
    if anterior == CERO:
        return None
    return (((actual - anterior) / abs(anterior)) * CIEN).quantize(CENTAVO)


def _validar_cuenta_opcional(db: Session, cuenta_id: int | None) -> None:
    if cuenta_id is not None and not db.get(models.Cuenta, cuenta_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {cuenta_id} no existe.",
        )


def _resolver_periodo(
    mes_anio: str | None,
    fecha_desde: datetime | None,
    fecha_hasta: datetime | None,
) -> tuple[str | None, datetime, datetime, bool]:
    if mes_anio is not None and (fecha_desde is not None or fecha_hasta is not None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede combinar 'mes_anio' con 'fecha_desde' o 'fecha_hasta'.",
        )

    if fecha_desde is not None or fecha_hasta is not None:
        if fecha_desde is None or fecha_hasta is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Para filtrar por rango libre debe indicar tanto "
                    "'fecha_desde' como 'fecha_hasta'."
                ),
            )
        desde_utc = schemas.normalizar_fecha_utc(fecha_desde)
        hasta_utc = schemas.normalizar_fecha_utc(fecha_hasta)
        assert desde_utc is not None and hasta_utc is not None
        if desde_utc > hasta_utc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La fecha 'fecha_desde' no puede ser posterior a 'fecha_hasta'.",
            )
        return None, desde_utc, hasta_utc, True

    mes_efectivo = mes_anio or mes_actual_utc()
    inicio, fin = rango_mes_utc(mes_efectivo)
    return mes_efectivo, inicio, fin, False


def _aplicar_filtro_rango_fecha(stmt, inicio: datetime, fin: datetime, fin_inclusivo: bool):
    stmt = stmt.where(models.Transaccion.fecha >= inicio)
    if fin_inclusivo:
        return stmt.where(models.Transaccion.fecha <= fin)
    return stmt.where(models.Transaccion.fecha < fin)


def _obtener_contexto_cuentas_incluidas(
    db: Session,
) -> tuple[bool, dict[int, Decimal | None]]:
    """
    Retorna (todas_son_ars, mapa_tasas_por_cuenta_id) para cuentas con incluir_en_patrimonio=True.
    Si todas las cuentas incluidas son ARS, devuelve (True, {}) para usar fast-path SQL.
    """
    cuentas_incluidas = list(
        db.scalars(
            select(models.Cuenta).where(models.Cuenta.incluir_en_patrimonio.is_(True))
        ).all()
    )
    if not cuentas_incluidas or all(
        (c.moneda or "ARS").upper() == "ARS" for c in cuentas_incluidas
    ):
        return True, {}

    vals = divisas_service.valuar_coleccion_cuentas(cuentas_incluidas)
    mapa = {
        c.id: vals.get(c.id, (None, None, "sin_datos"))[0]
        for c in cuentas_incluidas
    }
    return False, mapa


def _totales_flujo_rango(
    db: Session,
    inicio: datetime,
    fin: datetime,
    fin_inclusivo: bool,
    cuenta_id: int | None,
    *,
    ctx_incluidas: tuple[bool, dict[int, Decimal | None]] | None = None,
) -> tuple[Decimal, Decimal, int, int]:
    if cuenta_id is None:
        todas_ars, mapa_tasas = (
            ctx_incluidas
            if ctx_incluidas is not None
            else _obtener_contexto_cuentas_incluidas(db)
        )
        if not todas_ars:
            if not mapa_tasas:
                return CERO, CERO, 0, 0
            stmt_tx = select(
                models.Transaccion.tipo,
                models.Transaccion.monto,
                models.Transaccion.cuenta_id,
            ).where(models.Transaccion.cuenta_id.in_(list(mapa_tasas.keys())))
            stmt_tx = _aplicar_filtro_rango_fecha(stmt_tx, inicio, fin, fin_inclusivo)
            ing_total = CERO
            egr_total = CERO
            cant_ing = 0
            cant_egr = 0
            for tipo_tx, monto_tx, cta_id in db.execute(stmt_tx).all():
                tasa = mapa_tasas.get(cta_id)
                if tasa is None:
                    continue
                monto_ars = (_a_moneda(monto_tx) * tasa).quantize(CENTAVO)
                if tipo_tx == "INGRESO":
                    ing_total += monto_ars
                    cant_ing += 1
                else:
                    egr_total += monto_ars
                    cant_egr += 1
            return ing_total.quantize(CENTAVO), egr_total.quantize(CENTAVO), cant_ing, cant_egr

    stmt = select(
        func.coalesce(
            func.sum(
                case(
                    (models.Transaccion.tipo == "INGRESO", models.Transaccion.monto),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (models.Transaccion.tipo == "EGRESO", models.Transaccion.monto),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(case((models.Transaccion.tipo == "INGRESO", 1), else_=0)),
            0,
        ),
        func.coalesce(
            func.sum(case((models.Transaccion.tipo == "EGRESO", 1), else_=0)),
            0,
        ),
    )
    stmt = _aplicar_filtro_rango_fecha(stmt, inicio, fin, fin_inclusivo)
    if cuenta_id is not None:
        stmt = stmt.where(models.Transaccion.cuenta_id == cuenta_id)
    else:
        stmt = stmt.join(
            models.Cuenta, models.Transaccion.cuenta_id == models.Cuenta.id
        ).where(models.Cuenta.incluir_en_patrimonio.is_(True))

    ing_raw, egr_raw, cant_ing, cant_egr = db.execute(stmt).one()
    return (
        _a_moneda(ing_raw),
        _a_moneda(egr_raw),
        int(cant_ing),
        int(cant_egr),
    )


def obtener_patrimonio(
    db: Session, *, forzar_cotizacion: bool = False
) -> schemas.PatrimonioResponse:
    stmt = select(models.Cuenta).order_by(
        models.Cuenta.saldo_actual.desc(), models.Cuenta.id.asc()
    )
    cuentas = list(db.scalars(stmt).all())
    valuaciones = divisas_service.valuar_coleccion_cuentas(
        cuentas, forzar_cotizacion=forzar_cotizacion
    )

    patrimonio_total = CERO
    total_excluido_ars = CERO
    cantidad_incluidas = 0
    cantidad_excluidas = 0
    cotizacion_pendiente = False

    datos_cuentas = []
    for c in cuentas:
        saldo = _a_moneda(c.saldo_actual)
        tasa_ars, saldo_eq_ars, origen = valuaciones.get(
            c.id, (None, None, "sin_datos")
        )
        incluida = bool(c.incluir_en_patrimonio)
        if incluida:
            cantidad_incluidas += 1
            if saldo_eq_ars is not None:
                patrimonio_total += saldo_eq_ars
            else:
                cotizacion_pendiente = True
        else:
            cantidad_excluidas += 1
            if saldo_eq_ars is not None:
                total_excluido_ars += saldo_eq_ars
        datos_cuentas.append((c, saldo, tasa_ars, saldo_eq_ars, origen, incluida))

    patrimonio_total = patrimonio_total.quantize(CENTAVO)
    total_excluido_ars = total_excluido_ars.quantize(CENTAVO)

    datos_cuentas.sort(
        key=lambda tup: (
            0 if tup[5] else 1,
            -(tup[3] if tup[3] is not None else tup[1]),
            tup[0].id,
        )
    )

    items_cuentas: list[schemas.CuentaPatrimonioItem] = []
    agrupado_tipo: dict[str, list[Decimal]] = defaultdict(list)

    for c, saldo, tasa_ars, saldo_eq_ars, origen, incluida in datos_cuentas:
        if incluida and saldo_eq_ars is not None:
            porcentaje = _calcular_porcentaje(saldo_eq_ars, patrimonio_total)
            agrupado_tipo[c.tipo].append(saldo_eq_ars)
        else:
            porcentaje = CERO

        items_cuentas.append(
            schemas.CuentaPatrimonioItem(
                id=c.id,
                nombre=c.nombre,
                tipo=c.tipo,
                moneda=c.moneda,  # type: ignore[arg-type]
                referencia_cotizacion=c.referencia_cotizacion,  # type: ignore[arg-type]
                incluir_en_patrimonio=incluida,
                saldo_actual=saldo,
                tasa_ars=tasa_ars,
                saldo_equivalente_ars=saldo_eq_ars,
                origen_cotizacion=origen,
                porcentaje_total=porcentaje,
            )
        )

    items_tipo: list[schemas.TipoCuentaPatrimonioItem] = []
    for tipo, saldos in agrupado_tipo.items():
        saldo_tipo = sum(saldos, start=CERO).quantize(CENTAVO)
        items_tipo.append(
            schemas.TipoCuentaPatrimonioItem(
                tipo=tipo,
                cantidad_cuentas=len(saldos),
                saldo_total=saldo_tipo,
                porcentaje_total=_calcular_porcentaje(saldo_tipo, patrimonio_total),
            )
        )

    items_tipo.sort(key=lambda item: (-item.saldo_total, item.tipo))

    return schemas.PatrimonioResponse(
        patrimonio_total=patrimonio_total,
        cantidad_cuentas=len(cuentas),
        cantidad_cuentas_incluidas=cantidad_incluidas,
        cantidad_cuentas_excluidas=cantidad_excluidas,
        total_excluido_ars=total_excluido_ars,
        cotizacion_pendiente=cotizacion_pendiente,
        cuentas=items_cuentas,
        por_tipo=items_tipo,
    )


def obtener_flujo_periodo(
    db: Session,
    mes_anio: str | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    cuenta_id: int | None = None,
) -> schemas.FlujoPeriodoResponse:
    _validar_cuenta_opcional(db, cuenta_id)
    mes_efectivo, inicio, fin, fin_inclusivo = _resolver_periodo(
        mes_anio, fecha_desde, fecha_hasta
    )

    ctx_incluidas = (
        _obtener_contexto_cuentas_incluidas(db) if cuenta_id is None else None
    )
    ingresos, egresos, cant_ing, cant_egr = _totales_flujo_rango(
        db, inicio, fin, fin_inclusivo, cuenta_id, ctx_incluidas=ctx_incluidas
    )
    balance_neto = (ingresos - egresos).quantize(CENTAVO)
    tasa_actual = _calcular_tasa_ahorro(ingresos, balance_neto)

    comparacion: schemas.ComparacionMensualResponse | None = None
    if mes_efectivo is not None:
        mes_anterior = desplazar_mes(mes_efectivo, -1)
        ini_ant, fin_ant = rango_mes_utc(mes_anterior)
        ing_ant, egr_ant, _, _ = _totales_flujo_rango(
            db, ini_ant, fin_ant, False, cuenta_id, ctx_incluidas=ctx_incluidas
        )
        bal_ant = (ing_ant - egr_ant).quantize(CENTAVO)
        tasa_ant = _calcular_tasa_ahorro(ing_ant, bal_ant)

        diferencia_tasa: Decimal | None = None
        if tasa_actual is not None and tasa_ant is not None:
            diferencia_tasa = (tasa_actual - tasa_ant).quantize(CENTAVO)

        comparacion = schemas.ComparacionMensualResponse(
            mes_anterior=mes_anterior,
            ingresos_mes_anterior=ing_ant,
            egresos_mes_anterior=egr_ant,
            balance_mes_anterior=bal_ant,
            diferencia_ingresos=(ingresos - ing_ant).quantize(CENTAVO),
            diferencia_egresos=(egresos - egr_ant).quantize(CENTAVO),
            diferencia_balance=(balance_neto - bal_ant).quantize(CENTAVO),
            variacion_ingresos_porcentaje=_calcular_variacion_porcentual(
                ingresos, ing_ant
            ),
            variacion_egresos_porcentaje=_calcular_variacion_porcentual(
                egresos, egr_ant
            ),
            variacion_balance_porcentaje=_calcular_variacion_porcentual(
                balance_neto, bal_ant
            ),
            diferencia_tasa_ahorro_puntos=diferencia_tasa,
        )

    return schemas.FlujoPeriodoResponse(
        mes_anio=mes_efectivo,
        fecha_inicio=inicio,
        fecha_fin=fin,
        cuenta_id=cuenta_id,
        ingresos_totales=ingresos,
        egresos_totales=egresos,
        balance_neto=balance_neto,
        cantidad_ingresos=cant_ing,
        cantidad_egresos=cant_egr,
        tasa_ahorro_porcentaje=tasa_actual,
        comparacion_mes_anterior=comparacion,
    )


def obtener_distribucion_categorias(
    db: Session,
    mes_anio: str | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    tipo: Literal["EGRESO", "INGRESO"] = "EGRESO",
    cuenta_id: int | None = None,
) -> schemas.DistribucionCategoriasResponse:
    _validar_cuenta_opcional(db, cuenta_id)
    mes_efectivo, inicio, fin, fin_inclusivo = _resolver_periodo(
        mes_anio, fecha_desde, fecha_hasta
    )

    if cuenta_id is None:
        todas_ars, mapa_tasas = _obtener_contexto_cuentas_incluidas(db)
        if not todas_ars:
            acum: dict[int, list] = {}
            if mapa_tasas:
                stmt_py = (
                    select(
                        models.Categoria.id,
                        models.Categoria.nombre,
                        models.Transaccion.monto,
                        models.Transaccion.cuenta_id,
                    )
                    .join(
                        models.Categoria,
                        models.Transaccion.categoria_id == models.Categoria.id,
                    )
                    .where(models.Transaccion.tipo == tipo)
                    .where(models.Transaccion.cuenta_id.in_(list(mapa_tasas.keys())))
                )
                stmt_py = _aplicar_filtro_rango_fecha(stmt_py, inicio, fin, fin_inclusivo)
                for cat_id, cat_nombre, monto_tx, cta_id in db.execute(stmt_py).all():
                    tasa = mapa_tasas.get(cta_id)
                    if tasa is None:
                        continue
                    monto_ars = (_a_moneda(monto_tx) * tasa).quantize(CENTAVO)
                    if cat_id not in acum:
                        acum[cat_id] = [cat_nombre, CERO, 0]
                    acum[cat_id][1] += monto_ars
                    acum[cat_id][2] += 1
            filas = [
                (cat_id, data[0], data[1].quantize(CENTAVO), data[2])
                for cat_id, data in acum.items()
            ]
            filas.sort(key=lambda r: (-r[2], r[1]))
            total_periodo = sum((r[2] for r in filas), start=CERO).quantize(CENTAVO)
            cantidad_total = sum(r[3] for r in filas)
            categorias = [
                schemas.CategoriaDistribucionItem(
                    categoria_id=cat_id,
                    categoria_nombre=cat_nombre,
                    monto_total=monto,
                    cantidad_transacciones=cant,
                    porcentaje_total=_calcular_porcentaje(monto, total_periodo),
                )
                for cat_id, cat_nombre, monto, cant in filas
            ]
            return schemas.DistribucionCategoriasResponse(
                mes_anio=mes_efectivo,
                fecha_inicio=inicio,
                fecha_fin=fin,
                tipo=tipo,
                cuenta_id=cuenta_id,
                total_periodo=total_periodo,
                cantidad_transacciones=cantidad_total,
                categorias=categorias,
            )

    total_col = func.coalesce(func.sum(models.Transaccion.monto), 0).label("total")
    stmt = (
        select(
            models.Categoria.id,
            models.Categoria.nombre,
            total_col,
            func.count(models.Transaccion.id),
        )
        .join(
            models.Categoria,
            models.Transaccion.categoria_id == models.Categoria.id,
        )
        .where(models.Transaccion.tipo == tipo)
    )
    stmt = _aplicar_filtro_rango_fecha(stmt, inicio, fin, fin_inclusivo)
    if cuenta_id is not None:
        stmt = stmt.where(models.Transaccion.cuenta_id == cuenta_id)
    else:
        stmt = stmt.join(
            models.Cuenta, models.Transaccion.cuenta_id == models.Cuenta.id
        ).where(models.Cuenta.incluir_en_patrimonio.is_(True))

    stmt = stmt.group_by(models.Categoria.id, models.Categoria.nombre).order_by(
        total_col.desc(), models.Categoria.nombre.asc()
    )

    filas = db.execute(stmt).all()
    total_periodo = sum(
        (_a_moneda(monto) for _, _, monto, _ in filas),
        start=CERO,
    ).quantize(CENTAVO)
    cantidad_total = sum(int(cant) for _, _, _, cant in filas)

    categorias = [
        schemas.CategoriaDistribucionItem(
            categoria_id=cat_id,
            categoria_nombre=cat_nombre,
            monto_total=_a_moneda(monto),
            cantidad_transacciones=int(cant),
            porcentaje_total=_calcular_porcentaje(_a_moneda(monto), total_periodo),
        )
        for cat_id, cat_nombre, monto, cant in filas
    ]

    return schemas.DistribucionCategoriasResponse(
        mes_anio=mes_efectivo,
        fecha_inicio=inicio,
        fecha_fin=fin,
        tipo=tipo,
        cuenta_id=cuenta_id,
        total_periodo=total_periodo,
        cantidad_transacciones=cantidad_total,
        categorias=categorias,
    )


def obtener_evolucion_mensual(
    db: Session,
    meses: int = 6,
    mes_hasta: str | None = None,
    cuenta_id: int | None = None,
) -> schemas.EvolucionMensualResponse:
    _validar_cuenta_opcional(db, cuenta_id)

    mes_fin = mes_hasta or mes_actual_utc()
    lista_meses = [desplazar_mes(mes_fin, -i) for i in range(meses - 1, -1, -1)]
    mes_desde = lista_meses[0]

    inicio_global, _ = rango_mes_utc(mes_desde)
    _, fin_global = rango_mes_utc(mes_fin)

    por_mes: dict[str, tuple[Decimal, Decimal]] = {}
    usar_sql_evol = True
    if cuenta_id is None:
        todas_ars, mapa_tasas = _obtener_contexto_cuentas_incluidas(db)
        if not todas_ars:
            usar_sql_evol = False
            if mapa_tasas:
                acum_mes: dict[str, list[Decimal]] = defaultdict(lambda: [CERO, CERO])
                stmt_py = (
                    select(
                        func.strftime("%Y-%m", models.Transaccion.fecha),
                        models.Transaccion.tipo,
                        models.Transaccion.monto,
                        models.Transaccion.cuenta_id,
                    )
                    .where(models.Transaccion.fecha >= inicio_global)
                    .where(models.Transaccion.fecha < fin_global)
                    .where(models.Transaccion.cuenta_id.in_(list(mapa_tasas.keys())))
                )
                for mes_key, tipo_tx, monto_tx, cta_id in db.execute(stmt_py).all():
                    tasa = mapa_tasas.get(cta_id)
                    if tasa is None or mes_key is None:
                        continue
                    monto_ars = (_a_moneda(monto_tx) * tasa).quantize(CENTAVO)
                    if tipo_tx == "INGRESO":
                        acum_mes[mes_key][0] += monto_ars
                    else:
                        acum_mes[mes_key][1] += monto_ars
                por_mes = {
                    k: (v[0].quantize(CENTAVO), v[1].quantize(CENTAVO))
                    for k, v in acum_mes.items()
                }

    if usar_sql_evol:
        mes_col = func.strftime("%Y-%m", models.Transaccion.fecha).label("mes_anio")
        stmt = (
            select(
                mes_col,
                func.coalesce(
                    func.sum(
                        case(
                            (
                                models.Transaccion.tipo == "INGRESO",
                                models.Transaccion.monto,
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
                                models.Transaccion.tipo == "EGRESO",
                                models.Transaccion.monto,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .where(models.Transaccion.fecha >= inicio_global)
            .where(models.Transaccion.fecha < fin_global)
        )
        if cuenta_id is not None:
            stmt = stmt.where(models.Transaccion.cuenta_id == cuenta_id)
        else:
            stmt = stmt.join(
                models.Cuenta, models.Transaccion.cuenta_id == models.Cuenta.id
            ).where(models.Cuenta.incluir_en_patrimonio.is_(True))

        stmt = stmt.group_by(mes_col)

        por_mes = {
            mes_key: (_a_moneda(ing), _a_moneda(egr))
            for mes_key, ing, egr in db.execute(stmt).all()
        }

    serie: list[schemas.EvolucionMensualItem] = []
    ingresos_acumulados = CERO
    egresos_acumulados = CERO

    for mes_key in lista_meses:
        ingresos, egresos = por_mes.get(mes_key, (CERO, CERO))
        balance = (ingresos - egresos).quantize(CENTAVO)
        ingresos_acumulados += ingresos
        egresos_acumulados += egresos
        serie.append(
            schemas.EvolucionMensualItem(
                mes_anio=mes_key,
                ingresos=ingresos,
                egresos=egresos,
                balance_neto=balance,
                tasa_ahorro_porcentaje=_calcular_tasa_ahorro(ingresos, balance),
            )
        )

    ingresos_acumulados = ingresos_acumulados.quantize(CENTAVO)
    egresos_acumulados = egresos_acumulados.quantize(CENTAVO)
    balance_acumulado = (ingresos_acumulados - egresos_acumulados).quantize(CENTAVO)
    divisor = Decimal(meses)

    return schemas.EvolucionMensualResponse(
        mes_desde=mes_desde,
        mes_hasta=mes_fin,
        cantidad_meses=meses,
        cuenta_id=cuenta_id,
        ingresos_acumulados=ingresos_acumulados,
        egresos_acumulados=egresos_acumulados,
        balance_acumulado=balance_acumulado,
        promedio_ingresos=(ingresos_acumulados / divisor).quantize(CENTAVO),
        promedio_egresos=(egresos_acumulados / divisor).quantize(CENTAVO),
        serie=serie,
    )


def obtener_dashboard(
    db: Session,
    mes_anio: str | None = None,
    meses_evolucion: int = 6,
    limite_recientes: int = 5,
) -> schemas.DashboardResponse:
    mes_efectivo = mes_anio or mes_actual_utc()
    inicio, fin = rango_mes_utc(mes_efectivo)

    patrimonio = obtener_patrimonio(db)
    flujo_mensual = obtener_flujo_periodo(db, mes_anio=mes_efectivo)
    egresos_por_categoria = obtener_distribucion_categorias(
        db, mes_anio=mes_efectivo, tipo="EGRESO"
    )
    detalle_presupuestos = presupuestos_service.obtener_resumen_presupuestos(
        db, mes_efectivo
    )
    evolucion_mensual = obtener_evolucion_mensual(
        db, meses=meses_evolucion, mes_hasta=mes_efectivo
    )

    stmt_recientes = (
        select(models.Transaccion)
        .where(models.Transaccion.fecha >= inicio)
        .where(models.Transaccion.fecha < fin)
        .order_by(models.Transaccion.fecha.desc(), models.Transaccion.id.desc())
        .limit(limite_recientes)
    )
    ultimas_tx = [
        schemas.TransaccionResponse.model_validate(tx)
        for tx in db.scalars(stmt_recientes).all()
    ]

    resumen_presupuestos = schemas.ResumenPresupuestosDashboard(
        cantidad_presupuestos=len(detalle_presupuestos),
        cantidad_excedidos=sum(1 for p in detalle_presupuestos if p.excedido),
        total_presupuestado=sum(
            (p.monto_limite for p in detalle_presupuestos), start=CERO
        ).quantize(CENTAVO),
        total_gastado_presupuestado=sum(
            (p.monto_gastado for p in detalle_presupuestos), start=CERO
        ).quantize(CENTAVO),
        detalle=detalle_presupuestos,
    )

    return schemas.DashboardResponse(
        mes_anio=mes_efectivo,
        patrimonio=patrimonio,
        flujo_mensual=flujo_mensual,
        egresos_por_categoria=egresos_por_categoria,
        presupuestos=resumen_presupuestos,
        ahorros=ahorros_service.obtener_resumen_ahorros(db, mes_anio=mes_efectivo),
        evolucion_mensual=evolucion_mensual,
        ultimas_transacciones=ultimas_tx,
    )
