# services/actualizaciones.py
import base64
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import threading
import time
from urllib import error, parse, request
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import rutas
import schemas
from services import preferencias_ui as prefs_service
from services import respaldo as respaldo_service
from version import APP_VERSION


MAX_PRE_UPDATE_BACKUPS = 5
MAX_API_BYTES = 512 * 1024  # 512 KiB
VERSION_RE = re.compile(r"""APP_VERSION\s*=\s*["']([0-9A-Za-z._+-]{1,40})["']""")

_CONFIG_LOCK = threading.Lock()
_CACHE_LOCK = threading.Lock()
_FETCH_LOCK = threading.Lock()
_UPDATE_LOCK = threading.Lock()


def _directorio_repositorio() -> Path:
    custom = os.getenv("ACTUALIZACIONES_REPO_DIR", "").strip()
    return Path(custom) if custom else rutas.directorio_portable()


def _ruta_config() -> Path:
    return prefs_service._directorio_datos() / "config_actualizaciones.json"


def _ruta_cache() -> Path:
    return prefs_service._directorio_datos() / "actualizaciones_cache.json"


def _obtener_token_github() -> str:
    return (os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or "").strip()


def _api_base_github() -> str:
    raw = os.getenv("ACTUALIZACIONES_GITHUB_API_BASE", "").strip()
    if raw:
        try:
            validada = schemas.validar_url_http_opcional(raw)
            if validada:
                return validada
        except ValueError:
            pass
    return "https://api.github.com"


def _sanitizar_texto(texto: str, token: str = "", b64_auth: str = "") -> str:
    limpio = texto or ""
    if token:
        limpio = limpio.replace(token, "***")
        tok_enc = parse.quote(token, safe="")
        if tok_enc and tok_enc != token:
            limpio = limpio.replace(tok_enc, "***")
    if b64_auth:
        limpio = limpio.replace(b64_auth, "***")
    limpio = re.sub(r"(gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})", "***", limpio)
    return limpio.strip()


def _extraer_version_texto(contenido: str | None) -> str | None:
    if not contenido:
        return None
    m = VERSION_RE.search(contenido)
    return m.group(1) if m else None


def _version_tupla(ver: str | None) -> tuple[int, ...] | None:
    if not ver:
        return None
    limpia = ver.strip().lstrip("vV")
    partes = re.findall(r"\d+", limpia)
    if not partes:
        return None
    return tuple(int(p) for p in partes[:4])


def _version_es_mayor(remota: str | None, actual: str) -> bool:
    t_rem = _version_tupla(remota)
    t_act = _version_tupla(actual)
    if not t_rem or not t_act:
        return False
    max_len = max(len(t_rem), len(t_act))
    t_rem = t_rem + (0,) * (max_len - len(t_rem))
    t_act = t_act + (0,) * (max_len - len(t_act))
    return t_rem > t_act


def _leer_version_local(repo_dir: Path) -> str:
    if rutas.es_ejecutable_congelado():
        return APP_VERSION
    ruta = repo_dir / "version.py"
    if ruta.is_file():
        try:
            ver = _extraer_version_texto(ruta.read_text(encoding="utf-8"))
            if ver:
                return ver
        except OSError:
            pass
    return APP_VERSION


def _sha256_archivo(ruta: Path) -> str | None:
    if not ruta.is_file():
        return None
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except OSError:
        return None


def _parse_fecha_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    limpia = raw.strip()
    if not limpia:
        return None
    if limpia.endswith("Z"):
        limpia = f"{limpia[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(limpia)
        return schemas.normalizar_fecha_utc(dt)
    except ValueError:
        return None


def _commit_omitido_coincide(
    commit_omitido: str | None, commit_remoto: str | None
) -> bool:
    if not commit_omitido or not commit_remoto:
        return False
    om = commit_omitido.strip().lower()
    rem = commit_remoto.strip().lower()
    if len(om) < 7 or len(rem) < 7:
        return False
    return rem.startswith(om) or om.startswith(rem)


def _leer_config_sin_lock() -> schemas.ConfiguracionActualizacion:
    ruta = _ruta_config()
    if not ruta.exists():
        return schemas.ConfiguracionActualizacion()
    try:
        raw = json.loads(ruta.read_text(encoding="utf-8"))
        return schemas.ConfiguracionActualizacion.model_validate(raw)
    except Exception:
        return schemas.ConfiguracionActualizacion()


