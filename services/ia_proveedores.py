# services/ia_proveedores.py
from decimal import Decimal
import http.client
import json
import socket
import ssl
from urllib import error, parse, request


MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB

MODELOS_DEFAULT: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "openai_compatible": "gpt-4o-mini",
    "ollama": "llama3.2",
}

URLS_BASE_DEFAULT: dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com",
    "openai_compatible": "https://api.openai.com/v1",
    "ollama": "http://127.0.0.1:11434",
}


class ErrorProveedorIA(Exception):
    """Error controlado al comunicarse con un proveedor externo o local de IA."""

    def __init__(self, mensaje: str, es_timeout: bool = False) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.es_timeout = es_timeout


def requiere_api_key(proveedor: str) -> bool:
    return proveedor != "ollama"


def _extraer_detalle_error_http(exc: error.HTTPError, api_key: str) -> str:
    try:
        raw = exc.read(4096).decode("utf-8", errors="replace")
        data = json.loads(raw)
    except Exception:
        return ""

    msg = ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str):
            msg = err["message"]
        elif isinstance(err, str):
            msg = err
        elif isinstance(data.get("message"), str):
            msg = data["message"]

    msg = " ".join(msg.split()).strip()
    if api_key:
        msg = msg.replace(api_key, "***")
    if len(msg) > 200:
        msg = msg[:197] + "..."
    return msg


def _ejecutar_post_json(
    url: str,
    headers: dict[str, str],
    payload: dict,
    timeout: float,
    api_key: str = "",
) -> dict:
    parsed = parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ErrorProveedorIA(
            "La URL configurada para el proveedor de IA no es válida."
        )

    data = json.dumps(payload).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json",
        "User-Agent": "EconomyTracker/0.4",
        **headers,
    }
    req = request.Request(url, data=data, headers=req_headers, method="POST")

    try:
        with request.urlopen(req, timeout=timeout) as resp:
            raw_bytes = resp.read(MAX_RESPONSE_BYTES + 1)
    except (TimeoutError, socket.timeout) as exc:
        raise ErrorProveedorIA(
            "El proveedor de IA excedió el tiempo máximo de espera.",
            es_timeout=True,
        ) from exc
    except error.HTTPError as exc:
        if exc.code in (401, 403):
            raise ErrorProveedorIA(
                "Credenciales rechazadas por el proveedor de IA."
            ) from exc
        if exc.code == 429:
            raise ErrorProveedorIA(
                "Límite de cuota o peticiones excedido en el proveedor de IA."
            ) from exc
        detalle = _extraer_detalle_error_http(exc, api_key)
        sufijo = f": {detalle}" if detalle else "."
        raise ErrorProveedorIA(
            f"El proveedor de IA respondió con error HTTP {exc.code}{sufijo}"
        ) from exc
    except error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ErrorProveedorIA(
                "El proveedor de IA excedió el tiempo máximo de espera.",
                es_timeout=True,
            ) from exc
        raise ErrorProveedorIA(
            "No se pudo conectar con el proveedor de IA. "
            "Verifique la conexión o la URL configurada."
        ) from exc
    except (http.client.HTTPException, ssl.SSLError, OSError) as exc:
        raise ErrorProveedorIA(
            "Error de comunicación al leer la respuesta del proveedor de IA."
        ) from exc

    if len(raw_bytes) > MAX_RESPONSE_BYTES:
        raise ErrorProveedorIA(
            "La respuesta del proveedor de IA excede el tamaño máximo permitido."
        )

    try:
        raw = raw_bytes.decode("utf-8")
        resultado = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ErrorProveedorIA(
            "El proveedor de IA devolvió una respuesta JSON inválida."
        ) from exc

    if not isinstance(resultado, dict):
        raise ErrorProveedorIA(
            "El proveedor de IA devolvió una estructura de respuesta inesperada."
        )
    return resultado


