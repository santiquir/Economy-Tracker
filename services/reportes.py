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


def _totales_flujo_rango(
    db: Session,
    inicio: datetime,
    fin: datetime,
    fin_inclusivo: bool,
    cuenta_id: int | None,
) -> tuple[Decimal, Decimal, int, int]:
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

    ing_raw, egr_raw, cant_ing, cant_egr = db.execute(stmt).one()
    return (
        _a_moneda(ing_raw),
        _a_moneda(egr_raw),
        int(cant_ing),
        int(cant_egr),
    )


def obtener_patrimonio(db: Session) -> schemas.PatrimonioResponse:
    stmt = select(models.Cuenta).order_by(
        models.Cuenta.saldo_actual.desc(), models.Cuenta.id.asc()
    )
    cuentas = list(db.scalars(stmt).all())

    patrimonio_total = sum(
        (_a_moneda(c.saldo_actual) for c in cuentas),
        start=CERO,
    ).quantize(CENTAVO)

    items_cuentas: list[schemas.CuentaPatrimonioItem] = []
    agrupado_tipo: dict[str, list[Decimal]] = defaultdict(list)

    for c in cuentas:
        saldo = _a_moneda(c.saldo_actual)
        items_cuentas.append(
            schemas.CuentaPatrimonioItem(
                id=c.id,
                nombre=c.nombre,
                tipo=c.tipo,
                saldo_actual=saldo,
                porcentaje_total=_calcular_porcentaje(saldo, patrimonio_total),
            )
        )
        agrupado_tipo[c.tipo].append(saldo)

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

    ingresos, egresos, cant_ing, cant_egr = _totales_flujo_rango(
        db, inicio, fin, fin_inclusivo, cuenta_id
    )
    balance_neto = (ingresos - egresos).quantize(CENTAVO)
    tasa_actual = _calcular_tasa_ahorro(ingresos, balance_neto)

    comparacion: schemas.ComparacionMensualResponse | None = None
    if mes_efectivo is not None:
        mes_anterior = desplazar_mes(mes_efectivo, -1)
        ini_ant, fin_ant = rango_mes_utc(mes_anterior)
        ing_ant, egr_ant, _, _ = _totales_flujo_rango(
            db, ini_ant, fin_ant, False, cuenta_id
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

    stmt = stmt.group_by(mes_col)

    por_mes: dict[str, tuple[Decimal, Decimal]] = {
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
