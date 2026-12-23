# services/respaldo.py
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import threading
from fastapi import HTTPException, status
from sqlalchemy import delete, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import models
import schemas
from services import divisas as divisas_service
from services import ia as ia_service
from services import migraciones as migraciones_service
from services import preferencias_ui as prefs_service

MAX_RESPALDO_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_AUTOBACKUPS = 5
CENTAVO = Decimal("0.01")

_RESPALDO_LOCK = threading.Lock()


def calcular_checksum_datos(datos: schemas.DatosRespaldo) -> str:
    """Calcula un SHA-256 canónico sobre la sección 'datos' del respaldo."""
    serializado = json.dumps(
        datos.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serializado).hexdigest()


def _construir_respaldo_dict(
    db: Session,
    incluir_preferencias_ui: bool = True,
    incluir_configuracion_ia: bool = True,
) -> dict:
    cuentas = list(db.scalars(select(models.Cuenta).order_by(models.Cuenta.id.asc())).all())
    categorias = list(
        db.scalars(select(models.Categoria).order_by(models.Categoria.id.asc())).all()
    )
    transacciones = list(
        db.scalars(select(models.Transaccion).order_by(models.Transaccion.id.asc())).all()
    )
    transferencias = list(
        db.scalars(
            select(models.Transferencia).order_by(models.Transferencia.id.asc())
        ).all()
    )
    presupuestos = list(
        db.scalars(select(models.Presupuesto).order_by(models.Presupuesto.id.asc())).all()
    )
    ahorros = list(
        db.scalars(select(models.Ahorro).order_by(models.Ahorro.id.asc())).all()
    )
    hitos_ahorro = list(
        db.scalars(select(models.HitoAhorro).order_by(models.HitoAhorro.id.asc())).all()
    )
    movimientos_ahorro = list(
        db.scalars(
            select(models.MovimientoAhorro).order_by(models.MovimientoAhorro.id.asc())
        ).all()
    )

    cfg_ia_item: schemas.ConfiguracionIARespaldoItem | None = None
    if incluir_configuracion_ia:
        cfg_ia = ia_service.obtener_configuracion_ia(db)
        # Jamás se exportan secretos (.env / IA_API_KEY)
        cfg_ia_item = schemas.ConfiguracionIARespaldoItem(
            activa=bool(cfg_ia.activa),
            proveedor=cfg_ia.proveedor,
            modelo=cfg_ia.modelo,
            url_base=cfg_ia.url_base,
            temperatura=Decimal(str(cfg_ia.temperatura)).quantize(CENTAVO),
            max_tokens=int(cfg_ia.max_tokens),
            contexto_financiero=cfg_ia.contexto_financiero or "",
        )

    prefs_item: schemas.PreferenciasUI | None = None
    if incluir_preferencias_ui:
        prefs_item = prefs_service.obtener_preferencias()

    datos = schemas.DatosRespaldo(
        cuentas=[
            schemas.CuentaRespaldoItem(
                id=c.id,
                nombre=c.nombre,
                tipo=c.tipo,
                moneda=c.moneda,  # type: ignore[arg-type]
                referencia_cotizacion=c.referencia_cotizacion,  # type: ignore[arg-type]
                incluir_en_patrimonio=bool(c.incluir_en_patrimonio),
                saldo_actual=Decimal(str(c.saldo_actual)).quantize(CENTAVO),
            )
            for c in cuentas
        ],
        categorias=[
            schemas.CategoriaRespaldoItem(id=cat.id, nombre=cat.nombre)
            for cat in categorias
        ],
        transacciones=[
            schemas.TransaccionRespaldoItem(
                id=tx.id,
                fecha=tx.fecha,
                monto=Decimal(str(tx.monto)).quantize(CENTAVO),
                motivo=tx.motivo,
                tipo=tx.tipo,
                cuenta_id=tx.cuenta_id,
                categoria_id=tx.categoria_id,
            )
            for tx in transacciones
        ],
        transferencias=[
            schemas.TransferenciaRespaldoItem(
                id=tr.id,
                fecha=tr.fecha,
                monto=Decimal(str(tr.monto)).quantize(CENTAVO),
                motivo=tr.motivo,
                cuenta_origen_id=tr.cuenta_origen_id,
                cuenta_destino_id=tr.cuenta_destino_id,
            )
            for tr in transferencias
        ],
        presupuestos=[
            schemas.PresupuestoRespaldoItem(
                id=p.id,
                mes_anio=p.mes_anio,
                monto_limite=Decimal(str(p.monto_limite)).quantize(CENTAVO),
                categoria_id=p.categoria_id,
            )
            for p in presupuestos
        ],
        ahorros=[
            schemas.AhorroRespaldoItem(
                id=a.id,
                nombre=a.nombre,
                descripcion=a.descripcion,
                icono=a.icono,
                color=a.color,
                monto_objetivo=(
                    Decimal(str(a.monto_objetivo)).quantize(CENTAVO)
                    if a.monto_objetivo is not None
                    else None
                ),
                monto_actual=Decimal(str(a.monto_actual)).quantize(CENTAVO),
                creado_en=a.creado_en,
            )
            for a in ahorros
        ],
        hitos_ahorro=[
            schemas.HitoAhorroRespaldoItem(
                id=h.id,
                ahorro_id=h.ahorro_id,
                titulo=h.titulo,
                monto_hito=Decimal(str(h.monto_hito)).quantize(CENTAVO),
                alcanzado_en=h.alcanzado_en,
            )
            for h in hitos_ahorro
        ],
        movimientos_ahorro=[
            schemas.MovimientoAhorroRespaldoItem(
                id=m.id,
                ahorro_id=m.ahorro_id,
                fecha=m.fecha,
                tipo=m.tipo,
                monto=Decimal(str(m.monto)).quantize(CENTAVO),
                motivo=m.motivo,
            )
            for m in movimientos_ahorro
        ],
        configuracion_ia=cfg_ia_item,
        preferencias_ui=prefs_item,
    )

    checksum = calcular_checksum_datos(datos)
    conteo = schemas.ConteoRespaldo(
        cuentas=len(datos.cuentas),
        categorias=len(datos.categorias),
        transacciones=len(datos.transacciones),
        transferencias=len(datos.transferencias),
        presupuestos=len(datos.presupuestos),
        ahorros=len(datos.ahorros),
    )
    metadata = schemas.MetadataRespaldo(
        formato="economytracker-backup",
        version_esquema=3,
        alembic_revision=migraciones_service.obtener_revision_actual(db.get_bind()),
        exportado_en=datetime.now(timezone.utc),
        incluye_configuracion_ia=cfg_ia_item is not None,
        incluye_preferencias_ui=prefs_item is not None,
        checksum_sha256=checksum,
        conteo=conteo,
    )
    payload = schemas.RespaldoCuentaPayload(metadata=metadata, datos=datos)
    return payload.model_dump(mode="json")


