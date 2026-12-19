@echo off
setlocal
cd /d "%~dp0\.."

if not exist "venv\Scripts\python.exe" (
  echo Creando entorno virtual...
  python -m venv venv || exit /b 1
)

call "venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-build.txt || exit /b 1
python scripts\build_executable.py || exit /b 1

echo.
echo Listo! Revisa la carpeta dist\EconomyTracker-Portable\
pause
