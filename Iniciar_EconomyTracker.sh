#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$BASE_DIR"

if [ ! -x "venv/bin/python" ]; then
  echo "==================================================="
  echo " Primera ejecución de EconomyTracker"
  echo " Preparando entorno virtual y dependencias..."
  echo "==================================================="
  if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] No se encontró python3. Instalalo con el gestor de paquetes de tu distro." >&2
    exit 1
  fi
  python3 -m venv venv
  ./venv/bin/python -m pip install --upgrade pip
  ./venv/bin/pip install -r requirements.txt

  APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$APPS_DIR"
  DESKTOP_FILE="$APPS_DIR/economytracker.desktop"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=EconomyTracker
Comment=Finanzas personales local-first
Exec="$BASE_DIR/Iniciar_EconomyTracker.sh"
Icon=$BASE_DIR/static/icon.svg
Terminal=false
Categories=Office;Finance;
StartupNotify=true
EOF
  chmod 644 "$DESKTOP_FILE"
  echo "Acceso directo registrado en el menú de aplicaciones: $DESKTOP_FILE"
fi

exec ./venv/bin/python launcher.py "$@"