def generar_respaldo_cuenta(
    db: Session,
    incluir_preferencias_ui: bool = True,
    incluir_configuracion_ia: bool = True,
) -> dict:
    return _construir_respaldo_dict(
        db,
        incluir_preferencias_ui=incluir_preferencias_ui,
        incluir_configuracion_ia=incluir_configuracion_ia,
    )


def _verificar_sin_duplicados(items, attr: str, etiqueta: str) -> set:
    vistos: set = set()
    for item in items:
        val = getattr(item, attr)
        if val in vistos:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El respaldo contiene {etiqueta} duplicado: '{val}'.",
            )
        vistos.add(val)
    return vistos


def validar_integridad_respaldo(
    payload: schemas.RespaldoCuentaPayload,
) -> schemas.ValidacionRespaldoResponse:
    """
    Verifica checksum SHA-256, consistencia de metadatos, unicidad e integridad referencial
    completa antes de tocar la base de datos.
    """
    meta = payload.metadata
    datos = payload.datos

    checksum_esperado = calcular_checksum_datos(datos)
    checksum_recibido = meta.checksum_sha256.lower()
    if checksum_esperado != checksum_recibido:
        # Compatibilidad con respaldos v1/v2 (sin campos de ahorros, sin dashboard y/o sin campos multimoneda en cuentas)
        coincide_legacy = False
        es_v1_sin_ahorros = (
            meta.version_esquema == 1
            and not datos.ahorros
            and not datos.hitos_ahorro
            and not datos.movimientos_ahorro
        )
        sin_dashboard_defecto = (
            datos.preferencias_ui is not None
            and datos.preferencias_ui.dashboard == schemas.tablero_dashboard_por_defecto()
        )
        es_sin_multimoneda = meta.version_esquema in (1, 2) and all(
            c.moneda == "ARS"
            and c.referencia_cotizacion is None
            and c.incluir_en_patrimonio is True
            for c in datos.cuentas
        )
        opciones_ahorros = [False, True] if es_v1_sin_ahorros else [False]
        opciones_dash = [False, True] if sin_dashboard_defecto else [False]
        opciones_multi = [False, True] if es_sin_multimoneda else [False]

        for quitar_ahorros in opciones_ahorros:
            for quitar_dashboard in opciones_dash:
                for quitar_multi in opciones_multi:
                    if not (quitar_ahorros or quitar_dashboard or quitar_multi):
                        continue
                    legacy_dump = datos.model_dump(mode="json")
                    if quitar_ahorros:
                        legacy_dump.pop("ahorros", None)
                        legacy_dump.pop("hitos_ahorro", None)
                        legacy_dump.pop("movimientos_ahorro", None)
                    if quitar_dashboard and legacy_dump.get("preferencias_ui") is not None:
                        legacy_dump["preferencias_ui"].pop("dashboard", None)
                    if quitar_multi:
                        for cta in legacy_dump.get("cuentas", []):
                            cta.pop("moneda", None)
                            cta.pop("referencia_cotizacion", None)
                            cta.pop("incluir_en_patrimonio", None)
                    serializado_legacy = json.dumps(
                        legacy_dump,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("utf-8")
                    if hashlib.sha256(serializado_legacy).hexdigest() == checksum_recibido:
                        coincide_legacy = True
                        break
                if coincide_legacy:
                    break
            if coincide_legacy:
                break

        if not coincide_legacy:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "El checksum SHA-256 no coincide: el archivo de respaldo fue "
                    "modificado o está corrupto."
                ),
            )

    if meta.incluye_configuracion_ia != (datos.configuracion_ia is not None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Los metadatos de configuración IA no coinciden con los datos.",
        )
    if meta.incluye_preferencias_ui != (datos.preferencias_ui is not None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Los metadatos de preferencias UI no coinciden con los datos.",
        )

    conteo_real = schemas.ConteoRespaldo(
        cuentas=len(datos.cuentas),
        categorias=len(datos.categorias),
        transacciones=len(datos.transacciones),
        transferencias=len(datos.transferencias),
        presupuestos=len(datos.presupuestos),
        ahorros=len(datos.ahorros),
    )
    if meta.conteo != conteo_real:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El conteo de registros en metadata no coincide con los datos.",
        )

    cuentas_ids = _verificar_sin_duplicados(datos.cuentas, "id", "ID de cuenta")
    _verificar_sin_duplicados(datos.cuentas, "nombre", "nombre de cuenta")

    categorias_ids = _verificar_sin_duplicados(
        datos.categorias, "id", "ID de categoría"
    )
    _verificar_sin_duplicados(datos.categorias, "nombre", "nombre de categoría")

    _verificar_sin_duplicados(datos.transacciones, "id", "ID de transacción")
    _verificar_sin_duplicados(datos.transferencias, "id", "ID de transferencia")
    _verificar_sin_duplicados(datos.presupuestos, "id", "ID de presupuesto")

    ahorros_ids = _verificar_sin_duplicados(datos.ahorros, "id", "ID de ahorro")
    _verificar_sin_duplicados(datos.ahorros, "nombre", "nombre de ahorro")
    _verificar_sin_duplicados(datos.hitos_ahorro, "id", "ID de hito de ahorro")
    _verificar_sin_duplicados(
        datos.movimientos_ahorro, "id", "ID de movimiento de ahorro"
    )

    pares_presupuesto: set[tuple[int, str]] = set()
    for p in datos.presupuestos:
        if p.categoria_id not in categorias_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El presupuesto {p.id} referencia una categoría inexistente "
                    f"(ID {p.categoria_id})."
                ),
            )
        clave = (p.categoria_id, p.mes_anio)
        if clave in pares_presupuesto:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El respaldo contiene presupuestos duplicados para la categoría "
                    f"{p.categoria_id} en el mes {p.mes_anio}."
                ),
            )
        pares_presupuesto.add(clave)

    for tx in datos.transacciones:
        if tx.cuenta_id not in cuentas_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La transacción {tx.id} referencia una cuenta inexistente "
                    f"(ID {tx.cuenta_id})."
                ),
            )
        if tx.categoria_id not in categorias_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La transacción {tx.id} referencia una categoría inexistente "
                    f"(ID {tx.categoria_id})."
                ),
            )

    cuentas_por_id = {c.id: c for c in datos.cuentas}
    for tr in datos.transferencias:
        if tr.cuenta_origen_id not in cuentas_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La transferencia {tr.id} referencia una cuenta de origen "
                    f"inexistente (ID {tr.cuenta_origen_id})."
                ),
            )
        if tr.cuenta_destino_id not in cuentas_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La transferencia {tr.id} referencia una cuenta de destino "
                    f"inexistente (ID {tr.cuenta_destino_id})."
                ),
            )
        if (
            cuentas_por_id[tr.cuenta_origen_id].moneda
            != cuentas_por_id[tr.cuenta_destino_id].moneda
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La transferencia {tr.id} conecta cuentas de distinta moneda "
                    f"({cuentas_por_id[tr.cuenta_origen_id].moneda} vs "
                    f"{cuentas_por_id[tr.cuenta_destino_id].moneda})."
                ),
            )

    for h in datos.hitos_ahorro:
        if h.ahorro_id not in ahorros_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El hito {h.id} referencia un ahorro inexistente "
                    f"(ID {h.ahorro_id})."
                ),
            )

    for mov in datos.movimientos_ahorro:
        if mov.ahorro_id not in ahorros_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El movimiento de ahorro {mov.id} referencia un ahorro "
                    f"inexistente (ID {mov.ahorro_id})."
                ),
            )

    cuentas_incluidas = [c for c in datos.cuentas if c.incluir_en_patrimonio]
    vals_respaldo = divisas_service.valuar_coleccion_cuentas(
        cuentas_incluidas, permitir_red=False
    )
    falta_cotizacion_extranjera = any(
        c.moneda != "ARS"
        and c.saldo_actual > Decimal("0.00")
        and vals_respaldo.get(c.id, (None, None, "sin_datos"))[1] is None
        for c in cuentas_incluidas
    )
    patrimonio_total = sum(
        (
            vals_respaldo[c.id][1]
            for c in cuentas_incluidas
            if vals_respaldo.get(c.id, (None, None, "sin_datos"))[1] is not None
        ),
        Decimal("0.00"),
    ).quantize(CENTAVO)
    total_ahorrado = sum(
        (a.monto_actual for a in datos.ahorros), Decimal("0.00")
    ).quantize(CENTAVO)
    if not falta_cotizacion_extranjera and total_ahorrado > patrimonio_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "El total ahorrado en el respaldo supera el patrimonio total "
                "de las cuentas incluidas."
            ),
        )

    return schemas.ValidacionRespaldoResponse(
        valido=True,
        version_esquema=meta.version_esquema,
        alembic_revision=meta.alembic_revision,
        exportado_en=meta.exportado_en,
        checksum_verificado=True,
        incluye_configuracion_ia=meta.incluye_configuracion_ia,
        incluye_preferencias_ui=meta.incluye_preferencias_ui,
        conteo=conteo_real,
        patrimonio_total_respaldo=patrimonio_total,
    )


