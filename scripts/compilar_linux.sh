#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -x "venv/bin/python" ]; then
  echo "Creando entorno virtual..."
  python3 -m venv venv
fi

./venv/bin/python -m pip install --upgrade pip
./venv/bin/pip install -r requirements.txt -r requirements-build.txt
./venv/bin/python scripts/build_executable.py

echo ""
echo "Listo! Revisá la carpeta dist/EconomyTracker-Portable/"