def _guardar_config_sin_lock(cfg: schemas.ConfiguracionActualizacion) -> None:
    contenido = json.dumps(
        cfg.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    prefs_service._escribir_atomico_bytes(_ruta_config(), contenido)


def obtener_configuracion_actualizacion() -> schemas.ConfiguracionActualizacion:
    with _CONFIG_LOCK:
        return _leer_config_sin_lock()


def actualizar_configuracion_actualizacion(
    parcial: schemas.ConfiguracionActualizacionUpdate,
) -> schemas.ConfiguracionActualizacion:
    with _CONFIG_LOCK:
        actual = _leer_config_sin_lock().model_dump()
        cambios = parcial.model_dump(exclude_unset=True)
        repo_cambio = "repo" in cambios and cambios["repo"] != actual.get("repo")
        rama_cambio = "rama" in cambios and cambios["rama"] != actual.get("rama")
        actual.update(cambios)
        if (repo_cambio or rama_cambio) and "commit_omitido" not in cambios:
            actual["commit_omitido"] = None
        validado = schemas.ConfiguracionActualizacion.model_validate(actual)
        _guardar_config_sin_lock(validado)
        if repo_cambio or rama_cambio:
            cache_path = _ruta_cache()
            if cache_path.is_file():
                try:
                    cache_path.unlink()
                except OSError:
                    pass
        return validado


def _leer_cache() -> dict | None:
    with _CACHE_LOCK:
        ruta = _ruta_cache()
        if not ruta.is_file():
            return None
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None


def _guardar_cache(data: dict) -> None:
    with _CACHE_LOCK:
        contenido = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        prefs_service._escribir_atomico_bytes(_ruta_cache(), contenido)


def _es_repositorio_git(repo_dir: Path) -> bool:
    if rutas.es_ejecutable_congelado():
        return False
    return (repo_dir / ".git").exists()


def _ejecutar_git(
    args: list[str],
    repo_dir: Path,
    *,
    token: str = "",
    usar_auth_https: bool = False,
    timeout: int = 20,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=8"
    env["LC_ALL"] = "C"

    b64_auth = ""
    if token and usar_auth_https:
        b64_auth = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode(
            "ascii"
        )
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"Authorization: Basic {b64_auth}"

    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            args=["git", *args],
            returncode=124,
            stdout="",
            stderr="Timeout al ejecutar operación Git.",
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            args=["git", *args],
            returncode=127,
            stdout="",
            stderr="Git no está instalado en este servidor.",
        )

    proc.stdout = _sanitizar_texto(proc.stdout, token, b64_auth)
    proc.stderr = _sanitizar_texto(proc.stderr, token, b64_auth)
    return proc


def _resolver_url_remota(
    repo_dir: Path, repo_slug: str, token: str
) -> tuple[str, bool]:
    custom = os.getenv("ACTUALIZACIONES_GIT_REMOTE_URL", "").strip()
    if custom:
        return custom, False

    if not token and _es_repositorio_git(repo_dir):
        proc = _ejecutar_git(["remote", "get-url", "origin"], repo_dir, timeout=5)
        if proc.returncode == 0:
            origin_url = proc.stdout.strip()
            patron_ssh = re.compile(
                rf"^git@github\.com:{re.escape(repo_slug)}(\.git)?$",
                re.IGNORECASE,
            )
            if patron_ssh.fullmatch(origin_url):
                return origin_url, False

    return f"https://github.com/{repo_slug}.git", bool(token)


def _info_commit_local(repo_dir: Path) -> dict:
    info = {
        "sha": None,
        "corto": None,
        "fecha": None,
        "mensaje": None,
    }
    proc = _ejecutar_git(
        ["log", "-1", "--format=%H%x1f%h%x1f%cI%x1f%s"],
        repo_dir,
        timeout=5,
    )
    if proc.returncode == 0 and proc.stdout:
        partes = proc.stdout.split("\x1f")
        if len(partes) >= 4:
            info["sha"] = partes[0].strip() or None
            info["corto"] = partes[1].strip() or None
            info["fecha"] = _parse_fecha_iso(partes[2])
            info["mensaje"] = partes[3].strip() or None
    return info


def _cambios_locales_trackeados(repo_dir: Path) -> list[str]:
    proc = _ejecutar_git(
        ["status", "--porcelain", "--untracked-files=no"],
        repo_dir,
        timeout=5,
    )
    if proc.returncode != 0 or not proc.stdout:
        return []
    archivos: list[str] = []
    for linea in proc.stdout.splitlines():
        if len(linea) > 3:
            archivos.append(linea[3:].strip())
    return archivos


def _clasificar_error_fetch(
    stderr: str, token_configurado: bool
) -> tuple[str, str]:
    low = (stderr or "").lower()
    if any(
        clave in low
        for clave in (
            "couldn't find remote ref",
            "could not find remote ref",
            "remote ref does not exist",
        )
    ):
        return (
            "rama_no_encontrada",
            "La rama configurada no existe en el repositorio remoto de GitHub.",
        )

    if any(
        clave in low
        for clave in (
            "authentication failed",
            "could not read username",
            "permission denied",
            "repository not found",
            "returned error: 401",
            "returned error: 403",
            "returned error: 404",
            "bad credentials",
        )
    ):
        if token_configurado:
            return (
                "requiere_autenticacion",
                "GitHub rechazó el acceso al repositorio privado. Revisá que GITHUB_TOKEN tenga permiso de lectura (Contents: Read-only) y no esté vencido.",
            )
        return (
            "requiere_autenticacion",
            "El repositorio es privado y requiere autenticación. Configurá GITHUB_TOKEN en .env o una clave SSH de despliegue en el servidor.",
        )

    return (
        "sin_conexion",
        "No se pudo conectar con GitHub para buscar actualizaciones. El sistema sigue funcionando normalmente.",
    )


def _obtener_historial_rango(
    repo_dir: Path, rango: str
) -> list[schemas.CommitPendienteItem]:
    proc = _ejecutar_git(
        ["log", rango, "--max-count=15", "--format=%h%x1f%cI%x1f%an%x1f%s"],
        repo_dir,
        timeout=8,
    )
    if proc.returncode != 0 or not proc.stdout:
        return []
    items: list[schemas.CommitPendienteItem] = []
    for linea in proc.stdout.splitlines():
        partes = linea.split("\x1f")
        if len(partes) >= 4:
            items.append(
                schemas.CommitPendienteItem(
                    sha=partes[0].strip(),
                    fecha=_parse_fecha_iso(partes[1]),
                    autor=partes[2].strip() or "Desconocido",
                    mensaje=partes[3].strip(),
                )
            )
    return items


def _contar_commits(repo_dir: Path, rango: str) -> int | None:
    proc = _ejecutar_git(["rev-list", "--count", rango], repo_dir, timeout=5)
    if proc.returncode != 0:
        return None
    try:
        return max(0, int(proc.stdout.strip()))
    except ValueError:
        return None


def _info_commit_por_ref(repo_dir: Path, ref: str) -> dict:
    proc = _ejecutar_git(
        ["log", "-1", ref, "--format=%H%x1f%h%x1f%cI%x1f%s"],
        repo_dir,
        timeout=5,
    )
    if proc.returncode == 0 and proc.stdout:
        partes = proc.stdout.split("\x1f")
        if len(partes) >= 4:
            return {
                "sha": partes[0].strip() or None,
                "corto": partes[1].strip() or None,
                "fecha": _parse_fecha_iso(partes[2]),
                "mensaje": partes[3].strip() or None,
            }
    return {"sha": None, "corto": None, "fecha": None, "mensaje": None}


def _consultar_api_github_sin_git(
    cfg: schemas.ConfiguracionActualizacion, token: str
) -> dict:
    api_base = _api_base_github()
    rama_enc = parse.quote(cfg.rama, safe="")
    url = f"{api_base}/repos/{cfg.repo}/commits/{rama_enc}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"EconomyTracker/{APP_VERSION}",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = request.Request(url, headers=headers, method="GET")
    try:
        with request.urlopen(req, timeout=8) as resp:
            raw = resp.read(MAX_API_BYTES)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(data, dict):
            return {
                "ok": False,
                "estado": "sin_conexion",
                "detalle": "GitHub devolvió una respuesta inesperada al verificar actualizaciones.",
            }
        sha = str(data.get("sha") or "") or None
        commit_obj = data.get("commit") if isinstance(data.get("commit"), dict) else {}
        committer = (
            commit_obj.get("committer")
            if isinstance(commit_obj.get("committer"), dict)
            else {}
        )
        msg_raw = str(commit_obj.get("message") or "").splitlines()
        mensaje = msg_raw[0].strip() if msg_raw else None
        fecha = _parse_fecha_iso(committer.get("date"))

        # Consulta best-effort de version.py para detectar nuevos Releases en modo ejecutable/no-git
        version_remota: str | None = None
        url_ver = f"{api_base}/repos/{cfg.repo}/contents/version.py?ref={rama_enc}"
        req_ver = request.Request(url_ver, headers=headers, method="GET")
        try:
            with request.urlopen(req_ver, timeout=4) as resp_ver:
                raw_ver = resp_ver.read(64 * 1024)
            texto_ver = raw_ver.decode("utf-8", errors="replace")
            try:
                data_ver = json.loads(texto_ver)
                if isinstance(data_ver, dict) and isinstance(data_ver.get("content"), str):
                    enc = str(data_ver.get("encoding") or "base64").lower()
                    if enc == "base64":
                        texto_ver = base64.b64decode(
                            data_ver["content"].encode("ascii"), validate=False
                        ).decode("utf-8", errors="replace")
                    else:
                        texto_ver = data_ver["content"]
            except ValueError:
                pass
            version_remota = _extraer_version_texto(texto_ver)
        except Exception:
            version_remota = None

        if _version_es_mayor(version_remota, APP_VERSION):
            return {
                "ok": True,
                "estado": "actualizacion_disponible",
                "version_remota": version_remota,
                "commits_pendientes": 1,
                "commit_remoto": sha,
                "commit_remoto_corto": sha[:7] if sha else None,
                "commit_remoto_fecha": fecha.isoformat() if fecha else None,
                "commit_remoto_mensaje": mensaje,
                "detalle": (
                    f"Hay una nueva versión disponible (v{version_remota}). "
                    "Descargá el nuevo ejecutable desde GitHub Releases conservando tu carpeta de datos."
                ),
            }

        return {
            "ok": True,
            "estado": "entorno_no_git",
            "version_remota": version_remota,
            "commits_pendientes": 0,
            "commit_remoto": sha,
            "commit_remoto_corto": sha[:7] if sha else None,
            "commit_remoto_fecha": fecha.isoformat() if fecha else None,
            "commit_remoto_mensaje": mensaje,
            "detalle": (
                "Este servidor no fue desplegado mediante Git (.git no encontrado). "
                "Se consultó la última versión en GitHub solo en modo aviso."
            ),
        }
    except error.HTTPError as exc:
        if exc.code in (401, 403, 404):
            detalle = (
                "GitHub rechazó el acceso al repositorio privado. Verificá GITHUB_TOKEN y la rama configurada."
                if token
                else "El repositorio es privado o no existe. Configurá GITHUB_TOKEN en .env para consultar avisos."
            )
            return {"ok": False, "estado": "requiere_autenticacion", "detalle": detalle}
        return {
            "ok": False,
            "estado": "sin_conexion",
            "detalle": f"GitHub respondió con HTTP {exc.code} al verificar actualizaciones.",
        }
    except (
        TimeoutError,
        error.URLError,
        http.client.HTTPException,
        ssl.SSLError,
        OSError,
        ValueError,
    ):
        return {
            "ok": False,
            "estado": "sin_conexion",
            "detalle": "No se pudo conectar con GitHub para buscar actualizaciones.",
        }


def _construir_respuesta_desde_cache(
    cfg: schemas.ConfiguracionActualizacion,
    repo_dir: Path,
    es_git: bool,
    token_conf: bool,
    cache: dict,
    *,
    estado_forzado: str | None = None,
    detalle_forzado: str | None = None,
) -> schemas.EstadoActualizacionResponse:
    local = _info_commit_local(repo_dir) if es_git else {"sha": None, "corto": None, "fecha": None, "mensaje": None}
    modificados = _cambios_locales_trackeados(repo_dir) if es_git else []
    version_actual = _leer_version_local(repo_dir)

    rem_sha_raw = cache.get("commit_remoto")
    rem_sha = (
        rem_sha_raw.strip().lower()
        if isinstance(rem_sha_raw, str)
        and schemas.COMMIT_SHA_PATTERN.fullmatch(rem_sha_raw.strip())
        else None
    )
    rem_corto = cache.get("commit_remoto_corto") or (rem_sha[:7] if rem_sha else None)
    rem_fecha = _parse_fecha_iso(cache.get("commit_remoto_fecha"))
    rem_msg = cache.get("commit_remoto_mensaje")
    version_remota = cache.get("version_remota")
    ultima_verif = _parse_fecha_iso(cache.get("ultima_verificacion"))
    historial_raw = cache.get("historial_pendiente") if isinstance(cache.get("historial_pendiente"), list) else []

    pendientes = 0
    adelantados = 0
    historial: list[schemas.CommitPendienteItem] = []

    if es_git and rem_sha and local["sha"]:
        cnt_pend = _contar_commits(repo_dir, f"HEAD..{rem_sha}")
        cnt_adel = _contar_commits(repo_dir, f"{rem_sha}..HEAD")
        if cnt_pend is not None:
            pendientes = cnt_pend
        elif rem_sha != local["sha"]:
            pendientes = int(cache.get("commits_pendientes") or 0)
        if cnt_adel is not None:
            adelantados = cnt_adel
        if pendientes > 0:
            hist_git = _obtener_historial_rango(repo_dir, f"HEAD..{rem_sha}")
            if hist_git:
                historial = hist_git
            else:
                for it in historial_raw:
                    try:
                        historial.append(schemas.CommitPendienteItem.model_validate(it))
                    except Exception:
                        pass

    elif not es_git and cache.get("estado") == "actualizacion_disponible":
        pend_cache = int(cache.get("commits_pendientes") or 0)
        if pend_cache > 0:
            pendientes = pend_cache

    actualizacion_disp = pendientes > 0
    estado_cache = cache.get("estado") or "sin_conexion"
    if estado_forzado:
        estado = estado_forzado
    elif es_git and estado_cache in ("actualizado", "actualizacion_disponible"):
        estado = "actualizacion_disponible" if actualizacion_disp else "actualizado"
    else:
        estado = estado_cache

    if detalle_forzado:
        detalle = detalle_forzado
    elif es_git and estado == "actualizado" and estado_cache == "actualizacion_disponible":
        detalle = "El servidor ya está al día con la rama configurada."
    else:
        detalle = cache.get("detalle") or "Estado obtenido de caché local."

    aviso_activo = (
        actualizacion_disp
        and cfg.chequeo_automatico
        and not _commit_omitido_coincide(cfg.commit_omitido, rem_sha)
    )

    return schemas.EstadoActualizacionResponse(
        version_actual=version_actual,
        version_remota=version_remota,
        repo=cfg.repo,
        rama=cfg.rama,
        chequeo_automatico=cfg.chequeo_automatico,
        intervalo_minutos=cfg.intervalo_minutos,
        es_repositorio_git=es_git,
        token_github_configurado=token_conf,
        cambios_locales_detectados=len(modificados) > 0,
        archivos_locales_modificados=modificados[:20],
        commit_local=local["sha"],
        commit_local_corto=local["corto"],
        commit_local_fecha=local["fecha"],
        commit_local_mensaje=local["mensaje"],
        commit_remoto=rem_sha,
        commit_remoto_corto=rem_corto,
        commit_remoto_fecha=rem_fecha,
        commit_remoto_mensaje=rem_msg,
        commits_pendientes=pendientes,
        commits_locales_adelantados=adelantados,
        actualizacion_disponible=actualizacion_disp,
        aviso_activo=aviso_activo,
        commit_omitido=cfg.commit_omitido,
        puede_actualizar_automaticamente=es_git and actualizacion_disp and adelantados == 0,
        estado=estado,  # type: ignore[arg-type]
        detalle=detalle,
        ultima_verificacion=ultima_verif,
        historial_pendiente=historial,
    )


def obtener_estado_actualizacion(
    forzar: bool = False,
) -> schemas.EstadoActualizacionResponse:
    cfg = obtener_configuracion_actualizacion()
    repo_dir = _directorio_repositorio()
    es_git = _es_repositorio_git(repo_dir)
    token = _obtener_token_github()
    token_conf = bool(token)
    cache = _leer_cache()
    cache_valido = (
        cache is not None
        and cache.get("repo") == cfg.repo
        and cache.get("rama") == cfg.rama
    )

    if not cfg.chequeo_automatico and not forzar:
        if cache_valido and cache is not None:
            return _construir_respuesta_desde_cache(
                cfg,
                repo_dir,
                es_git,
                token_conf,
                cache,
                estado_forzado="desactivado",
                detalle_forzado="La búsqueda automática de actualizaciones está desactivada.",
            )
        local = _info_commit_local(repo_dir) if es_git else {"sha": None, "corto": None, "fecha": None, "mensaje": None}
        modificados = _cambios_locales_trackeados(repo_dir) if es_git else []
        return schemas.EstadoActualizacionResponse(
            version_actual=_leer_version_local(repo_dir),
            repo=cfg.repo,
            rama=cfg.rama,
            chequeo_automatico=cfg.chequeo_automatico,
            intervalo_minutos=cfg.intervalo_minutos,
            es_repositorio_git=es_git,
            token_github_configurado=token_conf,
            cambios_locales_detectados=len(modificados) > 0,
            archivos_locales_modificados=modificados[:20],
            commit_local=local["sha"],
            commit_local_corto=local["corto"],
            commit_local_fecha=local["fecha"],
            commit_local_mensaje=local["mensaje"],
            commit_omitido=cfg.commit_omitido,
            estado="desactivado",
            detalle="La búsqueda automática de actualizaciones está desactivada.",
        )

    if cache_valido and cache is not None and not forzar:
        ts_cache = float(cache.get("ts") or 0)
        ttl_seg = max(60, cfg.intervalo_minutos * 60)
        if time.time() - ts_cache < ttl_seg:
            return _construir_respuesta_desde_cache(
                cfg, repo_dir, es_git, token_conf, cache
            )

    ahora = datetime.now(timezone.utc)
    if not es_git:
        res_api = _consultar_api_github_sin_git(cfg, token)
        if res_api.get("ok"):
            nuevo_cache = {
                "repo": cfg.repo,
                "rama": cfg.rama,
                "ts": time.time(),
                "ultima_verificacion": ahora.isoformat(),
                "estado": res_api["estado"],
                "version_remota": res_api.get("version_remota"),
                "commit_remoto": res_api.get("commit_remoto"),
                "commit_remoto_corto": res_api.get("commit_remoto_corto"),
                "commit_remoto_fecha": res_api.get("commit_remoto_fecha"),
                "commit_remoto_mensaje": res_api.get("commit_remoto_mensaje"),
                "commits_pendientes": int(res_api.get("commits_pendientes") or 0),
                "historial_pendiente": [],
                "detalle": res_api["detalle"],
            }
            _guardar_cache(nuevo_cache)
            return _construir_respuesta_desde_cache(
                cfg, repo_dir, False, token_conf, nuevo_cache
            )
        base_cache = cache if cache_valido and cache is not None else {}
        return _construir_respuesta_desde_cache(
            cfg,
            repo_dir,
            False,
            token_conf,
            {**base_cache, "ultima_verificacion": ahora.isoformat()},
            estado_forzado=res_api["estado"],
            detalle_forzado=res_api["detalle"],
        )

    local = _info_commit_local(repo_dir)
    modificados = _cambios_locales_trackeados(repo_dir)
    version_actual = _leer_version_local(repo_dir)
    remote_url, usar_auth_https = _resolver_url_remota(repo_dir, cfg.repo, token)

    with _FETCH_LOCK:
        fetch_proc = _ejecutar_git(
            ["fetch", "--no-tags", "--", remote_url, f"refs/heads/{cfg.rama}"],
            repo_dir,
            token=token,
            usar_auth_https=usar_auth_https,
            timeout=25,
        )
        if fetch_proc.returncode != 0:
            estado_err, detalle_err = _clasificar_error_fetch(fetch_proc.stderr, token_conf)
            nuevo_cache = {
                **(cache if cache_valido and cache is not None else {}),
                "repo": cfg.repo,
                "rama": cfg.rama,
                "ts": time.time(),
                "ultima_verificacion": ahora.isoformat(),
                "estado": estado_err,
                "detalle": detalle_err,
            }
            _guardar_cache(nuevo_cache)
            return _construir_respuesta_desde_cache(
                cfg,
                repo_dir,
                True,
                token_conf,
                nuevo_cache,
                estado_forzado=estado_err,
                detalle_forzado=detalle_err,
            )

        rem_info = _info_commit_por_ref(repo_dir, "FETCH_HEAD")
        rem_sha = rem_info["sha"]
        pendientes = _contar_commits(repo_dir, "HEAD..FETCH_HEAD") or 0
        adelantados = _contar_commits(repo_dir, "FETCH_HEAD..HEAD") or 0
        historial = _obtener_historial_rango(repo_dir, "HEAD..FETCH_HEAD") if pendientes > 0 else []

        version_remota: str | None = None
        ver_proc = _ejecutar_git(["show", "FETCH_HEAD:version.py"], repo_dir, timeout=5)
        if ver_proc.returncode == 0 and ver_proc.stdout:
            version_remota = _extraer_version_texto(ver_proc.stdout)

    if pendientes > 0:
        estado_final = "actualizacion_disponible"
        ver_txt = f" (v{version_remota})" if version_remota else ""
        detalle_final = (
            f"Hay {pendientes} {'actualización nueva' if pendientes == 1 else 'actualizaciones nuevas'}"
            f"{ver_txt} disponible en la rama '{cfg.rama}'."
        )
    elif adelantados > 0:
        estado_final = "actualizado"
        detalle_final = (
            f"No hay cambios pendientes en '{cfg.rama}'. "
            f"Este servidor tiene {adelantados} commit(s) local(es) adelantado(s)."
        )
    else:
        estado_final = "actualizado"
        detalle_final = f"El servidor está al día con la rama '{cfg.rama}'."

    nuevo_cache = {
        "repo": cfg.repo,
        "rama": cfg.rama,
        "ts": time.time(),
        "ultima_verificacion": ahora.isoformat(),
        "estado": estado_final,
        "version_remota": version_remota,
        "commit_remoto": rem_sha,
        "commit_remoto_corto": rem_info["corto"],
        "commit_remoto_fecha": rem_info["fecha"].isoformat() if rem_info["fecha"] else None,
        "commit_remoto_mensaje": rem_info["mensaje"],
        "commits_pendientes": pendientes,
        "historial_pendiente": [item.model_dump(mode="json") for item in historial],
        "detalle": detalle_final,
    }
    _guardar_cache(nuevo_cache)

    actualizacion_disp = pendientes > 0
    aviso_activo = (
        actualizacion_disp
        and cfg.chequeo_automatico
        and not _commit_omitido_coincide(cfg.commit_omitido, rem_sha)
    )

    return schemas.EstadoActualizacionResponse(
        version_actual=version_actual,
        version_remota=version_remota,
        repo=cfg.repo,
        rama=cfg.rama,
        chequeo_automatico=cfg.chequeo_automatico,
        intervalo_minutos=cfg.intervalo_minutos,
        es_repositorio_git=True,
        token_github_configurado=token_conf,
        cambios_locales_detectados=len(modificados) > 0,
        archivos_locales_modificados=modificados[:20],
        commit_local=local["sha"],
        commit_local_corto=local["corto"],
        commit_local_fecha=local["fecha"],
        commit_local_mensaje=local["mensaje"],
        commit_remoto=rem_sha,
        commit_remoto_corto=rem_info["corto"],
        commit_remoto_fecha=rem_info["fecha"],
        commit_remoto_mensaje=rem_info["mensaje"],
        commits_pendientes=pendientes,
        commits_locales_adelantados=adelantados,
        actualizacion_disponible=actualizacion_disp,
        aviso_activo=aviso_activo,
        commit_omitido=cfg.commit_omitido,
        puede_actualizar_automaticamente=actualizacion_disp and adelantados == 0,
        estado=estado_final,  # type: ignore[arg-type]
        detalle=detalle_final,
        ultima_verificacion=ahora,
        historial_pendiente=historial,
    )


def _guardar_respaldo_pre_update(db: Session) -> str:
    backup_dir = respaldo_service._directorio_backups()
    backup_dir.mkdir(parents=True, exist_ok=True)
    snapshot = respaldo_service.generar_respaldo_cuenta(
        db,
        incluir_preferencias_ui=True,
        incluir_configuracion_ia=True,
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    nombre = f"pre_update_{stamp}.json"
    destino = backup_dir / nombre
    contenido = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")
    prefs_service._escribir_atomico_bytes(destino, contenido)

    existentes = sorted(
        backup_dir.glob("pre_update_*.json"),
        key=lambda p: p.name,
        reverse=True,
    )
    for antiguo in existentes[MAX_PRE_UPDATE_BACKUPS:]:
        if antiguo.is_file():
            try:
                antiguo.unlink()
            except OSError:
                pass

    return nombre


def _programar_reinicio(repo_dir: Path) -> bool:
    if os.getenv("ET_DISABLE_SELF_RESTART", "").strip().lower() in ("1", "true", "yes"):
        return False
    if repo_dir.resolve() != rutas.directorio_portable().resolve():
        return False

    if "--reload" in sys.argv:
        main_file = repo_dir / "main.py"
        if main_file.is_file():
            try:
                os.utime(main_file, None)
                return True
            except OSError:
                return False
        return False

    def _reiniciar() -> None:
        try:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        except OSError:
            pass

    timer = threading.Timer(1.0, _reiniciar)
    timer.daemon = True
    timer.start()
    return True


def _aplicar_permitido_entorno() -> bool:
    valor = os.getenv("ACTUALIZACIONES_PERMITIR_APLICAR", "true").strip().lower()
    return valor not in ("0", "false", "no")


def aplicar_actualizacion(
    db: Session, req: schemas.AplicarActualizacionRequest
) -> schemas.AplicarActualizacionResponse:
    if not _aplicar_permitido_entorno():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La aplicación remota de actualizaciones está deshabilitada en este servidor.",
        )
    if not _UPDATE_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya hay una actualización en curso. Esperá a que finalice.",
        )

    try:
        cfg = obtener_configuracion_actualizacion()
        repo_dir = _directorio_repositorio()
        if not _es_repositorio_git(repo_dir):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Este entorno no es un repositorio Git. "
                    "Cloná el proyecto desde GitHub para habilitar actualizaciones automáticas."
                ),
            )

        token = _obtener_token_github()
        remote_url, usar_auth_https = _resolver_url_remota(repo_dir, cfg.repo, token)

        with _FETCH_LOCK:
            fetch_proc = _ejecutar_git(
                ["fetch", "--no-tags", "--", remote_url, f"refs/heads/{cfg.rama}"],
                repo_dir,
                token=token,
                usar_auth_https=usar_auth_https,
                timeout=30,
            )
            if fetch_proc.returncode != 0:
                estado_err, detalle_err = _clasificar_error_fetch(fetch_proc.stderr, bool(token))
                codigo = (
                    status.HTTP_409_CONFLICT
                    if estado_err in ("requiere_autenticacion", "rama_no_encontrada")
                    else status.HTTP_502_BAD_GATEWAY
                )
                raise HTTPException(status_code=codigo, detail=detalle_err)

            rem_info = _info_commit_por_ref(repo_dir, "FETCH_HEAD")
            target_sha = rem_info["sha"]
            if not target_sha or not schemas.COMMIT_SHA_PATTERN.fullmatch(target_sha):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="No se pudo resolver el commit remoto obtenido desde GitHub.",
                )

            local_antes = _info_commit_local(repo_dir)
            prev_sha = local_antes["sha"]
            version_anterior = _leer_version_local(repo_dir)
            pendientes_opt = _contar_commits(repo_dir, f"HEAD..{target_sha}")
            adelantados_opt = _contar_commits(repo_dir, f"{target_sha}..HEAD")
            if pendientes_opt is None or adelantados_opt is None:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="No se pudo comparar el historial local con la rama remota.",
                )
            pendientes = pendientes_opt
            adelantados = adelantados_opt

        if pendientes == 0:
            return schemas.AplicarActualizacionResponse(
                actualizado=False,
                ya_estaba_actualizado=True,
                version_anterior=version_anterior,
                version_nueva=version_anterior,
                commit_anterior=local_antes["corto"],
                commit_nuevo=local_antes["corto"],
                commits_aplicados=0,
                detalle="El servidor ya se encuentra en la última versión disponible.",
            )

        if adelantados > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"El repositorio local tiene {adelantados} commit(s) adelantado(s) respecto a '{cfg.rama}'. "
                    "Para evitar perder trabajo, resolvé la divergencia manualmente con Git."
                ),
            )

        modificados = _cambios_locales_trackeados(repo_dir)
        stash_creado = False
        if modificados:
            if not req.guardar_cambios_locales_en_stash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "codigo": "CAMBIOS_LOCALES_DETECTADOS",
                        "mensaje": (
                            "Hay archivos de código modificados localmente en el servidor. "
                            "Confirmá si querés guardarlos en git stash antes de actualizar."
                        ),
                        "archivos": modificados[:20],
                    },
                )
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            stash_proc = _ejecutar_git(
                ["stash", "push", "-m", f"economytracker-pre-update-{stamp}"],
                repo_dir,
                timeout=15,
            )
            if stash_proc.returncode != 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"No se pudieron guardar los cambios locales en stash: {stash_proc.stderr}",
                )
            stash_creado = True

        # Respaldo automático obligatorio antes de aplicar cambios en disco
        respaldo_nombre = _guardar_respaldo_pre_update(db)
        db.rollback()

        req_path = repo_dir / "requirements.txt"
        hash_req_antes = _sha256_archivo(req_path)

        merge_proc = _ejecutar_git(["merge", "--ff-only", target_sha], repo_dir, timeout=30)
        if merge_proc.returncode != 0:
            extra_stash = " Tus cambios locales fueron guardados en git stash." if stash_creado else ""
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"No se pudo avanzar el repositorio (fast-forward). Respaldo previo: {respaldo_nombre}.{extra_stash}",
            )

        # Entorno sin credenciales de GitHub para subprocesos de pip y Alembic
        sub_env = os.environ.copy()
        sub_env.pop("GITHUB_TOKEN", None)
        sub_env.pop("GH_TOKEN", None)

        dependencias_actualizadas = False
        if req.instalar_dependencias and req_path.is_file():
            hash_req_despues = _sha256_archivo(req_path)
            if hash_req_despues and hash_req_despues != hash_req_antes:
                try:
                    pip_proc = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "-r", str(req_path)],
                        cwd=str(repo_dir),
                        capture_output=True,
                        text=True,
                        timeout=120,
                        shell=False,
                        env=sub_env,
                    )
                    pip_ok = pip_proc.returncode == 0
                except (subprocess.TimeoutExpired, OSError):
                    pip_ok = False
                if not pip_ok:
                    if prev_sha:
                        _ejecutar_git(["reset", "--hard", prev_sha], repo_dir, timeout=15)
                    extra_stash = " Tus cambios locales siguen en git stash." if stash_creado else ""
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Falló la instalación de dependencias nuevas; se revirtió el código. Respaldo previo: {respaldo_nombre}.{extra_stash}",
                    )
                dependencias_actualizadas = True

        migracion_rev: str | None = None
        if (repo_dir / "alembic.ini").is_file() and (
            repo_dir / "services" / "migraciones.py"
        ).is_file():
            try:
                mig_proc = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        "from services.migraciones import ejecutar_migraciones; print(ejecutar_migraciones())",
                    ],
                    cwd=str(repo_dir),
                    capture_output=True,
                    text=True,
                    timeout=60,
                    shell=False,
                    env=sub_env,
                )
                mig_ok = mig_proc.returncode == 0
                mig_stdout = mig_proc.stdout
            except (subprocess.TimeoutExpired, OSError):
                mig_ok = False
                mig_stdout = ""
            if not mig_ok:
                if prev_sha:
                    _ejecutar_git(["reset", "--hard", prev_sha], repo_dir, timeout=15)
                extra_stash = " Tus cambios locales siguen en git stash." if stash_creado else ""
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Falló la migración de base de datos; se revirtió el código. Respaldo previo: {respaldo_nombre}.{extra_stash}",
                )
            lineas_mig = [ln.strip() for ln in mig_stdout.splitlines() if ln.strip()]
            migracion_rev = lineas_mig[-1] if lineas_mig else None

        local_despues = _info_commit_local(repo_dir)
        version_nueva = _leer_version_local(repo_dir)

        with _CONFIG_LOCK:
            cfg_act = _leer_config_sin_lock()
            if cfg_act.commit_omitido is not None:
                cfg_act.commit_omitido = None
                _guardar_config_sin_lock(cfg_act)

        ahora = datetime.now(timezone.utc)
        _guardar_cache(
            {
                "repo": cfg.repo,
                "rama": cfg.rama,
                "ts": time.time(),
                "ultima_verificacion": ahora.isoformat(),
                "estado": "actualizado",
                "version_remota": version_nueva,
                "commit_remoto": local_despues["sha"],
                "commit_remoto_corto": local_despues["corto"],
                "commit_remoto_fecha": local_despues["fecha"].isoformat() if local_despues["fecha"] else None,
                "commit_remoto_mensaje": local_despues["mensaje"],
                "commits_pendientes": 0,
                "historial_pendiente": [],
                "detalle": f"El servidor está al día con la rama '{cfg.rama}'.",
            }
        )

        reinicio_programado = (
            _programar_reinicio(repo_dir) if req.reiniciar_servidor else False
        )
        return schemas.AplicarActualizacionResponse(
            actualizado=True,
            ya_estaba_actualizado=False,
            version_anterior=version_anterior,
            version_nueva=version_nueva,
            commit_anterior=local_antes["corto"],
            commit_nuevo=local_despues["corto"],
            commits_aplicados=pendientes,
            respaldo_previo_archivo=respaldo_nombre,
            stash_creado=stash_creado,
            dependencias_actualizadas=dependencias_actualizadas,
            migraciones_aplicadas=migracion_rev,
            reinicio_programado=reinicio_programado,
            detalle=(
                f"Actualización aplicada correctamente ({pendientes} commits, v{version_nueva}). "
                + ("El servidor se está reiniciando." if reinicio_programado else "Reiniciá el servidor para cargar los nuevos módulos en memoria.")
            ),
        )
    finally:
        _UPDATE_LOCK.release()
