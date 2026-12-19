# services/migraciones.py
from pathlib import Path
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

import database
import rutas

REVISION_INICIAL = "0001_esquema_inicial"
REVISION_ACTUAL = "0002_modulo_ahorros"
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


def _tablas_usuario(eng: Engine) -> set[str]:
    inspector = inspect(eng)
    return {
        t for t in inspector.get_table_names() if not t.startswith("sqlite_")
    }


def obtener_revision_actual(target_engine: Engine | None = None) -> str | None:
    eng = target_engine or database.engine
    with eng.connect() as conn:
        if "alembic_version" not in _tablas_usuario(eng):
            return None
        return MigrationContext.configure(conn).get_current_revision()


def ejecutar_migraciones(target_engine: Engine | None = None) -> str:
    """
    Aplica migraciones pendientes de Alembic sobre la base de datos configurada.
    Si detecta una base legacy creada previamente con create_all() sin revisión registrada,
    la marca en la revisión inicial (stamp) sin alterar datos antes de actualizar a head.
    """
    eng = target_engine or database.engine
    tablas = _tablas_usuario(eng)
    tablas_negocio = tablas - {"alembic_version"}
    rev_actual = obtener_revision_actual(eng)

    cfg = _construir_config_alembic(eng.url.render_as_string(hide_password=False))

    if rev_actual is None and tablas_negocio:
        tablas_nuevas = {"ahorros", "hitos_ahorro", "movimientos_ahorro"}
        if TABLAS_ESQUEMA_ACTUAL.issubset(tablas_negocio):
            revision_stamp = REVISION_ACTUAL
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
        with eng.begin() as conn:
            cfg.attributes["connection"] = conn
            command.stamp(cfg, revision_stamp)
            command.upgrade(cfg, "head")
    else:
        with eng.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")

    return obtener_revision_actual(eng) or REVISION_ACTUAL
