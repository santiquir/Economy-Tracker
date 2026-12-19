# rutas.py
"""Resolución centralizada de rutas de solo lectura (bundle) y escribibles (portable)."""

import os
from pathlib import Path
import sys
from sqlalchemy.engine import URL


def es_ejecutable_congelado() -> bool:
    """Indica si la aplicación corre empaquetada (PyInstaller) o simulando ese modo."""
    return bool(getattr(sys, "frozen", False)) or (
        os.getenv("ET_SIMULATE_FROZEN", "").strip().lower() in ("1", "true", "yes")
    )


def directorio_bundle() -> Path:
    """Carpeta de recursos internos de solo lectura (static/, alembic/, prompts/ base)."""
    custom = os.getenv("ET_BUNDLE_DIR", "").strip()
    if custom:
        return Path(custom).resolve()
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def directorio_portable() -> Path:
    """Carpeta escribible del usuario junto al ejecutable (.env, finanzas.db, user_data/)."""
    custom = os.getenv("ET_PORTABLE_DIR", "").strip()
    if custom:
        return Path(custom).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def url_sqlite_por_defecto() -> str:
    """Construye una URL SQLite absoluta segura para Windows (con unidad/espacios) y POSIX."""
    db_path = (directorio_portable() / "finanzas.db").resolve()
    return URL.create("sqlite", database=str(db_path)).render_as_string(
        hide_password=False
    )
