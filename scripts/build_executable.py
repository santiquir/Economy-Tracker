#!/usr/bin/env python3
"""Compila el ejecutable portable de EconomyTracker con PyInstaller."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
PORTABLE_DIR = DIST_DIR / "EconomyTracker-Portable"


def main() -> int:
    if importlib.util.find_spec("PyInstaller") is None:
        print(
            "Error: PyInstaller no está instalado en este entorno.\n"
            "Ejecutá: pip install -r requirements-build.txt",
            file=sys.stderr,
        )
        return 1

    icono = ROOT / "static" / "icon.ico"
    if not icono.is_file():
        print("Generando static/icon.ico...")
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "generar_icono_ico.py")],
            check=True,
            cwd=str(ROOT),
        )

    sep = os.pathsep
    add_data = [
        f"{ROOT / 'static'}{sep}static",
        f"{ROOT / 'alembic'}{sep}alembic",
        f"{ROOT / 'alembic.ini'}{sep}.",
        f"{ROOT / 'prompts'}{sep}prompts",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        "EconomyTracker",
        "--onefile",
        "--noconsole",
        "--clean",
        "--noconfirm",
        "--icon",
        str(icono),
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "alembic",
        "--hidden-import",
        "sqlalchemy.dialects.sqlite",
        "--hidden-import",
        "logging.config",
    ]
    for item in add_data:
        cmd.extend(["--add-data", item])
    cmd.append(str(ROOT / "launcher.py"))

    print("Ejecutando PyInstaller...")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        return proc.returncode

    nombre_bin = "EconomyTracker.exe" if os.name == "nt" else "EconomyTracker"
    bin_origen = DIST_DIR / nombre_bin
    if not bin_origen.is_file():
        print(f"Error: no se encontró el binario esperado en {bin_origen}", file=sys.stderr)
        return 1

    # Preservar finanzas.db, .env y user_data/ si ya existen en PORTABLE_DIR
    PORTABLE_DIR.mkdir(parents=True, exist_ok=True)

    bin_destino = PORTABLE_DIR / nombre_bin
    shutil.copy2(bin_origen, bin_destino)
    if os.name != "nt":
        os.chmod(bin_destino, 0o755)

    env_example = ROOT / ".env.example"
    if env_example.is_file():
        shutil.copy2(env_example, PORTABLE_DIR / ".env.example")

    leeme = (
        "EconomyTracker — Edición Portable\n"
        "=================================\n\n"
        f"1. Hacé doble clic en {nombre_bin} para abrir la aplicación.\n"
        "2. Tus datos (finanzas.db, user_data/ y .env opcional) se guardan en esta misma carpeta.\n"
        "3. Al cerrar la ventana de la aplicación, el servidor local se apaga solo.\n"
        "4. Para usarla como servidor en tu red local (LAN), ejecutá:\n"
        f"   {nombre_bin} --servidor\n"
        "5. Para actualizar a una nueva versión, reemplazá únicamente el ejecutable\n"
        "   conservando tu archivo finanzas.db, .env y la carpeta user_data/.\n"
    )
    (PORTABLE_DIR / "LEEME_PORTABLE.txt").write_text(leeme, encoding="utf-8")

    print(f"Paquete portable listo en: {PORTABLE_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
