# services/divisas.py
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import http.client
import json
import math
import os
from pathlib import Path
import threading
import time
from urllib import error, request
from urllib.parse import urlparse
from fastapi import HTTPException, status
from pydantic import ValidationError

import schemas
from services import preferencias_ui as prefs_service

CENTAVO = Decimal("0.01")
CIEN = Decimal("100")
MAX_RESPUESTA_BYTES = 512 * 1024  # 512 KiB
MAX_COTIZACION = Decimal("999999999999.99")
COALESCING_FORZADO_SEG = 1.0
COOLDOWN_CONVERSION_RED_SEG = 15.0

ALIASES_DOLAR = {
    "mep": "bolsa",
    "ccl": "contadoconliqui",
}

_FETCH_LOCK = threading.Lock()
_CACHE_LOCK = threading.Lock()
_MEM_CACHE: dict | None = None
_ULTIMO_FALLO_CONV_MONO: float | None = None
_ULTIMO_FALLO_CONV_URL: str = ""


def _url_base_dolarapi() -> str:
    raw = os.getenv("DOLARAPI_URL_BASE", "https://dolarapi.com").strip().rstrip("/")
    parsed = urlparse(raw)
    if (
        parsed.scheme in ("http", "https")
        and parsed.netloc
        and not parsed.query
        and not parsed.fragment
        and not parsed.params
        and parsed.username is None
        and parsed.password is None
    ):
        return raw
    return "https://dolarapi.com"


def _timeout_segundos() -> float:
    raw = os.getenv("DOLARAPI_TIMEOUT_SEGUNDOS", "4").strip()
    try:
        val = float(raw)
    except ValueError:
        return 4.0
    if not math.isfinite(val):
        return 4.0
    return min(15.0, max(1.0, val))


def _ttl_cache_segundos() -> int:
    raw = os.getenv("DOLARAPI_CACHE_TTL_SEGUNDOS", "300").strip()
    try:
        val = int(raw)
    except ValueError:
        return 300
    return max(0, val)


def _ruta_cache_divisas() -> Path:
    return prefs_service._directorio_datos() / "cache_divisas.json"


def _a_decimal_positivo_opcional(valor) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        dec = Decimal(str(valor)).quantize(CENTAVO)
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not dec.is_finite() or dec <= Decimal("0.00") or dec > MAX_COTIZACION:
        return None
    return dec


def _parsear_fecha_iso(valor) -> datetime | None:
    if not isinstance(valor, str) or not valor.strip():
        return None
    limpia = valor.strip()
    if limpia.endswith("Z"):
        limpia = f"{limpia[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(limpia)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_json_lista(url: str, timeout: float) -> list[dict] | None:
    req = request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "EconomyTracker/1.3 (Personal Finance Dashboard)",
        },
        method="GET",
    )
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) >= 400:
                return None
            raw = resp.read(MAX_RESPUESTA_BYTES + 1)
            if len(raw) > MAX_RESPUESTA_BYTES:
                return None
        data = json.loads(raw.decode("utf-8"))
    except (
        error.HTTPError,
        error.URLError,
        http.client.HTTPException,
        TimeoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ):
        return None

    if not isinstance(data, list):
        return None
    return [item for item in data if isinstance(item, dict)]


def _normalizar_lista_dolares(raw_items: list[dict]) -> list[schemas.CotizacionDivisaItem]:
    items_base: list[dict] = []
    venta_oficial: Decimal | None = None

    for raw in raw_items:
        casa = str(raw.get("casa") or "").strip().lower()
        nombre = str(raw.get("nombre") or casa).strip()
        moneda = str(raw.get("moneda") or "USD").strip().upper() or "USD"
        if not casa or not nombre:
            continue
        compra = _a_decimal_positivo_opcional(raw.get("compra"))
        venta = _a_decimal_positivo_opcional(raw.get("venta"))
        # Descartar ítems corruptos o sin ninguna cotización positiva válida
        if compra is None and venta is None:
            continue
        fecha_act = _parsear_fecha_iso(raw.get("fechaActualizacion"))
        if casa == "oficial" and venta is not None:
            venta_oficial = venta
        items_base.append(
            {
                "codigo": casa[:40],
                "casa": casa[:40],
                "nombre": nombre[:80],
                "moneda": moneda[:12],
                "compra": compra,
                "venta": venta,
                "fecha_actualizacion": fecha_act,
            }
        )

    resultado: list[schemas.CotizacionDivisaItem] = []
    for item in items_base:
        brecha: Decimal | None = None
        if (
            venta_oficial is not None
            and venta_oficial > Decimal("0.00")
            and item["venta"] is not None
        ):
            try:
                brecha = (
                    ((item["venta"] - venta_oficial) / venta_oficial) * CIEN
                ).quantize(CENTAVO)
            except (InvalidOperation, ZeroDivisionError):
                brecha = None
        resultado.append(
            schemas.CotizacionDivisaItem(
                **item,
                brecha_oficial_porcentaje=brecha,
            )
        )
    return resultado


