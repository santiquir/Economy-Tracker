# tests/test_frontend_etapa4.py
import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from urllib import error, parse, request


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_PATH = "/tmp/test_economy_etapa4.db"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FrontendEtapa4TestCase(unittest.TestCase):
    proc: subprocess.Popen | None = None
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)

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
        env["UI_DATA_DIR"] = "/tmp/test_ui_data_etapa4"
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
                code, _, _ = cls._get("/health")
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

    @classmethod
    def _get(cls, path: str) -> tuple[int, str, str]:
        url = f"{cls.base_url}{path}"
        req = request.Request(url, method="GET")
        try:
            with request.urlopen(req, timeout=5) as resp:
                ctype = resp.headers.get("Content-Type", "")
                body = resp.read().decode("utf-8")
                return resp.status, ctype, body
        except error.HTTPError as exc:
            ctype = exc.headers.get("Content-Type", "")
            body = exc.read().decode("utf-8")
            return exc.code, ctype, body

    def test_01_raiz_html_servida(self) -> None:
        code, ctype, body = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("EconomyTracker", body)
        self.assertIn('id="view-container"', body)
        self.assertNotIn('id="sidebar-toggle"', body)
        self.assertIn('id="sidebar-collapse-btn"', body)
        self.assertIn("/static/js/app.js", body)
        self.assertIn("/static/css/styles.css", body)
        for emoji_viejo in ("📊", "🐷", "⚙️"):
            self.assertNotIn(emoji_viejo, body)

    def test_02_archivos_estaticos_css_y_js(self) -> None:
        estaticos = [
            ("/static/css/styles.css", "text/css"),
            ("/static/js/app.js", "javascript"),
            ("/static/js/api.js", "javascript"),
            ("/static/js/icons.js", "javascript"),
            ("/static/js/format.js", "javascript"),
            ("/static/js/charts.js", "javascript"),
            ("/static/js/theme.js", "javascript"),
            ("/static/js/dashboard_widgets.js", "javascript"),
            ("/static/js/views/dashboard.js", "javascript"),
            ("/static/js/views/movimientos.js", "javascript"),
            ("/static/js/views/cuentas_categorias.js", "javascript"),
            ("/static/js/views/presupuestos.js", "javascript"),
            ("/static/js/views/ia.js", "javascript"),
            ("/static/js/views/ajustes.js", "javascript"),
            ("/static/manifest.json", "json"),
            ("/static/icon.svg", "image/svg+xml"),
        ]
        for ruta, tipo_esperado in estaticos:
            code, ctype, body = self._get(ruta)
            self.assertEqual(code, 200, ruta)
            self.assertIn(tipo_esperado, ctype.lower(), (ruta, ctype))
            self.assertGreater(len(body.strip()), 50, ruta)
            if ruta == "/static/js/views/ajustes.js":
                self.assertNotIn("Guardado en el servidor (compartido entre dispositivos)", body)
            if ruta == "/static/manifest.json":
                self.assertIn("EconomyTracker", body)

    def test_03_api_y_estaticos_sin_colisiones(self) -> None:
        for ruta in ("/health", "/cuentas/", "/reportes/dashboard", "/ia/estado", "/preferencias/"):
            code, ctype, body = self._get(ruta)
            self.assertEqual(code, 200, ruta)
            self.assertIn("application/json", ctype)
            json.loads(body)

        code, _, _ = self._get("/static/no_existe.js")
        self.assertEqual(code, 404)

    def test_04_traversal_no_expone_env_ni_db(self) -> None:
        parsed = parse.urlparse(self.base_url)
        for path in ("/static/../.env", "/static/.env", "/static/../finanzas.db"):
            conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
            try:
                conn.request("GET", path)
                resp = conn.getresponse()
                resp.read()
                self.assertIn(resp.status, (400, 404), (path, resp.status))
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
