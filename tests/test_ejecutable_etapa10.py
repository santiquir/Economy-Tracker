# tests/test_ejecutable_etapa10.py
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from urllib import error, request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_TMP = Path("/tmp/test_et10_ejecutable")


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _iniciar_mock_github_releases(version_remota: str = "1.7.0"):
    contenido_ver = f'APP_VERSION = "{version_remota}"\n'.encode("utf-8")
    contenido_b64 = base64.b64encode(contenido_ver).decode("ascii")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if "/contents/version.py" in self.path:
                payload = json.dumps(
                    {
                        "name": "version.py",
                        "encoding": "base64",
                        "content": contenido_b64,
                    }
                ).encode("utf-8")
            else:
                payload = json.dumps(
                    {
                        "sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
                        "commit": {
                            "message": f"Release v{version_remota}",
                            "committer": {"date": "2026-12-20T00:00:00Z"},
                        },
                    }
                ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def _http_get(url: str, timeout: float = 5.0) -> tuple[int, str]:
    req = request.Request(url, method="GET")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def _http_post_json(url: str, payload: dict | None = None, timeout: float = 5.0) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else b""
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = request.Request(url, data=data, headers=headers, method="POST")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return exc.code, json.loads(raw) if raw else {}


def _esperar_health(base_url: str, proc: subprocess.Popen, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate()
            raise RuntimeError(
                f"Proceso terminó antes de responder /health:\n"
                f"{out.decode(errors='replace')}\n{err.decode(errors='replace')}"
            )
        try:
            code, _ = _http_get(f"{base_url}/health", timeout=1.0)
            if code == 200:
                return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError("Timeout esperando /health")


def _detener_proc(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    if proc.stdout:
        proc.stdout.close()
    if proc.stderr:
        proc.stderr.close()


class EjecutableEtapa10TestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if BASE_TMP.exists():
            shutil.rmtree(BASE_TMP)
        BASE_TMP.mkdir(parents=True, exist_ok=True)
        cls.mock_server, cls.mock_url = _iniciar_mock_github_releases("1.9.0")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.mock_server.shutdown()
        cls.mock_server.server_close()
        if BASE_TMP.exists():
            shutil.rmtree(BASE_TMP)

    def test_01_modo_congelado_portable_separa_bundle_de_datos(self) -> None:
        bundle_dir = BASE_TMP / "bundle"
        fake_git_parent = BASE_TMP / "padre_con_git"
        portable_dir = fake_git_parent / "portable"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        (fake_git_parent / ".git").mkdir(parents=True, exist_ok=True)
        portable_dir.mkdir(parents=True, exist_ok=True)

        # Copiar únicamente recursos de solo lectura al bundle simulado
        shutil.copytree(PROJECT_ROOT / "static", bundle_dir / "static")
        shutil.copytree(PROJECT_ROOT / "alembic", bundle_dir / "alembic")
        shutil.copy2(PROJECT_ROOT / "alembic.ini", bundle_dir / "alembic.ini")
        shutil.copytree(PROJECT_ROOT / "prompts", bundle_dir / "prompts")

        # Verificar que static/icon.ico existe y tiene cabecera ICO válida
        ico_path = PROJECT_ROOT / "static" / "icon.ico"
        self.assertTrue(ico_path.is_file())
        ico_bytes = ico_path.read_bytes()
        self.assertTrue(ico_bytes.startswith(b"\x00\x00\x01\x00"))
        self.assertGreater(len(ico_bytes), 200)

        port = _puerto_libre()
        base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.pop("DATABASE_URL", None)
        env.pop("UI_DATA_DIR", None)
        env.pop("ACTUALIZACIONES_REPO_DIR", None)
        env["ET_SIMULATE_FROZEN"] = "1"
        env["ET_BUNDLE_DIR"] = str(bundle_dir)
        env["ET_PORTABLE_DIR"] = str(portable_dir)
        env["ACTUALIZACIONES_GITHUB_API_BASE"] = self.mock_url
        env["SQL_ECHO"] = "false"

        proc = subprocess.Popen(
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
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            _esperar_health(base_url, proc)

            # Recursos servidos desde bundle
            code_html, html = _http_get(f"{base_url}/")
            self.assertEqual(code_html, 200)
            self.assertIn("EconomyTracker", html)
            code_svg, svg = _http_get(f"{base_url}/static/icon.svg")
            self.assertEqual(code_svg, 200)
            self.assertIn("<svg", svg)

            # Datos escribibles creados únicamente en portable/
            code_cta, cta = _http_post_json(
                f"{base_url}/cuentas/",
                {"nombre": "Cuenta Portable", "tipo": "Efectivo", "saldo_actual": "500.00"},
            )
            self.assertEqual(code_cta, 201, cta)
            self.assertTrue((portable_dir / "finanzas.db").is_file())
            self.assertFalse((bundle_dir / "finanzas.db").exists())

            # Actualizaciones en modo ejecutable/no-git detecta nuevo Release 1.8.0
            code_upd, upd_raw = _http_get(f"{base_url}/actualizaciones/estado?forzar=true")
            self.assertEqual(code_upd, 200, upd_raw)
            upd = json.loads(upd_raw)
            self.assertFalse(upd["es_repositorio_git"])
            self.assertEqual(upd["version_remota"], "1.9.0")
            self.assertTrue(upd["actualizacion_disponible"])
            self.assertFalse(upd["puede_actualizar_automaticamente"])
            self.assertTrue((portable_dir / "user_data").is_dir())
            self.assertFalse((bundle_dir / "user_data").exists())
        finally:
            _detener_proc(proc)

    def test_02_launcher_escritorio_instancia_unica_y_auto_apagado(self) -> None:
        desktop_dir = BASE_TMP / "desktop"
        desktop_dir.mkdir(parents=True, exist_ok=True)
        port = _puerto_libre()
        base_url = f"http://127.0.0.1:{port}"

        env = os.environ.copy()
        env.pop("DATABASE_URL", None)
        env.pop("UI_DATA_DIR", None)
        env["ET_PORTABLE_DIR"] = str(desktop_dir)
        env["ET_DESKTOP_STARTUP_GRACE_SECONDS"] = "20.0"
        env["ET_DESKTOP_CLOSE_GRACE_SECONDS"] = "1.2"
        env["SQL_ECHO"] = "false"

        proc = subprocess.Popen(
            [
                sys.executable,
                str(PROJECT_ROOT / "launcher.py"),
                "--port",
                str(port),
                "--no-browser",
            ],
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        sse_resp = None
        try:
            _esperar_health(base_url, proc)

            # Verificar estado de escritorio
            code_est, est_raw = _http_get(f"{base_url}/sistema/escritorio/estado")
            self.assertEqual(code_est, 200, est_raw)
            est = json.loads(est_raw)
            self.assertEqual(est["app"], "EconomyTracker")
            self.assertTrue(est["modo_escritorio"])
            self.assertTrue(est["auto_apagado"])

            # Abrir sesión SSE simulando ventana de app abierta
            sse_resp = request.urlopen(
                f"{base_url}/sistema/escritorio/sesion?cid=test1",
                timeout=5,
            )
            primera_linea = sse_resp.readline().decode("utf-8")
            self.assertIn("conectado", primera_linea)

            # Confirmar que sigue viva más allá del periodo de gracia de cierre
            time.sleep(1.5)
            self.assertIsNone(proc.poll())

            # Segunda invocación detecta la instancia activa y sale con código 0
            dup = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "launcher.py"),
                    "--port",
                    str(port),
                    "--no-browser",
                ],
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=8,
            )
            self.assertEqual(dup.returncode, 0, dup.stderr)

            # Cerrar ventana simulada -> SSE + POST /cerrar
            sse_resp.close()
            sse_resp = None
            code_close, close_res = _http_post_json(
                f"{base_url}/sistema/escritorio/cerrar?cid=test1"
            )
            self.assertEqual(code_close, 200, close_res)

            # Debe auto-apagarse limpiamente en menos de 5s
            rc = proc.wait(timeout=5.0)
            self.assertEqual(rc, 0)
            self.assertFalse((desktop_dir / "user_data" / ".desktop_instance.json").exists())
        finally:
            if sse_resp is not None:
                sse_resp.close()
            _detener_proc(proc)


if __name__ == "__main__":
    unittest.main()