def _normalizar_lista_monedas(raw_items: list[dict]) -> list[schemas.CotizacionDivisaItem]:
    resultado: list[schemas.CotizacionDivisaItem] = []
    for raw in raw_items:
        moneda = str(raw.get("moneda") or "").strip().upper()
        if not moneda or moneda == "USD":
            continue
        casa = str(raw.get("casa") or moneda.lower()).strip().lower()
        nombre = str(raw.get("nombre") or moneda).strip()
        compra = _a_decimal_positivo_opcional(raw.get("compra"))
        venta = _a_decimal_positivo_opcional(raw.get("venta"))
        if compra is None and venta is None:
            continue
        fecha_act = _parsear_fecha_iso(raw.get("fechaActualizacion"))
        resultado.append(
            schemas.CotizacionDivisaItem(
                codigo=moneda.lower()[:40],
                casa=casa[:40],
                nombre=nombre[:80],
                moneda=moneda[:12],
                compra=compra,
                venta=venta,
                brecha_oficial_porcentaje=None,
                fecha_actualizacion=fecha_act,
            )
        )
    return resultado


def _cargar_cache_disco_sin_lock(ruta: Path) -> dict | None:
    if not ruta.exists() or not ruta.is_file():
        return None
    try:
        mtime_ns = ruta.stat().st_mtime_ns
        raw = json.loads(ruta.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        ultimo_exito = _parsear_fecha_iso(raw.get("ultimo_exito_en"))
        if ultimo_exito is None:
            return None

        raw_dolares = raw.get("dolares", [])
        raw_monedas = raw.get("monedas", [])
        if not isinstance(raw_dolares, list) or not isinstance(raw_monedas, list):
            return None

        dolares = [
            schemas.CotizacionDivisaItem.model_validate(d) for d in raw_dolares
        ]
        monedas = [
            schemas.CotizacionDivisaItem.model_validate(m) for m in raw_monedas
        ]
        if not dolares and not monedas:
            return None
        return {
            "ruta": str(ruta),
            "mtime_ns": mtime_ns,
            "url_base": str(raw.get("url_base") or ""),
            "ultimo_exito_en": ultimo_exito,
            "ultimo_exito_mono": None,
            "dolares": dolares,
            "monedas": monedas,
        }
    except (OSError, json.JSONDecodeError, ValidationError, ValueError, TypeError):
        return None


def _obtener_cache_actual() -> dict | None:
    global _MEM_CACHE
    ruta = _ruta_cache_divisas()
    url_base = _url_base_dolarapi()
    with _CACHE_LOCK:
        mtime_actual = None
        if ruta.exists() and ruta.is_file():
            try:
                mtime_actual = ruta.stat().st_mtime_ns
            except OSError:
                mtime_actual = None

        if (
            _MEM_CACHE is not None
            and _MEM_CACHE.get("ruta") == str(ruta)
            and _MEM_CACHE.get("url_base") == url_base
            and (mtime_actual is None or _MEM_CACHE.get("mtime_ns") == mtime_actual)
        ):
            return _MEM_CACHE

        cargado = _cargar_cache_disco_sin_lock(ruta)
        if cargado is not None and cargado.get("url_base") in ("", url_base):
            _MEM_CACHE = cargado
            return _MEM_CACHE
        return None


def _guardar_cache(
    dolares: list[schemas.CotizacionDivisaItem],
    monedas: list[schemas.CotizacionDivisaItem],
) -> dict:
    global _MEM_CACHE
    ruta = _ruta_cache_divisas()
    url_base = _url_base_dolarapi()
    ahora_utc = datetime.now(timezone.utc)
    ahora_mono = time.monotonic()

    entrada = {
        "ruta": str(ruta),
        "mtime_ns": None,
        "url_base": url_base,
        "ultimo_exito_en": ahora_utc,
        "ultimo_exito_mono": ahora_mono,
        "dolares": dolares,
        "monedas": monedas,
    }
    serializable = {
        "url_base": url_base,
        "ultimo_exito_en": ahora_utc.isoformat(),
        "dolares": [d.model_dump(mode="json") for d in dolares],
        "monedas": [m.model_dump(mode="json") for m in monedas],
    }
    contenido = json.dumps(serializable, ensure_ascii=False, indent=2).encode("utf-8")

    with _CACHE_LOCK:
        try:
            prefs_service._escribir_atomico_bytes(ruta, contenido)
            entrada["mtime_ns"] = ruta.stat().st_mtime_ns
        except OSError:
            # Si falla el disco, mantener el resultado en memoria sin romper la petición
            pass
        _MEM_CACHE = entrada
    return entrada


def _es_cache_fresco(cache: dict | None, ttl: int) -> bool:
    if not cache or ttl <= 0 or not cache.get("dolares"):
        return False
    mono = cache.get("ultimo_exito_mono")
    if mono is not None:
        return (time.monotonic() - mono) < ttl
    ultimo_utc: datetime | None = cache.get("ultimo_exito_en")
    if ultimo_utc is None:
        return False
    edad = (datetime.now(timezone.utc) - ultimo_utc).total_seconds()
    return 0 <= edad < ttl


def _respuesta_desde_cache(
    cache: dict,
    *,
    en_linea: bool,
    desactualizado: bool,
    origen: schemas.OrigenCotizacionLiteral,
    detalle: str,
) -> schemas.CotizacionesDivisasResponse:
    return schemas.CotizacionesDivisasResponse(
        disponible=True,
        en_linea=en_linea,
        desactualizado=desactualizado,
        origen=origen,
        consultado_en=datetime.now(timezone.utc),
        ultimo_exito_en=cache["ultimo_exito_en"],
        detalle_estado=detalle,
        dolares=cache["dolares"],
        monedas=cache["monedas"],
    )


def obtener_cotizaciones_divisas(
    forzar: bool = False,
) -> schemas.CotizacionesDivisasResponse:
    ttl = _ttl_cache_segundos()
    cache = _obtener_cache_actual()

    if not forzar and _es_cache_fresco(cache, ttl):
        return _respuesta_desde_cache(
            cache,
            en_linea=True,
            desactualizado=False,
            origen="cache_fresco",
            detalle="Cotizaciones recientes obtenidas de DolarApi.",
        )

    with _FETCH_LOCK:
        cache = _obtener_cache_actual()
        if not forzar and _es_cache_fresco(cache, ttl):
            return _respuesta_desde_cache(
                cache,
                en_linea=True,
                desactualizado=False,
                origen="cache_fresco",
                detalle="Cotizaciones recientes obtenidas de DolarApi.",
            )
        if (
            forzar
            and cache is not None
            and cache.get("ultimo_exito_mono") is not None
            and (time.monotonic() - cache["ultimo_exito_mono"]) < COALESCING_FORZADO_SEG
        ):
            return _respuesta_desde_cache(
                cache,
                en_linea=True,
                desactualizado=False,
                origen="cache_fresco",
                detalle="Cotizaciones recién actualizadas desde DolarApi.",
            )

        base = _url_base_dolarapi()
        timeout = _timeout_segundos()
        raw_dolares = _fetch_json_lista(f"{base}/v1/dolares", timeout)
        raw_monedas = _fetch_json_lista(f"{base}/v1/cotizaciones", timeout)

        dolares = _normalizar_lista_dolares(raw_dolares) if raw_dolares else []
        monedas = _normalizar_lista_monedas(raw_monedas) if raw_monedas else []

        # Solo se considera actualización en vivo completa si llegaron dólares válidos
        if dolares:
            monedas_finales = monedas if monedas else (cache["monedas"] if cache else [])
            parcial = bool(cache and cache["monedas"] and not monedas)
            nuevo = _guardar_cache(dolares, monedas_finales)
            return _respuesta_desde_cache(
                nuevo,
                en_linea=not parcial,
                desactualizado=parcial,
                origen="en_vivo" if not parcial else "cache_offline",
                detalle=(
                    "Cotizaciones actualizadas en vivo desde DolarApi."
                    if not parcial
                    else "Dólares actualizados en vivo; otras monedas conservan el último valor guardado."
                ),
            )

        # Si fallaron los dólares pero había caché previo, preservar el último caché válido intacto
        if cache is not None:
            return _respuesta_desde_cache(
                cache,
                en_linea=False,
                desactualizado=True,
                origen="cache_offline",
                detalle="Sin conexión con DolarApi. Mostrando la última cotización guardada.",
            )

        # Primera carga sin caché previo donde solo respondieron monedas extranjeras
        if monedas:
            return schemas.CotizacionesDivisasResponse(
                disponible=True,
                en_linea=False,
                desactualizado=True,
                origen="cache_offline",
                consultado_en=datetime.now(timezone.utc),
                ultimo_exito_en=None,
                detalle_estado="Dólares temporalmente no disponibles; mostrando monedas extranjeras.",
                dolares=[],
                monedas=monedas,
            )

        return schemas.CotizacionesDivisasResponse(
            disponible=False,
            en_linea=False,
            desactualizado=False,
            origen="sin_datos",
            consultado_en=datetime.now(timezone.utc),
            ultimo_exito_en=None,
            detalle_estado="Sin conexión a internet y aún no hay cotizaciones guardadas.",
            dolares=[],
            monedas=[],
        )


def obtener_dolar_por_casa(
    casa: str,
    forzar: bool = False,
) -> schemas.CotizacionIndividualResponse:
    casa_limpia = casa.strip().lower()
    casa_canonica = ALIASES_DOLAR.get(casa_limpia, casa_limpia)
    res = obtener_cotizaciones_divisas(forzar=forzar)

    if not res.disponible or (not res.dolares and not res.en_linea):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Sin conexión con DolarApi y no hay cotización guardada "
                f"para '{casa_canonica}'."
            ),
        )

    encontrada = next(
        (d for d in res.dolares if d.codigo == casa_canonica or d.casa == casa_canonica),
        None,
    )
    if encontrada is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cotización de dólar '{casa}' no existe.",
        )

    return schemas.CotizacionIndividualResponse(
        en_linea=res.en_linea,
        desactualizado=res.desactualizado,
        origen=res.origen,
        ultimo_exito_en=res.ultimo_exito_en,
        detalle_estado=res.detalle_estado,
        cotizacion=encontrada,
    )


