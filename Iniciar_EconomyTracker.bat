@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
  echo ===================================================
  echo  Primera ejecucion de EconomyTracker
  echo  Preparando entorno virtual y dependencias...
  echo ===================================================
  where python >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] No se encontro Python en el sistema.
    echo Instala Python 3.11+ desde https://www.python.org/downloads/
    echo (marca la casilla "Add Python to PATH" al instalar).
    pause
    exit /b 1
  )
  python -m venv venv || (
    echo [ERROR] No se pudo crear el entorno virtual.
    pause
    exit /b 1
  )
  "venv\Scripts\python.exe" -m pip install --upgrade pip
  "venv\Scripts\pip.exe" install -r requirements.txt || (
    echo [ERROR] Fallo la instalacion de dependencias.
    pause
    exit /b 1
  )

  echo Creando acceso directo en el Escritorio...
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ws = New-Object -ComObject WScript.Shell; " ^
    "$desk = [Environment]::GetFolderPath('Desktop'); " ^
    "$lnk = $ws.CreateShortcut((Join-Path $desk 'EconomyTracker.lnk')); " ^
    "$lnk.TargetPath = 'wscript.exe'; " ^
    "$lnk.Arguments = '\"%~dp0Iniciar_EconomyTracker.vbs\"'; " ^
    "$lnk.WorkingDirectory = '%~dp0'; " ^
    "$lnk.IconLocation = '%~dp0static\icon.ico'; " ^
    "$lnk.Description = 'EconomyTracker — Finanzas Personales'; " ^
    "$lnk.Save()"
)

if exist "venv\Scripts\pythonw.exe" (
  start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0launcher.py" %*
) else (
  "venv\Scripts\python.exe" "%~dp0launcher.py" %*
)