def _directorio_backups() -> Path:
    return prefs_service._directorio_datos() / "backups"


def _guardar_autobackup_previo(db: Session) -> str:
    backup_dir = _directorio_backups()
    backup_dir.mkdir(parents=True, exist_ok=True)

    snapshot = _construir_respaldo_dict(
        db,
        incluir_preferencias_ui=True,
        incluir_configuracion_ia=True,
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    nombre = f"pre_import_{stamp}.json"
    destino = backup_dir / nombre
    contenido = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")
    prefs_service._escribir_atomico_bytes(destino, contenido)

    existentes = sorted(
        backup_dir.glob("pre_import_*.json"),
        key=lambda p: p.name,
        reverse=True,
    )
    for antiguo in existentes[MAX_AUTOBACKUPS:]:
        if antiguo.is_file():
            antiguo.unlink()

    return nombre


def _media_interna_existe(url: str | None) -> bool:
    if not url or not url.startswith("/preferencias/media/"):
        return True
    nombre = url.removeprefix("/preferencias/media/").split("?", 1)[0]
    candidato = prefs_service._ruta_media_dir() / nombre
    return candidato.exists() and candidato.is_file() and not candidato.is_symlink()


def _sanear_preferencias_restauradas(
    prefs: schemas.PreferenciasUI,
    cuentas_ids: set[int],
    categorias_ids: set[int],
) -> tuple[schemas.PreferenciasUI, bool]:
    modificado = False
    copia = prefs.model_copy(deep=True)

    if (
        copia.utilidades.cuenta_predeterminada_id is not None
        and copia.utilidades.cuenta_predeterminada_id not in cuentas_ids
    ):
        copia.utilidades.cuenta_predeterminada_id = None
        modificado = True

    if (
        copia.utilidades.categoria_predeterminada_id is not None
        and copia.utilidades.categoria_predeterminada_id not in categorias_ids
    ):
        copia.utilidades.categoria_predeterminada_id = None
        modificado = True

    if copia.marca.logo_imagen_url and not _media_interna_existe(
        copia.marca.logo_imagen_url
    ):
        copia.marca.logo_imagen_url = None
        if copia.marca.logo_tipo == "imagen":
            copia.marca.logo_tipo = "icono"
        modificado = True

    if copia.estilo.fondo_imagen_url and not _media_interna_existe(
        copia.estilo.fondo_imagen_url
    ):
        copia.estilo.fondo_imagen_url = None
        modificado = True

    return copia, modificado


def importar_respaldo_cuenta(
    db: Session,
    req: schemas.ImportarRespaldoRequest,
) -> schemas.ImportacionRespaldoResponse:
    with _RESPALDO_LOCK:
        resumen = validar_integridad_respaldo(req.respaldo)
        datos = req.respaldo.datos
        nombre_previo = _guardar_autobackup_previo(db)

        # Cerrar la transacción de lectura implícita del snapshot previo y limpiar identity map
        # para evitar errores "database is locked" al escalar DEFERRED -> WRITE en SQLite.
        db.rollback()
        db.expunge_all()

        cuentas_ids = {c.id for c in datos.cuentas}
        categorias_ids = {cat.id for cat in datos.categorias}
        config_ia_aplicada = False
        prefs_aplicadas = False

        with prefs_service._LOCK:
            try:
                if db.get_bind().dialect.name == "sqlite":
                    db.execute(text("BEGIN IMMEDIATE"))

                for modelo in (
                    models.MovimientoAhorro,
                    models.HitoAhorro,
                    models.Ahorro,
                    models.Transaccion,
                    models.Transferencia,
                    models.Presupuesto,
                    models.Cuenta,
                    models.Categoria,
                ):
                    db.execute(delete(modelo).execution_options(synchronize_session=False))
                db.flush()

                for c in datos.cuentas:
                    moneda_norm, ref_norm = schemas.normalizar_moneda_y_referencia(
                        c.moneda, c.referencia_cotizacion
                    )
                    db.add(
                        models.Cuenta(
                            id=c.id,
                            nombre=c.nombre,
                            tipo=c.tipo,
                            moneda=moneda_norm,
                            referencia_cotizacion=ref_norm,
                            incluir_en_patrimonio=bool(c.incluir_en_patrimonio),
                            saldo_actual=c.saldo_actual,
                        )
                    )
                for cat in datos.categorias:
                    db.add(models.Categoria(id=cat.id, nombre=cat.nombre))
                db.flush()

                for p in datos.presupuestos:
                    db.add(
                        models.Presupuesto(
                            id=p.id,
                            mes_anio=p.mes_anio,
                            monto_limite=p.monto_limite,
                            categoria_id=p.categoria_id,
                        )
                    )
                for tx in datos.transacciones:
                    db.add(
                        models.Transaccion(
                            id=tx.id,
                            fecha=tx.fecha,
                            monto=tx.monto,
                            motivo=tx.motivo,
                            tipo=tx.tipo,
                            cuenta_id=tx.cuenta_id,
                            categoria_id=tx.categoria_id,
                        )
                    )
                for tr in datos.transferencias:
                    db.add(
                        models.Transferencia(
                            id=tr.id,
                            fecha=tr.fecha,
                            monto=tr.monto,
                            motivo=tr.motivo,
                            cuenta_origen_id=tr.cuenta_origen_id,
                            cuenta_destino_id=tr.cuenta_destino_id,
                        )
                    )
                ahorros_por_id = {a.id: a for a in datos.ahorros}
                for a in datos.ahorros:
                    db.add(
                        models.Ahorro(
                            id=a.id,
                            nombre=a.nombre,
                            descripcion=a.descripcion,
                            icono=a.icono,
                            color=a.color,
                            monto_objetivo=a.monto_objetivo,
                            monto_actual=a.monto_actual,
                            creado_en=a.creado_en,
                        )
                    )
                db.flush()
                for h in datos.hitos_ahorro:
                    ahorro_ref = ahorros_por_id[h.ahorro_id]
                    alcanzado_norm = (
                        (h.alcanzado_en or ahorro_ref.creado_en)
                        if ahorro_ref.monto_actual >= h.monto_hito
                        else None
                    )
                    db.add(
                        models.HitoAhorro(
                            id=h.id,
                            ahorro_id=h.ahorro_id,
                            titulo=h.titulo,
                            monto_hito=h.monto_hito,
                            alcanzado_en=alcanzado_norm,
                        )
                    )
                for mov in datos.movimientos_ahorro:
                    db.add(
                        models.MovimientoAhorro(
                            id=mov.id,
                            ahorro_id=mov.ahorro_id,
                            fecha=mov.fecha,
                            tipo=mov.tipo,
                            monto=mov.monto,
                            motivo=mov.motivo,
                        )
                    )

                if req.aplicar_configuracion_ia and datos.configuracion_ia is not None:
                    cfg_in = datos.configuracion_ia
                    cfg_db = db.get(models.ConfiguracionIA, 1)
                    if cfg_db is None:
                        cfg_db = models.ConfiguracionIA(id=1)
                        db.add(cfg_db)
                    cfg_db.activa = cfg_in.activa
                    cfg_db.proveedor = cfg_in.proveedor
                    cfg_db.modelo = cfg_in.modelo
                    cfg_db.url_base = cfg_in.url_base
                    cfg_db.temperatura = cfg_in.temperatura
                    cfg_db.max_tokens = cfg_in.max_tokens
                    cfg_db.contexto_financiero = cfg_in.contexto_financiero
                    cfg_db.actualizado_en = datetime.now(timezone.utc)
                    config_ia_aplicada = True

                # Validar restricciones en SQLite antes de tocar preferencias_ui.json en disco
                db.flush()

                # Preparar y escribir preferencias UI dentro de la misma ventana crítica;
                # si falla E/S antes del commit, SQLite hace rollback sin quedar desincronizado.
                if req.aplicar_preferencias_ui and datos.preferencias_ui is not None:
                    prefs_saneadas, _ = _sanear_preferencias_restauradas(
                        datos.preferencias_ui, cuentas_ids, categorias_ids
                    )
                    prefs_service._guardar_prefs_sin_lock(prefs_saneadas)
                    prefs_aplicadas = True
                else:
                    prefs_actuales = prefs_service._leer_prefs_sin_lock()
                    prefs_saneadas, modificadas = _sanear_preferencias_restauradas(
                        prefs_actuales, cuentas_ids, categorias_ids
                    )
                    if modificadas:
                        prefs_service._guardar_prefs_sin_lock(prefs_saneadas)

                db.commit()
            except (SQLAlchemyError, OSError) as exc:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No se pudo restaurar el respaldo en la base de datos.",
                ) from exc

        return schemas.ImportacionRespaldoResponse(
            restaurado=True,
            conteo=resumen.conteo,
            configuracion_ia_aplicada=config_ia_aplicada,
            preferencias_ui_aplicadas=prefs_aplicadas,
            respaldo_previo_archivo=nombre_previo,
        )