def _respuesta_sin_datos_conversion() -> schemas.CotizacionesDivisasResponse:
    return schemas.CotizacionesDivisasResponse(
        disponible=False,
        en_linea=False,
        desactualizado=False,
        origen="sin_datos",
        consultado_en=datetime.now(timezone.utc),
        ultimo_exito_en=None,
        detalle_estado="Sin conexión a internet y aún no hay cotizaciones guardadas.",
        dolares=[],
        monedas=[],
    )


def obtener_cotizaciones_para_conversion(
    forzar: bool = False,
    permitir_red: bool = True,
) -> schemas.CotizacionesDivisasResponse:
    """
    Obtiene cotizaciones de DolarApi optimizadas para valuación interna de cuentas.
    Usa caché fresco si existe y aplica un cooldown breve tras fallos de red para evitar
    esperas repetitivas en modo offline.
    """
    global _ULTIMO_FALLO_CONV_MONO, _ULTIMO_FALLO_CONV_URL

    url_actual = _url_base_dolarapi()
    ttl = _ttl_cache_segundos()
    cache = _obtener_cache_actual()

    if not forzar:
        if _es_cache_fresco(cache, ttl):
            return _respuesta_desde_cache(
                cache,
                en_linea=True,
                desactualizado=False,
                origen="cache_fresco",
                detalle="Cotizaciones recientes obtenidas de DolarApi.",
            )
        if not permitir_red:
            if cache is not None:
                return _respuesta_desde_cache(
                    cache,
                    en_linea=False,
                    desactualizado=True,
                    origen="cache_offline",
                    detalle="Mostrando última cotización guardada en caché local.",
                )
            return _respuesta_sin_datos_conversion()
        if (
            _ULTIMO_FALLO_CONV_MONO is not None
            and _ULTIMO_FALLO_CONV_URL == url_actual
            and (time.monotonic() - _ULTIMO_FALLO_CONV_MONO)
            < COOLDOWN_CONVERSION_RED_SEG
        ):
            if cache is not None:
                return _respuesta_desde_cache(
                    cache,
                    en_linea=False,
                    desactualizado=True,
                    origen="cache_offline",
                    detalle="Sin conexión con DolarApi. Mostrando la última cotización guardada.",
                )
            return _respuesta_sin_datos_conversion()

    res = obtener_cotizaciones_divisas(forzar=forzar)
    if res.en_linea:
        _ULTIMO_FALLO_CONV_MONO = None
        _ULTIMO_FALLO_CONV_URL = ""
    else:
        _ULTIMO_FALLO_CONV_MONO = time.monotonic()
        _ULTIMO_FALLO_CONV_URL = url_actual
    return res


