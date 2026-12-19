# database.py
import os
from typing import Generator
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

import rutas

load_dotenv(rutas.directorio_portable() / ".env")

# 1. URL de conexión: por defecto apunta a finanzas.db en el directorio portable
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL") or rutas.url_sqlite_por_defecto()
_DEFAULT_ECHO = "false" if rutas.es_ejecutable_congelado() else "true"
SQLALCHEMY_ECHO = os.getenv("SQL_ECHO", _DEFAULT_ECHO).lower() in ("1", "true", "yes")

connect_args = (
    {"check_same_thread": False}
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    else {}
)

# 2. Motor de base de datos (Engine)
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args=connect_args,  # Requerido para concurrencia en FastAPI + SQLite
    echo=SQLALCHEMY_ECHO,
)


# 3. Activación obligatoria de Integridad Referencial (Foreign Keys) en SQLite
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


# 4. Fábrica de sesiones: cada petición HTTP pedirá una instancia nueva de esta fábrica
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# 5. Clase Base Declarativa (Estándar SQLAlchemy 2.0)
class Base(DeclarativeBase):
    pass


# 6. Dependencia para inyectar la sesión en los endpoints de FastAPI
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        # Garantiza que la conexión se cierre siempre al terminar la petición HTTP,
        # incluso si ocurre una excepción, evitando agotar recursos en el servidor.
        db.close()
