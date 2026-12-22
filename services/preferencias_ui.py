# services/preferencias_ui.py
import base64
import binascii
import json
import os
from pathlib import Path
import re
import threading
import time
from fastapi import HTTPException, status
from pydantic import ValidationError

import rutas
import schemas


MAX_IMAGEN_BYTES = 5 * 1024 * 1024  # 5 MiB

MIME_POR_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}

NOMBRE_MEDIA_RE = re.compile(r"^(logo|fondo)\.(png|jpg|webp|gif)$")

_LOCK = threading.Lock()


def _directorio_datos() -> Path:
    custom = os.getenv("UI_DATA_DIR", "").strip()
    if custom:
        return Path(custom)
    return rutas.directorio_portable() / "user_data"


def _ruta_archivo_prefs() -> Path:
    return _directorio_datos() / "preferencias_ui.json"


def _ruta_media_dir() -> Path:
    return _directorio_datos() / "media"


def preferencias_por_defecto() -> schemas.PreferenciasUI:
    return schemas.PreferenciasUI(
        preset="moderno",
        modo="dark",
        marca=schemas.MarcaUI(
            titulo="EconomyTracker",
            subtitulo="Finanzas Personales",
            logo_tipo="icono",
            logo_icono="ET",
            logo_imagen_url=None,
        ),
        colores_oscuro=schemas.PaletaColoresUI(
            bg_app="#0c0d10",
            bg_sidebar="#101216",
            bg_surface="#14171c",
            bg_elevated="#1b1f26",
            border="#262b35",
            text_primary="#ededf0",
            text_secondary="#8f96a3",
            accent="#4c6ef5",
            btn_secondary_bg="#1b1f26",
            btn_secondary_text="#ededf0",
            ingreso="#22a06b",
            egreso="#e5484d",
            alerta="#d97706",
        ),
        colores_claro=schemas.PaletaColoresUI(
            bg_app="#f3f4f6",
            bg_sidebar="#fafafa",
            bg_surface="#ffffff",
            bg_elevated="#f4f5f7",
            border="#c7cdd6",
            text_primary="#111827",
            text_secondary="#525866",
            accent="#364fc7",
            btn_secondary_bg="#f4f5f7",
            btn_secondary_text="#111827",
            ingreso="#15803d",
            egreso="#dc2626",
            alerta="#b45309",
        ),
        estilo=schemas.EstiloUI(
            fondo_imagen_url=None,
            fondo_velo_opacidad=65,
            tarjetas_opacidad=100,
            tarjetas_blur=0,
            sombras="suave",
            radio_bordes=8,
            fuente="moderna",
            tamano_fuente=14,
        ),
        utilidades=schemas.UtilidadesUI(
            moneda="ARS",
            modo_privacidad=False,
            atajos_teclado=True,
            cuenta_predeterminada_id=None,
            categoria_predeterminada_id=None,
        ),
        dashboard=schemas.tablero_dashboard_por_defecto(),
    )


