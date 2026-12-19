# services/ia.py
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import rutas
import schemas
from services import reportes as reportes_service
from services.fechas import mes_actual_utc
from services.ia_proveedores import (
    ErrorProveedorIA,
    MODELOS_DEFAULT,
    generar_texto_ia,
    requiere_api_key,
)


PROMPT_BASE_RESPALDO = (
    "Sos un analista de finanzas personales riguroso, claro y accionable. "
    "Respondé siempre en español usando exclusivamente las cifras exactas "
    "del snapshot financiero provisto, diferenciando patrimonio (stock) de "
    "flujo mensual (ingresos y egresos, sin contar transferencias internas)."
)


def _ia_habilitada_entorno() -> bool:
    valor = os.getenv("IA_HABILITADA", "true").strip().lower()
    return valor not in ("0", "false", "no")


def _obtener_api_key() -> str:
    return os.getenv("IA_API_KEY", "").strip()


def _obtener_timeout() -> float:
    raw = os.getenv("IA_TIMEOUT_SEGUNDOS", "20").strip()
    try:
        val = float(raw)
    except ValueError:
        return 20.0
    if val < 1.0 or val > 120.0:
        return 20.0
    return val


def _defaults_entorno() -> tuple[str, str, str | None]:
    prov_env = os.getenv("IA_PROVEEDOR", "gemini").strip()
    proveedor = prov_env if prov_env in MODELOS_DEFAULT else "gemini"

    mod_env = os.getenv("IA_MODELO", "").strip()
    modelo = mod_env or MODELOS_DEFAULT[proveedor]

    url_env = os.getenv("IA_URL_BASE", "").strip()
    url_base: str | None = None
    if url_env:
        try:
            url_base = schemas.validar_url_http_opcional(url_env)
        except ValueError:
            url_base = None

    return proveedor, modelo, url_base


def cargar_prompt_base() -> tuple[str, bool, str]:
    """Lee el prompt maestro editable (.md). Si falta o falla, usa respaldo seguro."""
    ruta_env = os.getenv("IA_PROMPT_PATH", "").strip()
    portable_root = rutas.directorio_portable()
    bundle_root = rutas.directorio_bundle()
    if ruta_env:
        ruta = Path(ruta_env)
    else:
        prompt_portable = portable_root / "prompts" / "sistema_financiero.md"
        ruta = (
            prompt_portable
            if prompt_portable.is_file()
            else bundle_root / "prompts" / "sistema_financiero.md"
        )
    try:
        ruta_mostrar = str(ruta.relative_to(portable_root))
    except ValueError:
        try:
            ruta_mostrar = str(ruta.relative_to(bundle_root))
        except ValueError:
            ruta_mostrar = str(ruta)

    try:
        contenido = ruta.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return PROMPT_BASE_RESPALDO, False, ruta_mostrar

    if not contenido:
        return PROMPT_BASE_RESPALDO, False, ruta_mostrar

    return contenido, True, ruta_mostrar


def _respuesta_desde_modelo(
    cfg: models.ConfiguracionIA, api_key_configurada: bool
) -> schemas.ConfiguracionIAResponse:
    return schemas.ConfiguracionIAResponse(
        activa=cfg.activa,
        proveedor=cfg.proveedor,  # type: ignore[arg-type]
        modelo=cfg.modelo,
        url_base=cfg.url_base,
        temperatura=cfg.temperatura,
        max_tokens=cfg.max_tokens,
        contexto_financiero=cfg.contexto_financiero,
        api_key_configurada=api_key_configurada,
        actualizado_en=cfg.actualizado_en,
    )


def obtener_configuracion_ia(db: Session) -> schemas.ConfiguracionIAResponse:
    api_key_conf = bool(_obtener_api_key())
    cfg = db.get(models.ConfiguracionIA, 1)
    if cfg is not None:
        return _respuesta_desde_modelo(cfg, api_key_conf)

    proveedor, modelo, url_base = _defaults_entorno()
    return schemas.ConfiguracionIAResponse(
        activa=False,
        proveedor=proveedor,  # type: ignore[arg-type]
        modelo=modelo,
        url_base=url_base,
        temperatura=Decimal("0.30"),
        max_tokens=2048,
        contexto_financiero="",
        api_key_configurada=api_key_conf,
        actualizado_en=None,
    )


def actualizar_configuracion_ia(
    db: Session, config_in: schemas.ConfiguracionIAUpdate
) -> schemas.ConfiguracionIAResponse:
    datos = config_in.model_dump(exclude_unset=True)
    cfg = db.get(models.ConfiguracionIA, 1)

    if cfg is None:
        prov_def, mod_def, url_def = _defaults_entorno()
        proveedor_inicial = datos.get("proveedor", prov_def)
        if "modelo" in datos:
            modelo_inicial = datos["modelo"]
        elif "proveedor" in datos and datos["proveedor"] != prov_def:
            modelo_inicial = MODELOS_DEFAULT[proveedor_inicial]
        else:
            modelo_inicial = mod_def

        cfg = models.ConfiguracionIA(
            id=1,
            activa=datos.get("activa", False),
            proveedor=proveedor_inicial,
            modelo=modelo_inicial,
            url_base=datos.get("url_base", url_def),
            temperatura=datos.get("temperatura", Decimal("0.30")),
            max_tokens=datos.get("max_tokens", 2048),
            contexto_financiero=datos.get("contexto_financiero", ""),
            actualizado_en=datetime.now(timezone.utc),
        )
        db.add(cfg)
        try:
            db.commit()
            db.refresh(cfg)
            return _respuesta_desde_modelo(cfg, bool(_obtener_api_key()))
        except IntegrityError:
            db.rollback()
            cfg = db.get(models.ConfiguracionIA, 1)
            if cfg is None:
                raise

    proveedor_anterior = cfg.proveedor
    for campo, valor in datos.items():
        setattr(cfg, campo, valor)
    if (
        "proveedor" in datos
        and datos["proveedor"] != proveedor_anterior
        and "modelo" not in datos
    ):
        cfg.modelo = MODELOS_DEFAULT[datos["proveedor"]]
    cfg.actualizado_en = datetime.now(timezone.utc)

    db.commit()
    db.refresh(cfg)
    return _respuesta_desde_modelo(cfg, bool(_obtener_api_key()))