def valuar_saldo_cuenta_en_ars(
    saldo: Decimal,
    moneda: str,
    referencia_cotizacion: str | None,
    cotizaciones: schemas.CotizacionesDivisasResponse | None,
) -> tuple[Decimal | None, Decimal | None, schemas.OrigenValuacionCuentaLiteral]:
    """
    Convierte el saldo de una cuenta a ARS usando la cotización configurada.
    Retorna (tasa_ars, saldo_equivalente_ars, origen_cotizacion).
    """
    saldo_dec = Decimal(str(saldo or 0)).quantize(CENTAVO)
    moneda_norm = (moneda or "ARS").strip().upper()
    if moneda_norm == "ARS":
        return Decimal("1.00"), saldo_dec, "nativa"

    if cotizaciones is None or not cotizaciones.disponible:
        return None, None, "sin_datos"

    encontrada: schemas.CotizacionDivisaItem | None = None
    if moneda_norm == "USD":
        ref_raw = (referencia_cotizacion or "blue").strip().lower()
        ref_canon = ALIASES_DOLAR.get(ref_raw, ref_raw)
        candidatos = [ref_canon]
        for fallback in ("blue", "oficial"):
            if fallback not in candidatos:
                candidatos.append(fallback)
        for casa_buscada in candidatos:
            encontrada = next(
                (
                    d
                    for d in cotizaciones.dolares
                    if d.casa == casa_buscada or d.codigo == casa_buscada
                ),
                None,
            )
            if encontrada is not None:
                break
    else:
        encontrada = next(
            (m for m in cotizaciones.monedas if m.moneda.upper() == moneda_norm),
            None,
        )

    if encontrada is None:
        return None, None, "sin_datos"

    # Usar venta (con respaldo a compra) para soportar casas como 'tarjeta' donde compra es null.
    tasa = encontrada.venta if encontrada.venta is not None else encontrada.compra
    if tasa is None or tasa <= Decimal("0.00"):
        return None, None, "sin_datos"

    tasa_dec = Decimal(str(tasa)).quantize(CENTAVO)
    equivalente = (saldo_dec * tasa_dec).quantize(CENTAVO)
    origen: schemas.OrigenValuacionCuentaLiteral = (
        cotizaciones.origen
        if cotizaciones.origen in ("en_vivo", "cache_fresco", "cache_offline")
        else "cache_offline"
    )
    return tasa_dec, equivalente, origen


