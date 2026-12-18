# tests/test_ia_etapa3.py
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from urllib import error, request


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _MockUpstreamState:
    def __init__(self) -> None:
        self.modo = "ok"
        self.ultimo_request: dict | None = None


def _iniciar_mock_upstream() -> tuple[ThreadingHTTPServer, _MockUpstreamState, str]:
    estado = _MockUpstreamState()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length).decode("utf-8") if length else "{}"
            body = json.loads(raw_body)
            estado.ultimo_request = {
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            }

            if estado.modo == "slow":
                time.sleep(1.6)

            if estado.modo == "http_429":
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b'{"error": "rate limit"}')
                return

            if estado.modo == "http_500":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'{"error": "internal"}')
                return

            if estado.modo == "invalid_json":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b"NOT-JSON")
                return

            if estado.modo == "invalid_utf8":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b"\xff\xfe")
                return

            if estado.modo == "empty_text":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": "   "}}]}).encode("utf-8"))
                return

            if estado.modo == "gemini_max_tokens":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"role": "model"}}]}
                    ).encode("utf-8")
                )
                return

            if ":generateContent" in self.path:
                resp = {
                    "candidates": [
                        {"content": {"parts": [{"text": "Análisis Gemini OK"}]}}
                    ]
                }
            elif self.path.endswith("/chat/completions"):
                resp = {
                    "choices": [{"message": {"content": "Análisis OpenAI OK"}}]
                }
            elif self.path.endswith("/api/chat"):
                resp = {"message": {"content": "Análisis Ollama OK"}}
            else:
                self.send_response(404)
                self.end_headers()
                return

            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(resp).encode("utf-8"))
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    return server, estado, url


class _UvicornHarness:
    def __init__(self, db_path: str, extra_env: dict[str, str]) -> None:
        self.db_path = db_path
        self.extra_env = extra_env
        self.proc: subprocess.Popen | None = None
        self.base_url = ""

    def start(self) -> None:
        for path in (self.db_path, f"{self.db_path}-wal", f"{self.db_path}-shm"):
            if os.path.exists(path):
                os.remove(path)

        port = _puerto_libre()
        self.base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env["IA_API_KEY"] = ""
        env["IA_HABILITADA"] = "true"
        env["IA_PROVEEDOR"] = ""
        env["IA_MODELO"] = ""
        env["IA_URL_BASE"] = ""
        env["IA_PROMPT_PATH"] = ""
        env["IA_TIMEOUT_SEGUNDOS"] = "20"
        env["DATABASE_URL"] = f"sqlite:///{self.db_path}"
        env["SQL_ECHO"] = "false"
        env.update(self.extra_env)

        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        deadline = time.time() + 15
        while time.time() < deadline:
            if self.proc.poll() is not None:
                stdout, stderr = self.proc.communicate()
                raise RuntimeError(
                    f"Uvicorn terminó inesperadamente:\n{stdout.decode()}\n{stderr.decode()}"
                )
            try:
                code, _ = self.request("GET", "/health")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Timeout esperando a que uvicorn iniciara.")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.proc is not None:
            if self.proc.stdout:
                self.proc.stdout.close()
            if self.proc.stderr:
                self.proc.stderr.close()
        for path in (self.db_path, f"{self.db_path}-wal", f"{self.db_path}-shm"):
            if os.path.exists(path):
                os.remove(path)

    def request(
        self, method: str, path: str, payload: dict | None = None
    ) -> tuple[int, dict | list | None]:
        url = f"{self.base_url}{path}"
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=8) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw else None)
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            body = json.loads(raw) if raw else None
            return exc.code, body


class TestIAZeroBreakageSinKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mock_server, cls.mock_state, cls.mock_url = _iniciar_mock_upstream()
        cls.app = _UvicornHarness("/tmp/test_economy_etapa3_a.db", {})
        cls.app.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.stop()
        cls.mock_server.shutdown()
        cls.mock_server.server_close()

    def test_01_app_funciona_normal_y_ollama_sin_api_key(self) -> None:
        # El resto de la app sigue operativa sin IA
        code, health = self.app.request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(health, {"status": "ok"})

        code, cta = self.app.request(
            "POST",
            "/cuentas/",
            {"nombre": "Cuenta Sin IA", "tipo": "Banco", "saldo_actual": "100.00"},
        )
        self.assertEqual(code, 201, cta)

        code, dash = self.app.request("GET", "/reportes/dashboard")
        self.assertEqual(code, 200)

        # Estado inicial seguro (desactivada)
        code, estado = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertFalse(estado["activa"])
        self.assertFalse(estado["disponible"])
        self.assertEqual(estado["estado"], "desactivada")
        self.assertTrue(estado["prompt_base_cargado"])

        code, cfg = self.app.request("GET", "/ia/configuracion")
        self.assertEqual(code, 200)
        self.assertFalse(cfg["activa"])
        self.assertFalse(cfg["api_key_configurada"])
        self.assertIsNone(cfg["actualizado_en"])

        # Analizar con IA desactivada -> 409
        code, _ = self.app.request("POST", "/ia/analizar", {})
        self.assertEqual(code, 409)

        # Activar Gemini sin IA_API_KEY -> sin_configurar (503 al analizar)
        code, cfg_gem = self.app.request(
            "PATCH",
            "/ia/configuracion",
            {"activa": True, "proveedor": "gemini"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(cfg_gem["activa"])

        code, estado = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertEqual(estado["estado"], "sin_configurar")
        self.assertFalse(estado["disponible"])

        code, _ = self.app.request("POST", "/ia/analizar", {})
        self.assertEqual(code, 503)

        # Validaciones de seguridad URL y PATCH
        for bad_payload in (
            {},
            {"activa": None},
            {"url_base": "file:///etc/passwd"},
            {"url_base": "ftp://example.com"},
            {"url_base": "https://example.com?foo=bar"},
        ):
            code, _ = self.app.request("PATCH", "/ia/configuracion", bad_payload)
            self.assertEqual(code, 422, bad_payload)

        # Cambiar de gemini a ollama sin enviar modelo -> auto-ajusta modelo por defecto
        code, cfg_auto = self.app.request(
            "PATCH",
            "/ia/configuracion",
            {"proveedor": "ollama", "url_base": self.mock_url},
        )
        self.assertEqual(code, 200)
        self.assertEqual(cfg_auto["modelo"], "llama3.2")

        code, estado = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertEqual(estado["estado"], "lista")
        self.assertTrue(estado["disponible"])
        self.assertFalse(estado["api_key_requerida"])

        code, resp_ia = self.app.request("POST", "/ia/analizar")
        self.assertEqual(code, 200, resp_ia)
        self.assertEqual(resp_ia["analisis"], "Análisis Ollama OK")
        self.assertEqual(resp_ia["proveedor"], "ollama")

        # Resetear url_base con null
        code, cfg_reset = self.app.request(
            "PATCH", "/ia/configuracion", {"url_base": None}
        )
        self.assertEqual(code, 200)
        self.assertIsNone(cfg_reset["url_base"])


class TestIAAdaptersBibliaYResiliencia(unittest.TestCase):
    PROMPT_PATH = "/tmp/test_biblia_ia_etapa3.md"

    @classmethod
    def setUpClass(cls) -> None:
        with open(cls.PROMPT_PATH, "w", encoding="utf-8") as f:
            f.write("REGLA_BIBLIA_V1: Analiza siempre el ahorro neto.")

        cls.mock_server, cls.mock_state, cls.mock_url = _iniciar_mock_upstream()
        cls.app = _UvicornHarness(
            "/tmp/test_economy_etapa3_b.db",
            {
                "IA_API_KEY": "test-secret-key",
                "IA_TIMEOUT_SEGUNDOS": "1",
                "IA_PROMPT_PATH": cls.PROMPT_PATH,
            },
        )
        cls.app.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.stop()
        cls.mock_server.shutdown()
        cls.mock_server.server_close()
        if os.path.exists(cls.PROMPT_PATH):
            os.remove(cls.PROMPT_PATH)

    def test_01_adaptadores_biblia_en_caliente_y_fallos(self) -> None:
        # Datos financieros reales
        _, cta = self.app.request(
            "POST",
            "/cuentas/",
            {"nombre": "Banco IA", "tipo": "Banco", "saldo_actual": "1500.00"},
        )
        _, cat = self.app.request("POST", "/categorias/", {"nombre": "Comida IA"})
        self.app.request(
            "POST",
            "/transacciones/",
            {
                "monto": "250.00",
                "motivo": "Super",
                "tipo": "EGRESO",
                "cuenta_id": cta["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-10T12:00:00Z",
            },
        )

        # Configurar Gemini apuntando al mock
        code, cfg = self.app.request(
            "PATCH",
            "/ia/configuracion",
            {
                "activa": True,
                "proveedor": "gemini",
                "modelo": "gemini-3.5-flash-lite",
                "url_base": self.mock_url,
                "contexto_financiero": "Priorizar fondo de emergencia.",
                "temperatura": "0.20",
                "max_tokens": 512,
            },
        )
        self.assertEqual(code, 200, cfg)
        self.assertTrue(cfg["api_key_configurada"])
        self.assertNotIn("test-secret-key", json.dumps(cfg))

        # 1. Analizar con Gemini
        code, res_gem = self.app.request(
            "POST",
            "/ia/analizar",
            {"mes_anio": "2026-12", "consulta": "¿Cómo vengo este mes?"},
        )
        self.assertEqual(code, 200, res_gem)
        self.assertEqual(res_gem["analisis"], "Análisis Gemini OK")
        self.assertTrue(res_gem["prompt_base_personalizado"])
        self.assertTrue(res_gem["generado_en"].endswith("Z"))
        self.assertNotIn("test-secret-key", json.dumps(res_gem))

        req = self.mock_state.ultimo_request
        assert req is not None
        self.assertEqual(req["headers"].get("x-goog-api-key"), "test-secret-key")
        self.assertNotIn("key=", req["path"])
        sys_txt = req["body"]["systemInstruction"]["parts"][0]["text"]
        usr_txt = req["body"]["contents"][0]["parts"][0]["text"]
        self.assertIn("REGLA_BIBLIA_V1", sys_txt)
        self.assertIn("Priorizar fondo de emergencia.", sys_txt)
        self.assertIn("250.00", usr_txt)
        self.assertIn("¿Cómo vengo este mes?", usr_txt)

        # 2. Editar biblia .md en caliente sin reiniciar uvicorn
        with open(self.PROMPT_PATH, "w", encoding="utf-8") as f:
            f.write("REGLA_BIBLIA_V2: Modo ahorro estricto.")

        code, res_v2 = self.app.request(
            "POST", "/ia/analizar", {"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        sys_txt_v2 = self.mock_state.ultimo_request["body"]["systemInstruction"]["parts"][0]["text"]
        self.assertIn("REGLA_BIBLIA_V2", sys_txt_v2)

        # 2b. Gemini con /v1beta en url_base y prefijo models/ en modelo -> no duplica
        code, _ = self.app.request(
            "PATCH",
            "/ia/configuracion",
            {
                "url_base": f"{self.mock_url}/v1beta",
                "modelo": "models/gemini-3.5-flash-lite",
            },
        )
        self.assertEqual(code, 200)
        code, res_v1b = self.app.request(
            "POST", "/ia/analizar", {"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200, res_v1b)
        self.assertEqual(
            self.mock_state.ultimo_request["path"],
            "/v1beta/models/gemini-3.5-flash-lite:generateContent",
        )

        # 2c. Gemini finishReason=MAX_TOKENS sin texto -> 502 con detalle claro
        self.mock_state.modo = "gemini_max_tokens"
        code, err_mt = self.app.request(
            "POST", "/ia/analizar", {"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 502)
        self.assertIn("max_tokens", err_mt["detail"])
        self.mock_state.modo = "ok"
        self.app.request(
            "PATCH",
            "/ia/configuracion",
            {"url_base": self.mock_url, "modelo": "gemini-3.5-flash-lite"},
        )

        # 3. Archivo .md con bytes no-UTF8 -> fallback seguro sin romperse
        with open(self.PROMPT_PATH, "wb") as f:
            f.write(b"\xe1\xe9\xed")
        code, estado_bad_md = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertFalse(estado_bad_md["prompt_base_cargado"])

        # Eliminar .md -> fallback seguro sin romperse
        os.remove(self.PROMPT_PATH)
        code, estado_sin_md = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertFalse(estado_sin_md["prompt_base_cargado"])
        self.assertTrue(estado_sin_md["disponible"])

        code, res_fallback = self.app.request(
            "POST", "/ia/analizar", {"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertFalse(res_fallback["prompt_base_personalizado"])

        # 4. Cambiar a openai_compatible
        code, _ = self.app.request(
            "PATCH",
            "/ia/configuracion",
            {"proveedor": "openai_compatible", "modelo": "gpt-4o-mini"},
        )
        self.assertEqual(code, 200)
        code, res_oai = self.app.request(
            "POST", "/ia/analizar", {"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200, res_oai)
        self.assertEqual(res_oai["analisis"], "Análisis OpenAI OK")
        self.assertEqual(
            self.mock_state.ultimo_request["headers"].get("authorization"),
            "Bearer test-secret-key",
        )

        # 5. Fallos del proveedor -> 502 / 504 controlados
        for modo, expected_code in (
            ("http_429", 502),
            ("http_500", 502),
            ("invalid_json", 502),
            ("invalid_utf8", 502),
            ("empty_text", 502),
            ("slow", 504),
        ):
            self.mock_state.modo = modo
            code, err = self.app.request(
                "POST", "/ia/analizar", {"mes_anio": "2026-12"}
            )
            self.assertEqual(code, expected_code, (modo, err))
            self.assertNotIn("test-secret-key", json.dumps(err))

        self.mock_state.modo = "ok"

        # 6. Puerto cerrado -> 502 controlado
        puerto_cerrado = _puerto_libre()
        self.app.request(
            "PATCH",
            "/ia/configuracion",
            {"url_base": f"http://127.0.0.1:{puerto_cerrado}"},
        )
        code, _ = self.app.request("POST", "/ia/analizar", {"mes_anio": "2026-12"})
        self.assertEqual(code, 502)


class TestIAKillSwitchEntorno(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _UvicornHarness(
            "/tmp/test_economy_etapa3_c.db",
            {"IA_HABILITADA": "false", "IA_API_KEY": "test-secret-key"},
        )
        cls.app.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.stop()

    def test_01_kill_switch_bloquea_analisis(self) -> None:
        self.app.request("PATCH", "/ia/configuracion", {"activa": True})
        code, estado = self.app.request("GET", "/ia/estado")
        self.assertEqual(code, 200)
        self.assertFalse(estado["habilitada_entorno"])
        self.assertFalse(estado["disponible"])
        self.assertEqual(estado["estado"], "bloqueada_entorno")

        code, _ = self.app.request("POST", "/ia/analizar", {})
        self.assertEqual(code, 409)


if __name__ == "__main__":
    unittest.main()
