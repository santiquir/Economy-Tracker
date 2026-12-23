import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, event, inspect, pool

import database
import models  # noqa: F401 - asegura el registro completo en Base.metadata

config = context.config

if config.config_file_name is not None and not config.attributes.get("skip_logging_config"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = models.Base.metadata

_PREFIJO_TMP_ALEMBIC = "_alembic_tmp_"


def _resolver_url_bd() -> str:
    return os.getenv("DATABASE_URL") or database.SQLALCHEMY_DATABASE_URL


def _sanear_tablas_temporales(connection) -> None:
    tablas = set(inspect(connection).get_table_names())
    temporales = sorted(t for t in tablas if t.startswith(_PREFIJO_TMP_ALEMBIC))
    for tmp_name in temporales:
        base_name = tmp_name.removeprefix(_PREFIJO_TMP_ALEMBIC)
        if not base_name:
            continue
        q_tmp = '"' + tmp_name.replace('"', '""') + '"'
        q_base = '"' + base_name.replace('"', '""') + '"'
        if base_name in tablas:
            connection.exec_driver_sql(f"DROP TABLE IF EXISTS {q_tmp}")
        else:
            connection.exec_driver_sql(f"ALTER TABLE {q_tmp} RENAME TO {q_base}")


def run_migrations_offline() -> None:
    url = _resolver_url_bd()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
        transactional_ddl=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = config.attributes.get("connection")

    if connectable is not None:
        if connectable.dialect.name == "sqlite":
            _sanear_tablas_temporales(connectable)
        context.configure(
            connection=connectable,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            transactional_ddl=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    db_url = _resolver_url_bd()
    config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

    engine = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    es_sqlite = db_url.startswith("sqlite")
    if es_sqlite:
        @event.listens_for(engine, "connect")
        def _sqlite_mig_connect(dbapi_connection, _connection_record):
            dbapi_connection.isolation_level = None
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=OFF")
            cursor.close()

        @event.listens_for(engine, "begin")
        def _sqlite_mig_begin(conn):
            conn.exec_driver_sql("BEGIN")

    try:
        with engine.connect() as connection:
            if es_sqlite:
                with connection.begin():
                    _sanear_tablas_temporales(connection)
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
                compare_type=True,
                transactional_ddl=True,
            )

            with context.begin_transaction():
                context.run_migrations()

            if es_sqlite:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
