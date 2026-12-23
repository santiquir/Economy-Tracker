# services/migraciones.py
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import tempfile
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, pool
from sqlalchemy.engine import Engine

import database
import rutas

REVISION_INICIAL = "0001_esquema_inicial"
REVISION_0002 = "0002_modulo_ahorros"
REVISION_ACTUAL = "0003_cuentas_multimoneda"
PREFIJO_TMP_ALEMBIC = "_alembic_tmp_"
MAX_PRE_MIGRACION_BACKUPS = 5

COLUMNAS_CUENTA_MULTIMONEDA = frozenset(
    {"moneda", "referencia_cotizacion", "incluir_en_patrimonio"}
)
TABLAS_ESQUEMA_INICIAL = frozenset(
    {
        "cuentas",
        "categorias",
        "transacciones",
        "transferencias",
        "presupuestos",
        "configuracion_ia",
    }
)
TABLAS_ESQUEMA_ACTUAL = TABLAS_ESQUEMA_INICIAL | {
    "ahorros",
    "hitos_ahorro",
    "movimientos_ahorro",
}


def _construir_config_alembic(db_url: str | None = None) -> Config:
    bundle_root = rutas.directorio_bundle()
    cfg = Config(str(bundle_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(bundle_root / "alembic"))
    cfg.attributes["skip_logging_config"] = True
    if db_url:
        cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return cfg


def _tablas_crudas_usuario(eng: Engine) -> set[str]:
    inspector = inspect(eng)
    return {
        t for t in inspector.get_table_names() if not t.startswith("sqlite_")
    }


def _tablas_usuario(eng: Engine) -> set[str]:
    return {
        t for t in _tablas_crudas_usuario(eng) if not t.startswith(PREFIJO_TMP_ALEMBIC)
    }


def _sanear_tablas_temporales_alembic(connection) -> list[str]:
    """
    Limpia tablas huérfanas '_alembic_tmp_*' dejadas por migraciones batch abortadas.
    Si la tabla original existe, elimina el residuo temporal; si no existe, la recupera.
    """
    tablas = set(inspect(connection).get_table_names())
    temporales = sorted(t for t in tablas if t.startswith(PREFIJO_TMP_ALEMBIC))
    reparadas: list[str] = []
    for tmp_name in temporales:
        base_name = tmp_name.removeprefix(PREFIJO_TMP_ALEMBIC)
        if not base_name:
            continue
        q_tmp = '"' + tmp_name.replace('"', '""') + '"'
        q_base = '"' + base_name.replace('"', '""') + '"'
        if base_name in tablas:
            connection.exec_driver_sql(f"DROP TABLE IF EXISTS {q_tmp}")
        else:
            connection.exec_driver_sql(f"ALTER TABLE {q_tmp} RENAME TO {q_base}")
        reparadas.append(tmp_name)
    return reparadas


def _carpeta_backups_migracion(db_path: Path) -> Path:
    ui_dir_env = os.getenv("UI_DATA_DIR", "").strip()
    if ui_dir_env:
        return Path(ui_dir_env) / "backups"

    tmp_root = Path(tempfile.gettempdir()).resolve()
    try:
        db_resolved = db_path.resolve()
        if db_resolved.is_relative_to(tmp_root):
            return tmp_root / "et_test_db_backups"
        return db_resolved.parent / "user_data" / "backups"
    except OSError:
        return tmp_root / "et_test_db_backups"


def _respaldar_sqlite_pre_migracion(eng: Engine) -> Path | None:
    if eng.dialect.name != "sqlite":
        return None
    db_file = eng.url.database
    if not db_file or db_file == ":memory:":
        return None
    db_path = Path(db_file)
    if not db_path.is_file():
        return None
    try:
        if db_path.stat().st_size == 0:
            return None
    except OSError:
        return None

    backup_dir = _carpeta_backups_migracion(db_path)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    destino = backup_dir / f"pre_migracion_{stamp}.db"

    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(str(destino))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    existentes = sorted(
        backup_dir.glob("pre_migracion_*.db"),
        key=lambda p: p.name,
        reverse=True,
    )
    for antiguo in existentes[MAX_PRE_MIGRACION_BACKUPS:]:
        try:
            antiguo.unlink(missing_ok=True)
        except OSError:
            pass

    return destino


def _crear_engine_migracion_sqlite(eng: Engine) -> Engine:
    """
    Crea un motor SQLite aislado con DDL transaccional real (isolation_level=None + BEGIN)
    y PRAGMA foreign_keys=OFF para que cualquier migración presente o futura sea atómica.
    """
    mig_eng = create_engine(
        eng.url,
        poolclass=pool.NullPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(mig_eng, "connect")
    def _sqlite_mig_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    @event.listens_for(mig_eng, "begin")
    def _sqlite_mig_begin(conn):
        conn.exec_driver_sql("BEGIN")

    return mig_eng


def obtener_revision_actual(target_engine: Engine | None = None) -> str | None:
    eng = target_engine or database.engine
    with eng.connect() as conn:
        if "alembic_version" not in _tablas_usuario(eng):
            return None
        return MigrationContext.configure(conn).get_current_revision()


def ejecutar_migraciones(target_engine: Engine | None = None) -> str:
    """
    Aplica migraciones pendientes de Alembic sobre la base de datos configurada.
    - Crea un backup binario automático (.db) antes de alterar una base existente.
    - Auto-repara tablas temporales huérfanas '_alembic_tmp_*'.
    - Ejecuta DDL en SQLite dentro de una transacción atómica real (BEGIN/COMMIT/ROLLBACK).
    - Si detecta una base legacy creada con create_all(), la adopta sin perder datos.
    """
    eng = target_engine or database.engine
    tablas_crudas = _tablas_crudas_usuario(eng)
    hay_temporales = any(t.startswith(PREFIJO_TMP_ALEMBIC) for t in tablas_crudas)
    tablas_negocio = {
        t
        for t in tablas_crudas
        if t != "alembic_version" and not t.startswith(PREFIJO_TMP_ALEMBIC)
    }
    rev_actual = obtener_revision_actual(eng)

    necesita_trabajo = bool(
        hay_temporales or (rev_actual != REVISION_ACTUAL)
    )
    if necesita_trabajo and tablas_negocio:
        _respaldar_sqlite_pre_migracion(eng)

    cfg = _construir_config_alembic(eng.url.render_as_string(hide_password=False))

    es_sqlite_archivo = (
        eng.dialect.name == "sqlite"
        and bool(eng.url.database)
        and eng.url.database != ":memory:"
    )

    if es_sqlite_archivo:
        mig_eng = _crear_engine_migracion_sqlite(eng)
        try:
            with mig_eng.begin() as conn:
                _sanear_tablas_temporales_alembic(conn)
                cfg.attributes["connection"] = conn
                _ejecutar_comandos_alembic_en_conn(
                    conn, cfg, rev_actual, tablas_negocio
                )
        finally:
            mig_eng.dispose()
    elif eng.dialect.name == "sqlite":
        with eng.connect().execution_options(isolation_level="AUTOCOMMIT") as raw_conn:
            fk_prev = raw_conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
            raw_conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            try:
                _sanear_tablas_temporales_alembic(raw_conn)
                cfg.attributes["connection"] = raw_conn
                _ejecutar_comandos_alembic_en_conn(
                    raw_conn, cfg, rev_actual, tablas_negocio
                )
            finally:
                if fk_prev:
                    raw_conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    else:
        with eng.begin() as conn:
            cfg.attributes["connection"] = conn
            _ejecutar_comandos_alembic_en_conn(conn, cfg, rev_actual, tablas_negocio)

    return obtener_revision_actual(eng) or REVISION_ACTUAL


def _ejecutar_comandos_alembic_en_conn(
    conn_o_engine,
    cfg: Config,
    rev_actual: str | None,
    tablas_negocio: set[str],
) -> None:
    if rev_actual is None and tablas_negocio:
        tablas_nuevas = {"ahorros", "hitos_ahorro", "movimientos_ahorro"}
        if TABLAS_ESQUEMA_ACTUAL.issubset(tablas_negocio):
            cols_cuentas = {
                c["name"] for c in inspect(conn_o_engine).get_columns("cuentas")
            }
            if COLUMNAS_CUENTA_MULTIMONEDA.issubset(cols_cuentas):
                revision_stamp = REVISION_ACTUAL
            else:
                revision_stamp = REVISION_0002
        elif TABLAS_ESQUEMA_INICIAL.issubset(tablas_negocio) and not (
            tablas_negocio & tablas_nuevas
        ):
            revision_stamp = REVISION_INICIAL
        else:
            faltantes = sorted(TABLAS_ESQUEMA_ACTUAL - tablas_negocio)
            raise RuntimeError(
                "La base de datos tiene un esquema parcial incompatible sin control de Alembic. "
                f"Faltan tablas esperadas: {', '.join(faltantes)}."
            )
        command.stamp(cfg, revision_stamp)
        command.upgrade(cfg, "head")
    else:
        command.upgrade(cfg, "head")