def _escribir_atomico_bytes(destino: Path, contenido: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(
        f".{destino.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    tmp.write_bytes(contenido)
    os.replace(tmp, destino)


def _guardar_prefs_sin_lock(prefs: schemas.PreferenciasUI) -> None:
    contenido = json.dumps(
        prefs.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    _escribir_atomico_bytes(_ruta_archivo_prefs(), contenido)


def _migrar_preferencias_legacy(prefs: schemas.PreferenciasUI) -> schemas.PreferenciasUI:
    claro = prefs.colores_claro
    if claro.border.lower() in ("#dce3ee", "#b0bfd4") and claro.bg_elevated.lower() in (
        "#f8fafd",
        "#eef2f7",
    ):
        claro.border = "#c7cdd6"
        claro.bg_elevated = "#f4f5f7"
        claro.bg_app = "#f3f4f6"
        claro.bg_sidebar = "#fafafa"
        claro.btn_secondary_bg = "#f4f5f7"
        claro.text_secondary = "#525866"
        claro.accent = "#364fc7"
        claro.ingreso = "#15803d"
        claro.egreso = "#dc2626"
        claro.alerta = "#b45309"
    elif claro.border.lower() == "#e5e7eb" and claro.bg_elevated.lower() == "#f3f4f6":
        claro.border = "#b5bcc7"
        claro.bg_elevated = "#eaedf1"
        if claro.bg_app.lower() == "#fafafa":
            claro.bg_app = "#f1f3f5"
        if claro.btn_secondary_bg.lower() == "#f3f4f6":
            claro.btn_secondary_bg = "#eaedf1"

    oscuro = prefs.colores_oscuro
    if prefs.preset == "moderno" and oscuro.bg_app.lower() == "#0f141c":
        oscuro.bg_app = "#0c0d10"
        oscuro.bg_sidebar = "#101216"
        oscuro.bg_surface = "#14171c"
        oscuro.bg_elevated = "#1b1f26"
        oscuro.border = "#262b35"
        oscuro.text_primary = "#ededf0"
        oscuro.text_secondary = "#8f96a3"
        oscuro.accent = "#4c6ef5"
        oscuro.btn_secondary_bg = "#1b1f26"
        oscuro.btn_secondary_text = "#ededf0"
        oscuro.ingreso = "#22a06b"
        oscuro.egreso = "#e5484d"
        oscuro.alerta = "#d97706"
        if prefs.estilo.radio_bordes == 12:
            prefs.estilo.radio_bordes = 8
        if prefs.marca.logo_icono == "₿":
            prefs.marca.logo_icono = "ET"

    return prefs


def _leer_prefs_sin_lock() -> schemas.PreferenciasUI:
    ruta = _ruta_archivo_prefs()
    if not ruta.exists():
        return preferencias_por_defecto()
    try:
        raw = json.loads(ruta.read_text(encoding="utf-8"))
        prefs = schemas.PreferenciasUI.model_validate(raw)
        return _migrar_preferencias_legacy(prefs)
    except Exception:
        return preferencias_por_defecto()


def _deep_merge(base: dict, parche: dict) -> dict:
    resultado = dict(base)
    for clave, valor in parche.items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = _deep_merge(resultado[clave], valor)
        else:
            resultado[clave] = valor
    return resultado


def _detectar_ext_imagen(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if len(raw) >= 6 and raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def _limpiar_media_destino(media_dir: Path, destino: str) -> None:
    if not media_dir.exists():
        return
    for ext in MIME_POR_EXT:
        candidato = media_dir / f"{destino}.{ext}"
        if candidato.exists() and candidato.is_file():
            candidato.unlink()


def obtener_preferencias() -> schemas.PreferenciasUI:
    with _LOCK:
        return _leer_prefs_sin_lock()


def reemplazar_preferencias(nuevas: schemas.PreferenciasUI) -> schemas.PreferenciasUI:
    with _LOCK:
        _guardar_prefs_sin_lock(nuevas)
        return nuevas


def actualizar_preferencias(
    parcial: schemas.PreferenciasUIUpdate,
) -> schemas.PreferenciasUI:
    with _LOCK:
        actual = _leer_prefs_sin_lock().model_dump()
        cambios = parcial.model_dump(exclude_unset=True)
        fusionado = _deep_merge(actual, cambios)
        try:
            validado = schemas.PreferenciasUI.model_validate(fusionado)
        except ValidationError as exc:
            errores = [
                {
                    "loc": ["body", *err.get("loc", ())],
                    "msg": err.get("msg", "Valor inválido"),
                }
                for err in exc.errors(include_url=False, include_input=False)
            ]
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=errores,
            ) from exc
        _guardar_prefs_sin_lock(validado)
        return validado


def restaurar_preferencias() -> schemas.PreferenciasUI:
    with _LOCK:
        media_dir = _ruta_media_dir()
        _limpiar_media_destino(media_dir, "logo")
        _limpiar_media_destino(media_dir, "fondo")
        defecto = preferencias_por_defecto()
        _guardar_prefs_sin_lock(defecto)
        return defecto


def guardar_imagen_ui(req: schemas.ImagenSubidaRequest) -> schemas.ImagenSubidaResponse:
    raw_b64 = req.contenido_base64.strip()
    if "," in raw_b64 and raw_b64.lower().startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]

    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El contenido de la imagen no es Base64 válido.",
        ) from exc

    if len(raw_bytes) == 0 or len(raw_bytes) > MAX_IMAGEN_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La imagen debe pesar entre 1 byte y 5 MB.",
        )

    ext = _detectar_ext_imagen(raw_bytes)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato de imagen no soportado. Use PNG, JPG, WEBP o GIF.",
        )

    with _LOCK:
        media_dir = _ruta_media_dir()
        _limpiar_media_destino(media_dir, req.destino)
        archivo = media_dir / f"{req.destino}.{ext}"
        _escribir_atomico_bytes(archivo, raw_bytes)

        version_ts = int(time.time() * 1000)
        url = f"/preferencias/media/{req.destino}.{ext}?v={version_ts}"

        prefs = _leer_prefs_sin_lock()
        if req.destino == "logo":
            prefs.marca.logo_tipo = "imagen"
            prefs.marca.logo_imagen_url = url
        else:
            prefs.estilo.fondo_imagen_url = url
        _guardar_prefs_sin_lock(prefs)

        return schemas.ImagenSubidaResponse(destino=req.destino, url=url)


def obtener_archivo_media(nombre_archivo: str) -> tuple[Path, str]:
    match = NOMBRE_MEDIA_RE.fullmatch(nombre_archivo)
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso multimedia no encontrado.",
        )

    ext = match.group(2)
    ruta = _ruta_media_dir() / nombre_archivo
    if not ruta.exists() or ruta.is_symlink() or not ruta.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso multimedia no encontrado.",
        )
    return ruta, MIME_POR_EXT[ext]
