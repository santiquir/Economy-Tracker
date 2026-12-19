#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/santiquir/Economy-Tracker.git"
BRANCH="main"
APP_DIR="$HOME/EconomyTracker"
SHORTCUTS_DIR="$HOME/.shortcuts"

echo "==================================================="
echo " Instalador automático de EconomyTracker (Android)"
echo "==================================================="

if ! command -v pkg >/dev/null 2>&1; then
  echo "[ERROR] Este instalador está pensado para Termux en Android (instalar desde F-Droid)." >&2
  exit 1
fi

echo "[1/4] Instalando Python, Git y utilidades de Termux..."
pkg update -y
pkg install -y python git termux-tools

echo "[2/4] Descargando EconomyTracker ($BRANCH)..."
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
else
  git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

echo "[3/4] Preparando entorno virtual y dependencias..."
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  python -m venv "$APP_DIR/venv"
fi
"$APP_DIR/venv/bin/python" -m pip install --upgrade pip
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"

echo "[4/4] Creando íconos de 1 toque para Termux:Widget..."
mkdir -p "$SHORTCUTS_DIR"
chmod 700 "$SHORTCUTS_DIR"

cat > "$SHORTCUTS_DIR/EconomyTracker" <<'EOF'
#!/data/data/com.termux/files/usr/bin/bash
APP_DIR="$HOME/EconomyTracker"
DATA_DIR="$APP_DIR/user_data"
PID_FILE="$DATA_DIR/android_uvicorn.pid"
LOG_FILE="$DATA_DIR/android_uvicorn.log"
URL="http://127.0.0.1:8000"

mkdir -p "$DATA_DIR"

esta_activo() {
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=0.8).read()" >/dev/null 2>&1
}

abrir_app() {
  if command -v termux-open-url >/dev/null 2>&1; then
    termux-open-url "$URL"
  elif command -v am >/dev/null 2>&1; then
    am start -a android.intent.action.VIEW -d "$URL" >/dev/null 2>&1 || true
  fi
}

if ! esta_activo; then
  if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock || true
  fi
  cd "$APP_DIR" || exit 1
  nohup "$APP_DIR/venv/bin/uvicorn" main:app --host 127.0.0.1 --port 8000 >"$LOG_FILE" 2>&1 &
  echo $! > "$PID_FILE"

  for _ in $(seq 1 24); do
    if esta_activo; then
      break
    fi
    sleep 0.5
  done
fi

abrir_app
EOF

cat > "$SHORTCUTS_DIR/Detener EconomyTracker" <<'EOF'
#!/data/data/com.termux/files/usr/bin/bash
PID_FILE="$HOME/EconomyTracker/user_data/android_uvicorn.pid"

if [ -f "$PID_FILE" ]; then
  PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null || true
    sleep 0.5
  fi
  rm -f "$PID_FILE"
fi

if command -v termux-wake-unlock >/dev/null 2>&1; then
  termux-wake-unlock || true
fi

echo "EconomyTracker detenido."
EOF

chmod 700 "$SHORTCUTS_DIR/EconomyTracker" "$SHORTCUTS_DIR/Detener EconomyTracker"

echo ""
echo "✅ Instalación completada."
echo "Próximos pasos para abrir con 1 toque desde tu pantalla de inicio:"
echo "  1. Instalá Termux:Widget desde F-Droid (si todavía no lo tenés)."
echo "  2. Mantené presionada tu pantalla de inicio -> Widgets -> Termux:Widget."
echo "  3. Tocá 'EconomyTracker' para abrir la app al instante (y 'Detener EconomyTracker' cuando termines)."
