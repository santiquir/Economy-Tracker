# services/escritorio.py
"""Estado de sesión local y apagado automático para el modo escritorio."""

import os
import threading
import time

_LOCK = threading.Lock()
_started_at: float = time.monotonic()
_ever_connected: bool = False
_active_clients: set[str] = set()
_last_disconnect_at: float | None = None
_shutting_down: bool = False


def modo_escritorio_activo() -> bool:
    return os.getenv("ET_DESKTOP_MODE", "").strip().lower() in ("1", "true", "yes")


def auto_apagado_activo() -> bool:
    return modo_escritorio_activo() and (
        os.getenv("ET_DESKTOP_AUTO_SHUTDOWN", "1").strip().lower()
        not in ("0", "false", "no")
    )


def _leer_segundos_env(nombre: str, defecto: float) -> float:
    raw = os.getenv(nombre, "").strip()
    if not raw:
        return defecto
    try:
        valor = float(raw)
    except ValueError:
        return defecto
    return max(0.2, valor)


def reiniciar_estado_escritorio() -> None:
    global _started_at, _ever_connected, _active_clients, _last_disconnect_at, _shutting_down
    with _LOCK:
        _started_at = time.monotonic()
        _ever_connected = False
        _active_clients = set()
        _last_disconnect_at = None
        _shutting_down = False


def registrar_cliente(cid: str) -> None:
    global _ever_connected, _last_disconnect_at
    with _LOCK:
        _ever_connected = True
        _active_clients.add(cid)
        _last_disconnect_at = None


def desregistrar_cliente(cid: str) -> None:
    global _last_disconnect_at
    with _LOCK:
        _active_clients.discard(cid)
        if _ever_connected and not _active_clients and _last_disconnect_at is None:
            _last_disconnect_at = time.monotonic()


def marcar_cierre_cliente(cid: str) -> None:
    global _ever_connected, _last_disconnect_at
    with _LOCK:
        _ever_connected = True
        _active_clients.discard(cid)
        if not _active_clients:
            _last_disconnect_at = time.monotonic()


def solicitar_apagado() -> None:
    global _shutting_down
    with _LOCK:
        _shutting_down = True


def apagando() -> bool:
    with _LOCK:
        return _shutting_down


def debe_auto_apagar() -> bool:
    if not auto_apagado_activo():
        return False
    startup_grace = _leer_segundos_env("ET_DESKTOP_STARTUP_GRACE_SECONDS", 45.0)
    close_grace = _leer_segundos_env("ET_DESKTOP_CLOSE_GRACE_SECONDS", 5.0)
    ahora = time.monotonic()
    with _LOCK:
        if _shutting_down:
            return False
        if not _ever_connected:
            return (ahora - _started_at) >= startup_grace
        if not _active_clients and _last_disconnect_at is not None:
            return (ahora - _last_disconnect_at) >= close_grace
        return False