def obtener_estado_ia(db: Session) -> schemas.EstadoIAResponse:
    habilitada_entorno = _ia_habilitada_entorno()
    cfg = obtener_configuracion_ia(db)
    api_key_req = requiere_api_key(cfg.proveedor)
    api_key_conf = cfg.api_key_configurada
    _, prompt_cargado, ruta_prompt = cargar_prompt_base()

    if not habilitada_entorno:
        estado = "bloqueada_entorno"
        disponible = False
        detalle = (
            "El módulo de IA está deshabilitado por configuración de entorno "
            "(IA_HABILITADA=false)."
        )
    elif not cfg.activa:
        estado = "desactivada"
        disponible = False
        detalle = "La IA está desactivada por el usuario."
    elif api_key_req and not api_key_conf:
        estado = "sin_configurar"
        disponible = False
        detalle = (
            f"Falta configurar la variable de entorno IA_API_KEY "
            f"para el proveedor '{cfg.proveedor}'."
        )
    else:
        estado = "lista"
        disponible = True
        detalle = "El módulo de IA está activo y listo para analizar."

    return schemas.EstadoIAResponse(
        habilitada_entorno=habilitada_entorno,
        activa=cfg.activa,
        disponible=disponible,
        estado=estado,  # type: ignore[arg-type]
        proveedor=cfg.proveedor,
        modelo=cfg.modelo,
        api_key_requerida=api_key_req,
        api_key_configurada=api_key_conf,
        prompt_base_cargado=prompt_cargado,
        ruta_prompt_base=ruta_prompt,
        detalle=detalle,
    )


def analizar_finanzas_con_ia(
    db: Session, req: schemas.AnalisisIARequest
) -> schemas.AnalisisIAResponse:
    if not _ia_habilitada_entorno():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El módulo de IA está deshabilitado por configuración de entorno "
                "(IA_HABILITADA=false)."
            ),
        )

    cfg = obtener_configuracion_ia(db)
    if not cfg.activa:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El análisis con IA está desactivado. "
                "Actívelo desde la configuración de IA."
            ),
        )

    api_key = _obtener_api_key()
    if requiere_api_key(cfg.proveedor) and not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Falta configurar la variable de entorno IA_API_KEY "
                f"para el proveedor '{cfg.proveedor}'."
            ),
        )

    mes_efectivo = req.mes_anio or mes_actual_utc()
    dashboard = reportes_service.obtener_dashboard(
        db,
        mes_anio=mes_efectivo,
        meses_evolucion=6,
        limite_recientes=10,
    )
    # Liberar cualquier transacción de lectura en SQLite antes de la llamada de red
    db.rollback()

    prompt_base, prompt_personalizado, _ = cargar_prompt_base()
    if cfg.contexto_financiero.strip():
        system_prompt = (
            f"{prompt_base}\n\n"
            f"## Contexto Personal del Usuario\n"
            f"{cfg.contexto_financiero.strip()}"
        )
    else:
        system_prompt = prompt_base

    snapshot_json = json.dumps(
        dashboard.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    )
    consigna = (
        req.consulta
        if req.consulta
        else (
            f"Realizá un análisis financiero integral del período {mes_efectivo}, "
            "destacando situación de liquidez (saldo libre vs. ahorros reservados), "
            "progreso de metas e hitos de ahorro (y si hubo uso de ahorros para cubrir gastos), "
            "flujo vs. mes anterior, estado de presupuestos y recomendaciones concretas."
        )
    )
    user_prompt = (
        f"Período analizado: {mes_efectivo}\n"
        f"Consulta del usuario: {consigna}\n\n"
        f"Snapshot financiero verificado (JSON):\n```json\n{snapshot_json}\n```"
    )

    try:
        analisis = generar_texto_ia(
            proveedor=cfg.proveedor,
            modelo=cfg.modelo,
            url_base=cfg.url_base,
            api_key=api_key,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperatura=cfg.temperatura,
            max_tokens=cfg.max_tokens,
            timeout=_obtener_timeout(),
        )
    except ErrorProveedorIA as exc:
        codigo = (
            status.HTTP_504_GATEWAY_TIMEOUT
            if exc.es_timeout
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=codigo, detail=exc.mensaje) from exc

    return schemas.AnalisisIAResponse(
        mes_anio=mes_efectivo,
        proveedor=cfg.proveedor,
        modelo=cfg.modelo,
        consulta=req.consulta,
        analisis=analisis,
        prompt_base_personalizado=prompt_personalizado,
        generado_en=datetime.now(timezone.utc),
    )