def valuar_coleccion_cuentas(
    cuentas,
    *,
    forzar_cotizacion: bool = False,
    permitir_red: bool = True,
) -> dict[int, tuple[Decimal | None, Decimal | None, schemas.OrigenValuacionCuentaLiteral]]:
    """
    Valúa una colección de cuentas en ARS.
    Si todas las cuentas son ARS, no consulta caché ni red (0 ms de sobrecosto).
    """
    lista = list(cuentas)
    if not lista:
        return {}

    hay_extranjeras = any(
        (getattr(c, "moneda", "ARS") or "ARS").strip().upper() != "ARS"
        for c in lista
    )
    if not hay_extranjeras:
        return {
            c.id: (
                Decimal("1.00"),
                Decimal(str(getattr(c, "saldo_actual", 0) or 0)).quantize(CENTAVO),
                "nativa",
            )
            for c in lista
        }

    cotizaciones = obtener_cotizaciones_para_conversion(
        forzar=forzar_cotizacion,
        permitir_red=permitir_red,
    )
    return {
        c.id: valuar_saldo_cuenta_en_ars(
            Decimal(str(getattr(c, "saldo_actual", 0) or 0)),
            getattr(c, "moneda", "ARS") or "ARS",
            getattr(c, "referencia_cotizacion", None),
            cotizaciones,
        )
        for c in lista
    }