def _extraer_texto_gemini(respuesta: dict) -> str:
    candidates = respuesta.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    primero = candidates[0]
    if not isinstance(primero, dict):
        return ""
    contenido = primero.get("content")
    if not isinstance(contenido, dict):
        return ""
    partes = contenido.get("parts")
    if not isinstance(partes, list):
        return ""
    textos = [
        parte["text"]
        for parte in partes
        if isinstance(parte, dict) and isinstance(parte.get("text"), str)
    ]
    return "\n".join(textos).strip()


def _extraer_texto_openai(respuesta: dict) -> str:
    choices = respuesta.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    primero = choices[0]
    if not isinstance(primero, dict):
        return ""
    mensaje = primero.get("message")
    if not isinstance(mensaje, dict):
        return ""
    contenido = mensaje.get("content")
    if isinstance(contenido, str):
        return contenido.strip()
    return ""


def _extraer_texto_ollama(respuesta: dict) -> str:
    mensaje = respuesta.get("message")
    if isinstance(mensaje, dict) and isinstance(mensaje.get("content"), str):
        return mensaje["content"].strip()
    if isinstance(respuesta.get("response"), str):
        return respuesta["response"].strip()
    return ""


def generar_texto_ia(
    *,
    proveedor: str,
    modelo: str,
    url_base: str | None,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    temperatura: Decimal,
    max_tokens: int,
    timeout: float,
) -> str:
    if proveedor not in URLS_BASE_DEFAULT:
        raise ErrorProveedorIA(f"Proveedor de IA no soportado: {proveedor}.")

    base = (url_base or URLS_BASE_DEFAULT[proveedor]).rstrip("/")

    if proveedor == "gemini":
        modelo_limpio = modelo.removeprefix("models/")
        if base.endswith("/v1beta") or base.endswith("/v1"):
            endpoint = (
                f"{base}/models/"
                f"{parse.quote(modelo_limpio, safe='')}:generateContent"
            )
        else:
            endpoint = (
                f"{base}/v1beta/models/"
                f"{parse.quote(modelo_limpio, safe='')}:generateContent"
            )
        headers = {"x-goog-api-key": api_key}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": float(temperatura),
                "maxOutputTokens": int(max_tokens),
            },
        }
        respuesta = _ejecutar_post_json(
            endpoint, headers, payload, timeout, api_key=api_key
        )
        texto = _extraer_texto_gemini(respuesta)
        if not texto:
            candidates = respuesta.get("candidates")
            if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict):
                finish_reason = candidates[0].get("finishReason")
                if finish_reason == "MAX_TOKENS":
                    raise ErrorProveedorIA(
                        "El modelo agotó max_tokens antes de generar la respuesta "
                        "(subí max_tokens, por ejemplo a 2048 o 4096)."
                    )
                if finish_reason in (
                    "SAFETY",
                    "RECITATION",
                    "BLOCKLIST",
                    "PROHIBITED_CONTENT",
                    "SPII",
                ):
                    raise ErrorProveedorIA(
                        f"El proveedor bloqueó la respuesta por políticas de seguridad ({finish_reason})."
                    )

    elif proveedor == "openai_compatible":
        if base.endswith("/chat/completions"):
            endpoint = base
        elif parse.urlparse(base).path in ("", "/"):
            endpoint = f"{base}/v1/chat/completions"
        else:
            endpoint = f"{base}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"}
        payload = {
            "model": modelo,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": float(temperatura),
            "max_tokens": int(max_tokens),
        }
        respuesta = _ejecutar_post_json(
            endpoint, headers, payload, timeout, api_key=api_key
        )
        texto = _extraer_texto_openai(respuesta)

    else:  # ollama
        if base.endswith("/api/chat"):
            endpoint = base
        elif base.endswith("/api"):
            endpoint = f"{base}/chat"
        else:
            endpoint = f"{base}/api/chat"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        payload = {
            "model": modelo,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": float(temperatura),
                "num_predict": int(max_tokens),
            },
        }
        respuesta = _ejecutar_post_json(
            endpoint, headers, payload, timeout, api_key=api_key
        )
        texto = _extraer_texto_ollama(respuesta)

    if not texto:
        raise ErrorProveedorIA("El proveedor de IA devolvió una respuesta vacía.")
    return texto
