# Instalación y uso diario

[← Volver al README](../README.md) · [Índice de documentación](README.md) · [Montar un servidor →](servidor.md)

EconomyTracker está pensado para que abrirlo todos los días sea tan simple como cualquier programa de escritorio: **sin consola negra, con ventana propia tipo aplicación, cierre automático al cerrar la ventana y modo portable** (`finanzas.db`, `.env` y `user_data/` se guardan junto al ejecutable).

---

## Tabla de contenidos

- [Windows](#windows)
  - [Opción A (recomendada): Ejecutable portable sin instalar Python](#opción-a-recomendada-ejecutable-portable-sin-instalar-python)
  - [Opción B: Lanzador de 1 clic desde el repositorio](#opción-b-lanzador-de-1-clic-desde-el-repositorio)
  - [Opción C: Instalación manual por PowerShell](#opción-c-instalación-manual-por-powershell)
- [Linux](#linux)
  - [Opción A (recomendada): Ejecutable portable sin instalar Python](#opción-a-recomendada-ejecutable-portable-sin-instalar-python-1)
  - [Opción B: Lanzador de 1 clic desde el repositorio](#opción-b-lanzador-de-1-clic-desde-el-repositorio-1)
  - [Opción C: Instalación manual por terminal](#opción-c-instalación-manual-por-terminal)
- [Android](#android)
  - [Modo A (recomendado): App web instalable (PWA) conectada a tu PC o servidor](#modo-a-recomendado-app-web-instalable-pwa-conectada-a-tu-pc-o-servidor)
  - [Modo B: Auto-hospedado en el celular con 1 comando + ícono de 1 toque](#modo-b-auto-hospedado-en-el-celular-con-1-comando--ícono-de-1-toque)
- [Compilar tu propio ejecutable](#compilar-tu-propio-ejecutable)

---

## Windows

### Opción A (recomendada): Ejecutable portable sin instalar Python

1. Descargá `EconomyTracker-Windows-x64.zip` desde [**GitHub Releases**](https://github.com/santiquir/Economy-Tracker/releases) y descomprimilo en la carpeta que prefieras.
2. Hacé doble clic en **`EconomyTracker.exe`**.
   - Se abre en una ventana propia tipo aplicación (sin barra de direcciones ni consola negra).
   - Al cerrar la ventana, el servidor local se apaga automáticamente.
   - Si ya estaba abierto y volvés a hacer doble clic, reutiliza la instancia activa sin duplicar procesos.
   - Para actualizar a una versión nueva, reemplazá únicamente `EconomyTracker.exe` conservando `finanzas.db`, `.env` y `user_data/`.

> **Modo servidor LAN desde el ejecutable:** para dejarlo accesible para otros dispositivos de tu red local, ejecutá `EconomyTracker.exe --servidor`.

### Opción B: Lanzador de 1 clic desde el repositorio

*(Requiere Python 3.11+ instalado con la casilla "Add Python to PATH" marcada).*

1. Cloná o descargá el repositorio (`main`).
2. Hacé doble clic en **`Iniciar_EconomyTracker.vbs`**.
   - La primera vez crea el entorno virtual `venv`, instala las dependencias en una ventana visible y genera el acceso directo **`EconomyTracker`** en tu Escritorio.
   - En el uso cotidiano, doble clic en el ícono del Escritorio abre la aplicación directo sin ventana de consola.

### Opción C: Instalación manual por PowerShell

```powershell
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

> **Nota sobre políticas de PowerShell:** si Windows bloquea `Activate.ps1`, ejecutá antes:
> `Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process`

Luego abrí `http://127.0.0.1:8000` (la documentación interactiva OpenAPI queda disponible en `http://127.0.0.1:8000/docs`).

---

## Linux

### Opción A (recomendada): Ejecutable portable sin instalar Python

1. Descargá `EconomyTracker-Linux-x64.tar.gz` desde [**GitHub Releases**](https://github.com/santiquir/Economy-Tracker/releases) y extraelo:

```bash
mkdir -p EconomyTracker && tar -xzf EconomyTracker-Linux-x64.tar.gz -C EconomyTracker
cd EconomyTracker
chmod +x EconomyTracker
./EconomyTracker
```

- Abre la ventana tipo app y apaga el servidor local automáticamente al cerrarla.
- Tus datos (`finanzas.db`, `.env` y `user_data/`) se almacenan en esa misma carpeta.
- Para modo servidor LAN: `./EconomyTracker --servidor`.

### Opción B: Lanzador de 1 clic desde el repositorio

1. Cloná el repositorio (`main`) y ejecutá una vez:

```bash
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
./Iniciar_EconomyTracker.sh
```

- Crea `venv`, instala las dependencias y registra la aplicación en tu menú de escritorio (`~/.local/share/applications/economytracker.desktop`).
- A partir de ahí podés abrir **EconomyTracker** todos los días desde el menú de aplicaciones sin usar la terminal.

### Opción C: Instalación manual por terminal

1. Instalá Python, `venv` y Git según tu distribución:
   - **Debian / Ubuntu:** `sudo apt update && sudo apt install -y python3 python3-venv python3-pip git`
   - **Fedora:** `sudo dnf install -y python3 python3-pip git`
   - **Arch Linux:** `sudo pacman -S --needed python git`
2. Configurá el entorno e iniciá la aplicación:

```bash
git clone -b main https://github.com/santiquir/Economy-Tracker.git
cd Economy-Tracker
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

3. Abrí `http://127.0.0.1:8000` en tu navegador.

---

## Android

### Modo A (recomendado): App web instalable (PWA) conectada a tu PC o servidor

1. Dejá corriendo EconomyTracker en tu PC o servidor en modo red (`EconomyTracker.exe --servidor`, Docker o `uvicorn main:app --host 0.0.0.0 --port 8000`; ver [Montar un servidor](servidor.md)).
2. En Android, abrí Chrome y entrá a la dirección del servidor (por ejemplo `http://192.168.1.50:8000`, tu IP de Tailscale o tu dominio HTTPS).
3. Tocá el menú del navegador (`⋮`) → **"Instalar app"** o **"Agregar a la pantalla principal"**.
4. EconomyTracker quedará instalada en pantalla completa con su propio ícono.

### Modo B: Auto-hospedado en el celular con 1 comando + ícono de 1 toque

Si querés que tanto la base de datos como el servidor corran 100% dentro de tu teléfono sin depender de ninguna PC:

1. Instalá **Termux** y **Termux:Widget** desde **F-Droid** *(la versión de Play Store está obsoleta)*.
2. Abrí Termux y pegá **este único comando**:

```bash
curl -fsSL https://raw.githubusercontent.com/santiquir/Economy-Tracker/main/scripts/instalar_android.sh | bash
```

3. Mantené presionada la pantalla de inicio de Android → **Widgets** → **Termux:Widget** y agregalo.
4. Para usarla a diario, tocá **`EconomyTracker`** (inicia el servidor local con `wake-lock` y abre la interfaz automáticamente) y **`Detener EconomyTracker`** cuando quieras apagarlo.

---

## Compilar tu propio ejecutable

Si preferís compilar el ejecutable portable desde el código fuente en tu propia máquina:

- **Windows:** doble clic en [`scripts\compilar_windows.bat`](../scripts/compilar_windows.bat).
- **Linux:** ejecutá `./scripts/compilar_linux.sh` ([`scripts/compilar_linux.sh`](../scripts/compilar_linux.sh)).

El paquete portable listo para mover a cualquier carpeta se genera en `dist/EconomyTracker-Portable/`. Además, el workflow [`.github/workflows/build-executables.yml`](../.github/workflows/build-executables.yml) compila automáticamente los binarios de Windows y Linux y los adjunta a cada **GitHub Release** cuando se publica un tag `v*`.
