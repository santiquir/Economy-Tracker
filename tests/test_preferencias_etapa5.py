# tests/test_preferencias_etapa5.py
import base64
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import unittest
from urllib import error, parse, request


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_PATH = "/tmp/test_economy_etapa5.db"
TEST_UI_DIR = "/tmp/test_ui_data_etapa5"

# PNG válido mínimo (1x1 px)
PNG_1X1_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PreferenciasEtapa5TestCase(unittest.TestCase):
    proc: subprocess.Popen | None = None
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

        port = _puerto_libre()
        cls.base_url = f"http://127.0.0.1:{port}"

        env = os.environ.copy()
        env["IA_API_KEY"] = ""
        env["IA_HABILITADA"] = "true"
        env["IA_PROVEEDOR"] = ""
        env["IA_MODELO"] = ""
        env["IA_URL_BASE"] = ""
        env["IA_PROMPT_PATH"] = ""
        env["IA_TIMEOUT_SEGUNDOS"] = "20"
        env["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
        env["UI_DATA_DIR"] = TEST_UI_DIR
        env["SQL_ECHO"] = "false"

        cls.proc = subprocess.Popen(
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
            if cls.proc.poll() is not None:
                stdout, stderr = cls.proc.communicate()
                raise RuntimeError(
                    f"Uvicorn terminó inesperadamente:\n{stdout.decode()}\n{stderr.decode()}"
                )
            try:
                code, _, _ = cls._request("GET", "/health")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Timeout esperando a que uvicorn iniciara.")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.proc is not None and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait()
        if cls.proc is not None:
            if cls.proc.stdout:
                cls.proc.stdout.close()
            if cls.proc.stderr:
                cls.proc.stderr.close()
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

    @classmethod
    def _request(
        cls, method: str, path: str, payload: dict | None = None
    ) -> tuple[int, str, bytes]:
        url = f"{cls.base_url}{path}"
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.headers.get("Content-Type", ""), resp.read()
        except error.HTTPError as exc:
            return exc.code, exc.headers.get("Content-Type", ""), exc.read()

    @classmethod
    def _request_with_headers(cls, method: str, path: str) -> tuple[int, dict, bytes]:
        url = f"{cls.base_url}{path}"
        req = request.Request(url, method=method)
        try:
            with request.urlopen(req, timeout=5) as resp:
                return (
                    resp.status,
                    {k.lower(): v for k, v in resp.headers.items()},
                    resp.read(),
                )
        except error.HTTPError as exc:
            return (
                exc.code,
                {k.lower(): v for k, v in exc.headers.items()},
                exc.read(),
            )

    def test_01_defaults_patch_put_y_seguridad(self) -> None:
        # 1. GET defaults
        code, _, raw = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        prefs = json.loads(raw.decode("utf-8"))
        self.assertEqual(prefs["preset"], "moderno")
        self.assertEqual(prefs["modo"], "dark")
        self.assertEqual(prefs["marca"]["titulo"], "EconomyTracker")
        self.assertEqual(prefs["marca"]["logo_icono"], "ET")
        self.assertEqual(prefs["estilo"]["fuente"], "moderna")
        self.assertEqual(prefs["estilo"]["radio_bordes"], 8)
        self.assertEqual(prefs["colores_claro"]["border"], "#c7cdd6")

        # 2. PATCH parcial y persistencia
        code, _, raw = self._request(
            "PATCH",
            "/preferencias/",
            {
                "preset": "personalizado",
                "marca": {"titulo": "Mi Billetera", "logo_icono": "🚀"},
                "estilo": {"fuente": "tecnologica", "sombras": "glow", "radio_bordes": 4},
                "colores_oscuro": {"accent": "#06b6d4", "btn_secondary_bg": "#112233"},
                "utilidades": {"modo_privacidad": True, "moneda": "USD"},
            },
        )
        self.assertEqual(code, 200, raw.decode("utf-8"))

        code, _, raw = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        act = json.loads(raw.decode("utf-8"))
        self.assertEqual(act["marca"]["titulo"], "Mi Billetera")
        self.assertEqual(act["marca"]["logo_icono"], "🚀")
        self.assertEqual(act["estilo"]["fuente"], "tecnologica")
        self.assertEqual(act["estilo"]["sombras"], "glow")
        self.assertEqual(act["colores_oscuro"]["accent"], "#06b6d4")
        self.assertTrue(act["utilidades"]["modo_privacidad"])
        self.assertEqual(act["utilidades"]["moneda"], "USD")

        # 3. Validaciones de seguridad (CSS injection, URL peligrosa, extra fields)
        for bad_patch in (
            {"colores_oscuro": {"accent": "#123456; color:red"}},
            {"colores_claro": {"bg_app": "red"}},
            {"estilo": {"fondo_imagen_url": "javascript:alert(1)"}},
            {"estilo": {"fondo_imagen_url": "file:///etc/passwd"}},
            {"estilo": {"fondo_imagen_url": "https://site.com/a.png);background:red"}},
            {"estilo": {"fondo_imagen_url": "https://site.com/a.png\\"}},
            {"estilo": {"fondo_imagen_url": "https://site.com/a b.png"}},
            {"marca": {"logo_imagen_url": "ftp://example.com/logo.png"}},
            {"campo_extra": 123},
            {},
        ):
            code, _, _ = self._request("PATCH", "/preferencias/", bad_patch)
            self.assertEqual(code, 422, bad_patch)

        # 4. PUT importar tema completo
        act["marca"]["titulo"] = "Importado OK"
        code, _, raw = self._request("PUT", "/preferencias/", act)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw.decode("utf-8"))["marca"]["titulo"], "Importado OK")

    def test_02_subida_imagen_magic_bytes_traversal_y_reset(self) -> None:
        # 1. Subir PNG válido para logo (con prefijo data URI)
        code, _, raw = self._request(
            "POST",
            "/preferencias/imagen",
            {"destino": "logo", "contenido_base64": f"data:image/png;base64,{PNG_1X1_B64}"},
        )
        self.assertEqual(code, 201, raw.decode("utf-8"))
        res_logo = json.loads(raw.decode("utf-8"))
        self.assertTrue(res_logo["url"].startswith("/preferencias/media/logo.png"))

        # Subir PNG válido para fondo (sin prefijo)
        code, _, raw = self._request(
            "POST",
            "/preferencias/imagen",
            {"destino": "fondo", "contenido_base64": PNG_1X1_B64},
        )
        self.assertEqual(code, 201)

        # Verificar descarga real del media
        code, headers, body = self._request_with_headers("GET", "/preferencias/media/logo.png")
        self.assertEqual(code, 200)
        self.assertEqual(headers.get("content-type"), "image/png")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertTrue(body.startswith(b"\x89PNG\r\n\x1a\n"))

        # 2. Rechazar SVG (posible XSS) e inválido Base64
        svg_b64 = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>').decode()
        code, _, _ = self._request(
            "POST",
            "/preferencias/imagen",
            {"destino": "logo", "contenido_base64": svg_b64},
        )
        self.assertEqual(code, 400)

        code, _, _ = self._request(
            "POST",
            "/preferencias/imagen",
            {"destino": "fondo", "contenido_base64": "!!!NO_ES_BASE64_VALIDO!!!"},
        )
        self.assertEqual(code, 400)

        # 3. Rechazar traversal y nombres no permitidos
        parsed = parse.urlparse(self.base_url)
        for bad_path in (
            "/preferencias/media/..%2F.env",
            "/preferencias/media/otro.png",
            "/preferencias/media/logo.svg",
        ):
            conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
            try:
                conn.request("GET", bad_path)
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 404, bad_path)
            finally:
                conn.close()

        # 4. Reset restaura valores de fábrica y borra archivos subidos
        code, _, raw = self._request("POST", "/preferencias/reset", {})
        self.assertEqual(code, 200)
        rst = json.loads(raw.decode("utf-8"))
        self.assertEqual(rst["marca"]["titulo"], "EconomyTracker")
        self.assertEqual(rst["marca"]["logo_tipo"], "icono")
        self.assertIsNone(rst["estilo"]["fondo_imagen_url"])

        code, _, _ = self._request("GET", "/preferencias/media/logo.png")
        self.assertEqual(code, 404)

    def test_03_migracion_paleta_clara_legacy(self) -> None:
        # Simular preferencias guardadas con la paleta clara/oscura anterior (#dce3ee / #0f141c)
        legacy = {
            "preset": "moderno",
            "modo": "light",
            "marca": {
                "titulo": "EconomyTracker",
                "subtitulo": "Finanzas Personales",
                "logo_tipo": "icono",
                "logo_icono": "₿",
            },
            "estilo": {
                "radio_bordes": 12,
            },
            "colores_oscuro": {
                "bg_app": "#0f141c",
                "bg_sidebar": "#121822",
                "bg_surface": "#161d27",
                "bg_elevated": "#1e2736",
                "border": "#2a3649",
                "text_primary": "#e6edf7",
                "text_secondary": "#93a4bc",
                "accent": "#3b82f6",
                "btn_secondary_bg": "#1e2736",
                "btn_secondary_text": "#e6edf7",
                "ingreso": "#10b981",
                "egreso": "#f43f5e",
                "alerta": "#f59e0b",
            },
            "colores_claro": {
                "bg_app": "#f4f7fb",
                "bg_sidebar": "#ffffff",
                "bg_surface": "#ffffff",
                "bg_elevated": "#f8fafd",
                "border": "#dce3ee",
                "text_primary": "#0f172a",
                "text_secondary": "#475569",
                "accent": "#2563eb",
                "btn_secondary_bg": "#f8fafd",
                "btn_secondary_text": "#0f172a",
                "ingreso": "#059669",
                "egreso": "#e11d48",
                "alerta": "#d97706",
            },
        }
        prefs_path = os.path.join(TEST_UI_DIR, "preferencias_ui.json")
        os.makedirs(TEST_UI_DIR, exist_ok=True)
        with open(prefs_path, "w", encoding="utf-8") as fh:
            json.dump(legacy, fh)

        code, _, raw = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200, raw.decode("utf-8"))
        act = json.loads(raw.decode("utf-8"))
        self.assertEqual(act["colores_claro"]["border"], "#c7cdd6")
        self.assertEqual(act["colores_claro"]["bg_elevated"], "#f4f5f7")
        self.assertEqual(act["colores_claro"]["bg_app"], "#f3f4f6")
        self.assertEqual(act["colores_claro"]["btn_secondary_bg"], "#f4f5f7")
        self.assertEqual(act["colores_oscuro"]["bg_app"], "#0c0d10")
        self.assertEqual(act["estilo"]["radio_bordes"], 8)
        self.assertEqual(act["marca"]["logo_icono"], "ET")

        # Limpiar estado al de fábrica al terminar
        self._request("POST", "/preferencias/reset", {})

    def test_04_tablero_dashboard_widgets_y_validaciones(self) -> None:
        # 1. Defaults de tablero presentes
        code, _, raw = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        prefs = json.loads(raw.decode("utf-8"))
        dash = prefs["dashboard"]
        self.assertTrue(dash["compacto"])
        self.assertEqual(len(dash["widgets"]), 9)
        self.assertEqual(dash["widgets"][0]["tipo"], "kpi_patrimonio")

        # 2. Personalizar orden, tamaños, nuevos widgets y config
        nuevo_tablero = {
            "compacto": False,
            "widgets": [
                {
                    "id": "w_kpi_ahorro",
                    "tipo": "kpi_ahorro",
                    "ancho": "lg",
                    "config": {"col": 4, "row": 1, "cols": 6, "alto": 180},
                },
                {
                    "id": "w_grafico_evolucion",
                    "tipo": "grafico_evolucion",
                    "ancho": "full",
                    "config": {"meses": 12, "col": 1, "row": 2, "cols": 12},
                },
                {"id": "w_patrimonio_tipos", "tipo": "patrimonio_tipos", "ancho": "md", "config": {"col": 1, "row": 3, "cols": 4}},
                {"id": "w_accesos_rapidos", "tipo": "accesos_rapidos", "ancho": "sm", "config": {"col": 10, "row": 3, "cols": 3}},
            ],
        }
        code, _, raw = self._request("PATCH", "/preferencias/", {"dashboard": nuevo_tablero})
        self.assertEqual(code, 200, raw.decode("utf-8"))
        actualizado = json.loads(raw.decode("utf-8"))["dashboard"]
        self.assertFalse(actualizado["compacto"])
        self.assertEqual(len(actualizado["widgets"]), 4)
        self.assertEqual(actualizado["widgets"][1]["config"]["meses"], 12)
        self.assertEqual(actualizado["widgets"][0]["ancho"], "lg")
        self.assertEqual(actualizado["widgets"][0]["config"]["col"], 4)
        self.assertEqual(actualizado["widgets"][0]["config"]["row"], 1)
        self.assertEqual(actualizado["widgets"][3]["config"]["col"], 10)

        # 3. Rechazos 422 ante IDs duplicados, ancho inválido, claves/objetos inválidos en config
        bad_boards = [
            {
                "compacto": True,
                "widgets": [
                    {"id": "dup_1", "tipo": "kpi_patrimonio", "ancho": "sm", "config": {}},
                    {"id": "dup_1", "tipo": "kpi_ingresos", "ancho": "sm", "config": {}},
                ],
            },
            {
                "compacto": True,
                "widgets": [
                    {"id": "w_1", "tipo": "kpi_patrimonio", "ancho": "gigante", "config": {}},
                ],
            },
            {
                "compacto": True,
                "widgets": [
                    {
                        "id": "w_1",
                        "tipo": "kpi_patrimonio",
                        "ancho": "sm",
                        "config": {"clave-invalida!": 1},
                    },
                ],
            },
            {
                "compacto": True,
                "widgets": [
                    {
                        "id": "w_1",
                        "tipo": "kpi_patrimonio",
                        "ancho": "sm",
                        "config": {"anidado": {"x": 1}},
                    },
                ],
            },
        ]
        for bad in bad_boards:
            code, _, _ = self._request("PATCH", "/preferencias/", {"dashboard": bad})
            self.assertEqual(code, 422, bad)

        self._request("POST", "/preferencias/reset", {})


if __name__ == "__main__":
    unittest.main()
