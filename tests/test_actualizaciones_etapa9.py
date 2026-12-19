# tests/test_actualizaciones_etapa9.py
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
from urllib import error, parse, request

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_TMP = Path("/tmp/test_et9_actualizaciones")
REMOTE_BARE = BASE_TMP / "remote.git"
SEED_REPO = BASE_TMP / "seed"
CLONE_REPO = BASE_TMP / "clone"
NO_GIT_DIR = BASE_TMP / "no_git"
TEST_DB = BASE_TMP / "et9.db"
TEST_UI_DIR = BASE_TMP / "ui_data"
TEST_UI_NO_GIT = BASE_TMP / "ui_data_nogit"
TEST_DB_NO_GIT = BASE_TMP / "et9_nogit.db"
SECRET_TOKEN = "ghp_SECRET_TEST_TOKEN_999"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _git(args: list[str], cwd: Path) -> str:
    env = os.environ.copy()
    env["GIT_AUTHOR_NAME"] = "Test Dev"
    env["GIT_AUTHOR_EMAIL"] = "test@economytracker.local"
    env["GIT_COMMITTER_NAME"] = "Test Dev"
    env["GIT_COMMITTER_EMAIL"] = "test@economytracker.local"
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return proc.stdout.strip()


def _iniciar_mock_github_api(status_code: int = 401):
    state = {"status_code": status_code}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            payload = json.dumps({"message": f"Bad credentials ({SECRET_TOKEN})"}).encode("utf-8")
            self.send_response(state["status_code"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, state, f"http://127.0.0.1:{port}"


class _UvicornApp:
    def __init__(self, extra_env: dict[str, str]):
        self.port = _puerto_libre()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.extra_env = extra_env
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        env = os.environ.copy()
        env["ET_DISABLE_SELF_RESTART"] = "1"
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
                str(self.port),
            ],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.proc.poll() is not None:
                out, err = self.proc.communicate()
                raise RuntimeError(f"Uvicorn falló:\n{out.decode()}\n{err.decode()}")
            try:
                code, _ = self.request("GET", "/health")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Timeout iniciando uvicorn.")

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

    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> tuple[int, dict | str]:
        qs = f"?{parse.urlencode(params)}" if params else ""
        url = f"{self.base_url}{path}{qs}"
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                if not raw:
                    return resp.status, {}
                ctype = resp.headers.get("content-type", "")
                return resp.status, json.loads(raw) if "application/json" in ctype else raw
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return exc.code, raw


class ActualizacionesEtapa9TestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if BASE_TMP.exists():
            shutil.rmtree(BASE_TMP)
        for d in (BASE_TMP, REMOTE_BARE, SEED_REPO, NO_GIT_DIR, TEST_UI_DIR, TEST_UI_NO_GIT):
            d.mkdir(parents=True, exist_ok=True)

        # Crear remoto bare y commit inicial en main
        _git(["init", "--bare", "-b", "main"], REMOTE_BARE)
        _git(["init", "-b", "main"], SEED_REPO)
        (SEED_REPO / "version.py").write_text('APP_VERSION = "1.5.0"\n', encoding="utf-8")
        (SEED_REPO / "README.md").write_text("Versión inicial\n", encoding="utf-8")
        _git(["add", "."], SEED_REPO)
        _git(["commit", "-m", "Commit inicial"], SEED_REPO)
        _git(["remote", "add", "origin", str(REMOTE_BARE)], SEED_REPO)
        _git(["push", "-u", "origin", "main"], SEED_REPO)

        # Clonar hacia CLONE_REPO (simula servidor desplegado)
        subprocess.run(
            ["git", "clone", "-b", "main", str(REMOTE_BARE), str(CLONE_REPO)],
            capture_output=True,
            text=True,
            check=True,
        )

        cls.mock_server, cls.mock_state, cls.mock_url = _iniciar_mock_github_api(401)
        cls.app = _UvicornApp(
            {
                "DATABASE_URL": f"sqlite:///{TEST_DB}",
                "UI_DATA_DIR": str(TEST_UI_DIR),
                "ACTUALIZACIONES_REPO_DIR": str(CLONE_REPO),
                "ACTUALIZACIONES_GIT_REMOTE_URL": str(REMOTE_BARE),
                "GITHUB_TOKEN": SECRET_TOKEN,
            }
        )
        cls.app.start()

        cls.app_nogit = _UvicornApp(
            {
                "DATABASE_URL": f"sqlite:///{TEST_DB_NO_GIT}",
                "UI_DATA_DIR": str(TEST_UI_NO_GIT),
                "ACTUALIZACIONES_REPO_DIR": str(NO_GIT_DIR),
                "ACTUALIZACIONES_GITHUB_API_BASE": cls.mock_url,
                "GITHUB_TOKEN": SECRET_TOKEN,
            }
        )
        cls.app_nogit.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.stop()
        cls.app_nogit.stop()
        cls.mock_server.shutdown()
        cls.mock_server.server_close()
        if BASE_TMP.exists():
            shutil.rmtree(BASE_TMP)

    def test_01_al_dia_y_deteccion_de_nuevos_commits(self) -> None:
        # 1. Inicialmente al día
        code, est = self.app.request("GET", "/actualizaciones/estado", params={"forzar": "true"})
        self.assertEqual(code, 200, est)
        self.assertEqual(est["estado"], "actualizado")
        self.assertFalse(est["actualizacion_disponible"])
        self.assertFalse(est["aviso_activo"])
        self.assertTrue(est["token_github_configurado"])
        self.assertNotIn(SECRET_TOKEN, json.dumps(est))

        # 2. Empujar 2 commits nuevos al remoto bare (subiendo version.py a 1.6.0)
        (SEED_REPO / "feature.txt").write_text("Nueva funcionalidad\n", encoding="utf-8")
        _git(["add", "feature.txt"], SEED_REPO)
        _git(["commit", "-m", "Agrega nueva funcionalidad"], SEED_REPO)

        (SEED_REPO / "version.py").write_text('APP_VERSION = "1.6.0"\n', encoding="utf-8")
        _git(["add", "version.py"], SEED_REPO)
        _git(["commit", "-m", "Publica versión 1.6.0"], SEED_REPO)
        _git(["push", "origin", "main"], SEED_REPO)

        code, est2 = self.app.request("GET", "/actualizaciones/estado", params={"forzar": "true"})
        self.assertEqual(code, 200, est2)
        self.assertEqual(est2["estado"], "actualizacion_disponible")
        self.assertTrue(est2["actualizacion_disponible"])
        self.assertTrue(est2["aviso_activo"])
        self.assertEqual(est2["commits_pendientes"], 2)
        self.assertEqual(est2["version_remota"], "1.6.0")
        self.assertEqual(len(est2["historial_pendiente"]), 2)
        self.assertTrue(est2["puede_actualizar_automaticamente"])

        # 3. Omitir esa versión apaga aviso_activo sin obligar a actualizar
        sha_omitir = est2["commit_remoto"]
        code, cfg_om = self.app.request(
            "PATCH",
            "/actualizaciones/configuracion",
            {"commit_omitido": sha_omitir},
        )
        self.assertEqual(code, 200, cfg_om)
        code, est_om = self.app.request("GET", "/actualizaciones/estado")
        self.assertEqual(code, 200)
        self.assertTrue(est_om["actualizacion_disponible"])
        self.assertFalse(est_om["aviso_activo"])

        # 4. Un tercer commit nuevo vuelve a encender aviso_activo
        (SEED_REPO / "extra.txt").write_text("Fix extra\n", encoding="utf-8")
        _git(["add", "extra.txt"], SEED_REPO)
        _git(["commit", "-m", "Fix menor post 1.6.0"], SEED_REPO)
        _git(["push", "origin", "main"], SEED_REPO)

        code, est3 = self.app.request("GET", "/actualizaciones/estado", params={"forzar": "true"})
        self.assertEqual(code, 200)
        self.assertEqual(est3["commits_pendientes"], 3)
        self.assertTrue(est3["aviso_activo"])

    def test_02_validacion_seguridad_y_url_completa(self) -> None:
        # 1. URL completa de GitHub extrae owner/repo
        code, cfg = self.app.request(
            "PATCH",
            "/actualizaciones/configuracion",
            {
                "repo": "https://github.com/santiquir/Economy-Tracker/tree/feat/antigravity-setup",
                "rama": "feat/antigravity-setup",
            },
        )
        self.assertEqual(code, 200, cfg)
        self.assertEqual(cfg["repo"], "santiquir/Economy-Tracker")
        self.assertEqual(cfg["rama"], "feat/antigravity-setup")

        # Restaurar rama por defecto 'main' para que test_03 actualice desde el remoto bare
        code, cfg_main = self.app.request(
            "PATCH",
            "/actualizaciones/configuracion",
            {"rama": "main"},
        )
        self.assertEqual(code, 200, cfg_main)
        self.assertEqual(cfg_main["rama"], "main")

        # 2. Rechazar 422 ante inputs maliciosos (inyección de flags, hosts externos, traversal)
        for bad in (
            {"repo": "https://evil.com/owner/repo"},
            {"repo": "owner/../evil"},
            {"rama": "--upload-pack=evil"},
            {"rama": "main..other"},
            {"rama": "refs/heads/bad.lock"},
            {"rama": "rama con espacios"},
            {"intervalo_minutos": 1},
            {"commit_omitido": "no-es-sha"},
            {"extra_campo": 1},
            {},
        ):
            code, _ = self.app.request("PATCH", "/actualizaciones/configuracion", bad)
            self.assertEqual(code, 422, bad)

    def test_03_proteccion_arbol_sucio_y_actualizacion_con_backup(self) -> None:
        # 1. Crear una cuenta para verificar que pre_update_*.json respalda datos reales
        code, cta = self.app.request(
            "POST",
            "/cuentas/",
            {"nombre": "Cuenta Pre-Update", "tipo": "Banco", "saldo_actual": "1234.56"},
        )
        self.assertEqual(code, 201, cta)

        # 2. Modificar archivo trackeado en CLONE_REPO -> debe devolver HTTP 409 sin stash
        (CLONE_REPO / "README.md").write_text("Cambio local en servidor\n", encoding="utf-8")
        code, err_sucio = self.app.request(
            "POST",
            "/actualizaciones/aplicar",
            {"guardar_cambios_locales_en_stash": False, "reiniciar_servidor": False},
        )
        self.assertEqual(code, 409, err_sucio)
        self.assertEqual(err_sucio["detail"]["codigo"], "CAMBIOS_LOCALES_DETECTADOS")

        # 3. Aplicar con guardar_cambios_locales_en_stash=True
        code, upd = self.app.request(
            "POST",
            "/actualizaciones/aplicar",
            {"guardar_cambios_locales_en_stash": True, "reiniciar_servidor": False},
        )
        self.assertEqual(code, 200, upd)
        self.assertTrue(upd["actualizado"])
        self.assertTrue(upd["stash_creado"])
        self.assertEqual(upd["version_nueva"], "1.6.0")
        self.assertEqual(upd["commits_aplicados"], 3)
        self.assertTrue(upd["respaldo_previo_archivo"].startswith("pre_update_"))
        self.assertFalse(upd["reinicio_programado"])

        # Verificar que el backup pre_update existe en disco
        backup_path = TEST_UI_DIR / "backups" / upd["respaldo_previo_archivo"]
        self.assertTrue(backup_path.is_file())

        # Verificar que ahora está al día
        code, est_post = self.app.request("GET", "/actualizaciones/estado")
        self.assertEqual(code, 200)
        self.assertEqual(est_post["estado"], "actualizado")
        self.assertEqual(est_post["commits_pendientes"], 0)
        self.assertFalse(est_post["aviso_activo"])

    def test_04_privado_sin_permisos_y_cero_fuga_token(self) -> None:
        code, est = self.app_nogit.request(
            "GET", "/actualizaciones/estado", params={"forzar": "true"}
        )
        self.assertEqual(code, 200, est)
        self.assertEqual(est["estado"], "requiere_autenticacion")
        self.assertTrue(est["token_github_configurado"])
        self.assertFalse(est["puede_actualizar_automaticamente"])
        self.assertNotIn(SECRET_TOKEN, json.dumps(est))

        for archivo in TEST_UI_NO_GIT.glob("*.json"):
            self.assertNotIn(SECRET_TOKEN, archivo.read_text(encoding="utf-8"))

        # Verificar que el frontend sirve banner y controles nuevos
        code, html = self.app.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn('id="update-notice-banner"', html)


if __name__ == "__main__":
    unittest.main()
