# launcher.py
"""Lanzador unificado para ejecutables portables (Windows/Linux) y scripts de 1 clic."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib import error, request
import webbrowser

import rutas


def _preparar_stdio_y_log() -> Path:
    """En modo --noconsole (Windows), stdout/stderr son None y Uvicorn fallaría."""
    user_data = rutas.directorio_portable() / "user_data"
    user_data.mkdir(parents=True, exist_ok=True)
    log_path = user_data / "economytracker.log"

    if sys.stdout is None or sys.stderr is None:
        try:
            fh = log_path.open("a", encoding="utf-8", buffering=1)
        except OSError:
            fh = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
        if sys.stdout is None:
            sys.stdout = fh
        if sys.stderr is None:
            sys.stderr = fh
    return user_data


def _ruta_instancia(user_data: Path) -> Path:
    return user_data / ".desktop_instance.json"


def _es_instancia_economytracker(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/sistema/escritorio/estado"
    try:
        with request.urlopen(url, timeout=0.7) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return isinstance(data, dict) and data.get("app") == "EconomyTracker"
    except (error.URLError, error.HTTPError, OSError, ValueError):
        return False


def _salud_ok(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/health"
    try:
        with request.urlopen(url, timeout=0.7) as resp:
            return resp.status == 200
    except (error.URLError, error.HTTPError, OSError):
        return False


def _puerto_disponible(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _obtener_puerto_libre(host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _leer_instancia_guardada(user_data: Path) -> int | None:
    ruta = _ruta_instancia(user_data)
    if not ruta.is_file():
        return None
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
        port = int(data.get("port", 0))
        return port if 1 <= port <= 65535 else None
    except (OSError, ValueError, TypeError):
        return None


def _guardar_instancia(user_data: Path, url: str, port: int) -> None:
    ruta = _ruta_instancia(user_data)
    try:
        payload = {"url": url, "port": port, "pid": os.getpid()}
        ruta.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _borrar_instancia_propia(user_data: Path) -> None:
    ruta = _ruta_instancia(user_data)
    if not ruta.is_file():
        return
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
        if int(data.get("pid", -1)) == os.getpid():
            ruta.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError):
        pass


def _buscar_navegador_app() -> str | None:
    if os.name == "nt":
        for nombre in ("msedge", "chrome", "brave"):
            encontrado = shutil.which(nombre)
            if encontrado:
                return encontrado
        pf_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        local = os.environ.get("LocalAppData", "")
        candidatos = [
            Path(pf_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(pf_x86) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(pf) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
        ]
        if local:
            candidatos.extend(
                [
                    Path(local) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                    Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe",
                    Path(local) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
                ]
            )
        for ruta in candidatos:
            if ruta.is_file():
                return str(ruta)
        return None

    for nombre in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "brave-browser",
        "microsoft-edge",
        "microsoft-edge-stable",
    ):
        encontrado = shutil.which(nombre)
        if encontrado:
            return encontrado
    return None


def abrir_ventana_app(url: str) -> None:
    """Abre la interfaz en ventana tipo aplicación (--app=) o navegador predeterminado."""
    binario = _buscar_navegador_app()
    if binario:
        kwargs: dict = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "stdin": subprocess.DEVNULL,
        }
        if os.name == "nt":
            create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if create_no_window:
                kwargs["creationflags"] = create_no_window
        else:
            kwargs["start_new_session"] = True
        try:
            subprocess.Popen([binario, f"--app={url}"], **kwargs)
            return
        except OSError:
            pass
    try:
        webbrowser.open(url, new=1)
    except Exception:
        pass


def _parsear_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Lanzador portable de EconomyTracker (escritorio o servidor LAN)."
    )
    parser.add_argument(
        "--servidor",
        action="store_true",
        help="Inicia en modo servidor LAN (0.0.0.0, sin abrir ventana ni auto-apagado).",
    )
    parser.add_argument(
        "--host",
        default="",
        help="Interfaz de escucha (por defecto 127.0.0.1 en escritorio, 0.0.0.0 en --servidor).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Puerto HTTP (por defecto ET_PORT o 8000).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="No abre ventana ni navegador automáticamente.",
    )
    parser.add_argument(
        "--no-auto-shutdown",
        action="store_true",
        help="Mantiene el servidor encendido aunque se cierre la ventana.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    user_data = _preparar_stdio_y_log()
    args = _parsear_args(argv)

    puerto_explicito = args.port is not None
    try:
        puerto_default = int(os.getenv("ET_PORT", "8000"))
    except ValueError:
        puerto_default = 8000
    port = args.port if args.port is not None else puerto_default

    if args.servidor:
        host = args.host.strip() or "0.0.0.0"
        abrir_ui = False
        os.environ["ET_DESKTOP_MODE"] = "0"
        os.environ["ET_DESKTOP_AUTO_SHUTDOWN"] = "0"
        os.environ.setdefault("ET_DISABLE_SELF_RESTART", "1")
    else:
        host = args.host.strip() or "127.0.0.1"
        abrir_ui = not args.no_browser

        # Reutilizar instancia si EconomyTracker ya estaba corriendo
        puertos_a_probar: list[int] = []
        puerto_guardado = _leer_instancia_guardada(user_data)
        if puerto_guardado:
            puertos_a_probar.append(puerto_guardado)
        if port not in puertos_a_probar:
            puertos_a_probar.append(port)

        for candidato in puertos_a_probar:
            if _es_instancia_economytracker(candidato):
                if abrir_ui:
                    abrir_ventana_app(f"http://127.0.0.1:{candidato}")
                return 0

        if not _puerto_disponible(host, port):
            if puerto_explicito:
                print(
                    f"Error: el puerto {port} ya está ocupado por otro proceso.",
                    file=sys.stderr,
                )
                return 1
            port = _obtener_puerto_libre(host)

        os.environ["ET_DESKTOP_MODE"] = "1"
        os.environ.setdefault("ET_DISABLE_SELF_RESTART", "1")
        os.environ["ET_DESKTOP_AUTO_SHUTDOWN"] = "0" if args.no_auto_shutdown else "1"

    os.environ.setdefault("SQL_ECHO", "false")

    import uvicorn
    from main import app as fastapi_app
    from services import escritorio as escritorio_service

    escritorio_service.reiniciar_estado_escritorio()

    config = uvicorn.Config(
        app=fastapi_app,
        host=host,
        port=port,
        log_config=None,
        loop="asyncio",
        http="h11",
        ws="none",
        lifespan="on",
    )
    server = uvicorn.Server(config)
    url_local = f"http://127.0.0.1:{port}"

    def _coordinador() -> None:
        deadline = time.monotonic() + 20.0
        listo = False
        while time.monotonic() < deadline and not server.should_exit:
            if _salud_ok(port):
                listo = True
                break
            time.sleep(0.15)

        if server.should_exit:
            return

        if not args.servidor and listo:
            _guardar_instancia(user_data, url_local, port)
            if abrir_ui:
                abrir_ventana_app(url_local)

        while not server.should_exit:
            time.sleep(0.4)
            if escritorio_service.debe_auto_apagar():
                escritorio_service.solicitar_apagado()
                server.should_exit = True
                break

    hilo = threading.Thread(target=_coordinador, name="et-desktop-coord", daemon=True)
    hilo.start()

    try:
        server.run()
    finally:
        escritorio_service.solicitar_apagado()
        if not args.servidor:
            _borrar_instancia_propia(user_data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
