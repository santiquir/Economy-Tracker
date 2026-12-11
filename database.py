# database.py
from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

# 1. URL de conexión: creará el archivo finanzas.db en el directorio raíz del proyecto
SQLALCHEMY_DATABASE_URL = "sqlite:///./finanzas.db"

# 2. Motor de base de datos (Engine)
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},  # Requerido para concurrencia en FastAPI + SQLite
    echo=True,  # Imprime en la consola el SQL generado (útil en desarrollo para aprender y depurar)
)

# 3. Activación obligatoria de Integridad Referencial (Foreign Keys) en SQLite
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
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