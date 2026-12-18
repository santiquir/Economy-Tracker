# tests/test_migraciones_respaldo_etapa6.py
from decimal import Decimal
import hashlib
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

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text

import models
from services.migraciones import (
    REVISION_ACTUAL,
    REVISION_INICIAL,
    ejecutar_migraciones,
    obtener_revision_actual,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_PATH = "/tmp/test_economy_etapa6_http.db"
TEST_UI_DIR = "/tmp/test_ui_data_etapa6_http"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _checksum_datos_dict(datos: dict) -> str:
    serializado = json.dumps(
        datos,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serializado).hexdigest()


class MigracionesAlembicEtapa6TestCase(unittest.TestCase):
    def test_01_alembic_base_nueva_y_paridad_metadata(self) -> None:
        db_path = "/tmp/test_economy_etapa6_migr_nueva.db"
        if os.path.exists(db_path):
            os.remove(db_path)

        engine = create_engine(f"sqlite:///{db_path}")
        try:
            rev = ejecutar_migraciones(engine)
            self.assertEqual(rev, REVISION_ACTUAL)
            self.assertEqual(obtener_revision_actual(engine), REVISION_ACTUAL)

            # Idempotencia al ejecutar nuevamente + existencia de sqlite_stat1 no debe interferir
            with engine.begin() as conn:
                conn.execute(text("ANALYZE"))
            rev2 = ejecutar_migraciones(engine)
            self.assertEqual(rev2, REVISION_ACTUAL)

            with engine.connect() as conn:
                mc = MigrationContext.configure(conn)
                diffs = compare_metadata(mc, models.Base.metadata)
            self.assertEqual(diffs, [], f"Diferencias detectadas vs models.py: {diffs}")
        finally:
            engine.dispose()
            if os.path.exists(db_path):
                os.remove(db_path)

    def test_02b_alembic_version_vacia_y_cli(self) -> None:
        db_vacia_ver = "/tmp/test_economy_etapa6_ver_vacia.db"
        db_cli = "/tmp/test_economy_etapa6_cli.db"
        for p in (db_vacia_ver, db_cli):
            if os.path.exists(p):
                os.remove(p)

        # 1. alembic_version creada pero sin filas + tablas legacy existentes -> debe hacer stamp
        eng = create_engine(f"sqlite:///{db_vacia_ver}")
        try:
            models.Base.metadata.create_all(bind=eng)
            with eng.begin() as conn:
                conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            rev = ejecutar_migraciones(eng)
            self.assertEqual(rev, REVISION_ACTUAL)
        finally:
            eng.dispose()
            if os.path.exists(db_vacia_ver):
                os.remove(db_vacia_ver)

        # 2. CLI oficial de Alembic: upgrade head -> current -> downgrade base -> upgrade head
        env_cli = os.environ.copy()
        env_cli["DATABASE_URL"] = f"sqlite:///{db_cli}"
        try:
            alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
            for args in (["upgrade", "head"], ["current"], ["downgrade", "base"], ["upgrade", "head"]):
                proc = subprocess.run(
                    [alembic_bin, *args],
                    cwd=PROJECT_ROOT,
                    env=env_cli,
                    capture_output=True,
                    text=True,
                    check=True,
                )
            self.assertIn(REVISION_ACTUAL, proc.stdout + proc.stderr)
        finally:
            if os.path.exists(db_cli):
                os.remove(db_cli)

    def test_02_alembic_adopcion_base_legacy_sin_perder_datos(self) -> None:
        db_legacy = "/tmp/test_economy_etapa6_migr_legacy.db"
        db_corrupta = "/tmp/test_economy_etapa6_migr_parcial.db"
        for p in (db_legacy, db_corrupta):
            if os.path.exists(p):
                os.remove(p)

        # 1. Crear BD legacy v1 real (6 tablas de 0001_esquema_inicial sin alembic_version) e insertar datos
        env_v1 = os.environ.copy()
        env_v1["DATABASE_URL"] = f"sqlite:///{db_legacy}"
        alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
        subprocess.run(
            [alembic_bin, "upgrade", REVISION_INICIAL],
            cwd=PROJECT_ROOT,
            env=env_v1,
            capture_output=True,
            text=True,
            check=True,
        )
        eng_legacy = create_engine(f"sqlite:///{db_legacy}")
        try:
            with eng_legacy.begin() as conn:
                conn.execute(text("DROP TABLE alembic_version"))
                conn.execute(
                    text(
                        "INSERT INTO cuentas (id, nombre, tipo, saldo_actual) "
                        "VALUES (1, 'Banco Nación', 'Banco', 5000.00)"
                    )
                )
                conn.execute(
                    text("INSERT INTO categorias (id, nombre) VALUES (1, 'Sueldo')")
                )
                conn.execute(
                    text(
                        "INSERT INTO transacciones (id, fecha, monto, motivo, tipo, cuenta_id, categoria_id) "
                        "VALUES (1, '2026-12-01T10:00:00+00:00', 5000.00, 'Haberes', 'INGRESO', 1, 1)"
                    )
                )

            self.assertIsNone(obtener_revision_actual(eng_legacy))

            rev = ejecutar_migraciones(eng_legacy)
            self.assertEqual(rev, REVISION_ACTUAL)
            self.assertEqual(obtener_revision_actual(eng_legacy), REVISION_ACTUAL)

            with eng_legacy.connect() as conn:
                saldo = conn.execute(
                    text("SELECT saldo_actual FROM cuentas WHERE id = 1")
                ).scalar_one()
                motivo = conn.execute(
                    text("SELECT motivo FROM transacciones WHERE id = 1")
                ).scalar_one()
                mc = MigrationContext.configure(conn)
                diffs = compare_metadata(mc, models.Base.metadata)

            self.assertEqual(Decimal(str(saldo)), Decimal("5000.00"))
            self.assertEqual(motivo, "Haberes")
            self.assertEqual(diffs, [])
        finally:
            eng_legacy.dispose()
            if os.path.exists(db_legacy):
                os.remove(db_legacy)

        # 2. Verificar que un esquema parcial corrupto falle explícitamente sin hacer stamp
        eng_parcial = create_engine(f"sqlite:///{db_corrupta}")
        try:
            with eng_parcial.begin() as conn:
                conn.execute(
                    text("CREATE TABLE cuentas (id INTEGER PRIMARY KEY, nombre TEXT)")
                )
            with self.assertRaises(RuntimeError):
                ejecutar_migraciones(eng_parcial)
        finally:
            eng_parcial.dispose()
            if os.path.exists(db_corrupta):
                os.remove(db_corrupta)


class RespaldoCuentaEtapa6TestCase(unittest.TestCase):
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
        env["IA_API_KEY"] = "SECRET_KEY_TEST_999"
        env["IA_HABILITADA"] = "true"
        env["IA_PROVEEDOR"] = "gemini"
        env["IA_MODELO"] = "gemini-3.5-flash-lite"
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
                code, _ = cls._request("GET", "/health")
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
        cls, method: str, path: str, payload: dict | bytes | None = None
    ) -> tuple[int, dict | str]:
        url = f"{cls.base_url}{path}"
        data = None
        headers = {}
        if isinstance(payload, bytes):
            data = payload
            headers["Content-Type"] = "application/json"
        elif payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return exc.code, raw

    def test_03_exportar_checkboxes_y_cero_fuga_secretos(self) -> None:
        # 1. Poblar cuenta, categoría, movimiento, transferencia, presupuesto, IA y UI
        code, cta1 = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Caja Fuerte", "tipo": "Efectivo", "saldo_actual": "1000.00"},
        )
        self.assertEqual(code, 201, cta1)
        code, cta2 = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Banco Principal", "tipo": "Banco", "saldo_actual": "2500.50"},
        )
        self.assertEqual(code, 201, cta2)
        code, cat = self._request("POST", "/categorias/", {"nombre": "Comida"})
        self.assertEqual(code, 201, cat)
        code, tx = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "200.25",
                "motivo": "Almuerzo",
                "tipo": "EGRESO",
                "cuenta_id": cta1["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-05T14:00:00Z",
            },
        )
        self.assertEqual(code, 201, tx)
        code, tr = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "300.00",
                "motivo": "Fondeo",
                "cuenta_origen_id": cta2["id"],
                "cuenta_destino_id": cta1["id"],
                "fecha": "2026-12-06T12:00:00Z",
            },
        )
        self.assertEqual(code, 201, tr)
        code, pres = self._request(
            "POST",
            "/presupuestos/",
            {
                "mes_anio": "2026-12",
                "monto_limite": "5000.00",
                "categoria_id": cat["id"],
            },
        )
        self.assertEqual(code, 201, pres)
        code, cfg = self._request(
            "PATCH",
            "/ia/configuracion",
            {
                "activa": True,
                "contexto_financiero": "Quiero ahorrar 25% mensual.",
            },
        )
        self.assertEqual(code, 200, cfg)
        code, prefs = self._request(
            "PATCH",
            "/preferencias/",
            {
                "marca": {"titulo": "MiTracker"},
                "utilidades": {"cuenta_predeterminada_id": cta1["id"]},
            },
        )
        self.assertEqual(code, 200, prefs)

        # 2. Probar las 4 combinaciones de checkboxes y cero fuga de IA_API_KEY
        combos = [
            (True, True),
            (True, False),
            (False, True),
            (False, False),
        ]
        for inc_prefs, inc_ia in combos:
            code, exp = self._request(
                "GET",
                f"/respaldo/exportar?incluir_preferencias_ui={str(inc_prefs).lower()}&incluir_configuracion_ia={str(inc_ia).lower()}",
            )
            self.assertEqual(code, 200, exp)
            raw_str = json.dumps(exp)
            self.assertNotIn("SECRET_KEY_TEST_999", raw_str)
            self.assertNotIn("api_key", raw_str.lower())

            meta = exp["metadata"]
            datos = exp["datos"]
            self.assertEqual(meta["formato"], "economytracker-backup")
            self.assertEqual(meta["alembic_revision"], REVISION_ACTUAL)
            self.assertEqual(meta["incluye_preferencias_ui"], inc_prefs)
            self.assertEqual(meta["incluye_configuracion_ia"], inc_ia)
            self.assertEqual(meta["checksum_sha256"], _checksum_datos_dict(datos))
            self.assertEqual(meta["conteo"]["cuentas"], 2)
            self.assertEqual(meta["conteo"]["categorias"], 1)
            self.assertEqual(meta["conteo"]["transacciones"], 1)
            self.assertEqual(meta["conteo"]["transferencias"], 1)
            self.assertEqual(meta["conteo"]["presupuestos"], 1)

            if inc_prefs:
                self.assertIsNotNone(datos["preferencias_ui"])
                self.assertEqual(datos["preferencias_ui"]["marca"]["titulo"], "MiTracker")
            else:
                self.assertIsNone(datos["preferencias_ui"])

            if inc_ia:
                self.assertIsNotNone(datos["configuracion_ia"])
                self.assertEqual(
                    datos["configuracion_ia"]["contexto_financiero"],
                    "Quiero ahorrar 25% mensual.",
                )
            else:
                self.assertIsNone(datos["configuracion_ia"])

    def test_04_validar_importar_atomicidad_checksum_y_autobackup(self) -> None:
        # 1. Tomar snapshot base actual (estado de test_03)
        code, snapshot_base = self._request(
            "GET",
            "/respaldo/exportar?incluir_preferencias_ui=true&incluir_configuracion_ia=true",
        )
        self.assertEqual(code, 200)

        # Verificar validación limpia en POST /respaldo/validar
        code, val_res = self._request("POST", "/respaldo/validar", snapshot_base)
        self.assertEqual(code, 200, val_res)
        self.assertTrue(val_res["valido"])
        self.assertTrue(val_res["checksum_verificado"])
        # Caja Fuerte: 1000 - 200.25 + 300 = 1099.75 | Banco Principal: 2500.50 - 300 = 2200.50 -> Total = 3300.25
        self.assertEqual(Decimal(str(val_res["patrimonio_total_respaldo"])), Decimal("3300.25"))

        # 2. Mutar el estado actual (crear nueva cuenta y cambiar marca UI)
        code, cta_extra = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Cuenta Temporal Mutada", "tipo": "Otro", "saldo_actual": "9999.00"},
        )
        self.assertEqual(code, 201, cta_extra)
        code, _ = self._request(
            "PATCH",
            "/preferencias/",
            {
                "marca": {"titulo": "Titulo Cambiado"},
                "utilidades": {"cuenta_predeterminada_id": cta_extra["id"]},
            },
        )
        self.assertEqual(code, 200)

        # 3. Probar rechazos seguros antes de importar (ninguno debe alterar datos actuales)
        # 3a. Checksum alterado (cambiar 1 centavo en saldo sin recalcular checksum)
        bad_checksum = json.loads(json.dumps(snapshot_base))
        bad_checksum["datos"]["cuentas"][0]["saldo_actual"] = "1099.76"
        code, _ = self._request("POST", "/respaldo/validar", bad_checksum)
        self.assertEqual(code, 400)
        code, _ = self._request("POST", "/respaldo/importar", {"respaldo": bad_checksum})
        self.assertEqual(code, 400)

        # 3b. FK inexistente (cuenta_id 999 en transacción, con checksum recalculado)
        bad_fk = json.loads(json.dumps(snapshot_base))
        bad_fk["datos"]["transacciones"][0]["cuenta_id"] = 999
        bad_fk["metadata"]["checksum_sha256"] = _checksum_datos_dict(bad_fk["datos"])
        code, _ = self._request("POST", "/respaldo/importar", {"respaldo": bad_fk})
        self.assertEqual(code, 400)

        # 3c. Nombres de cuentas duplicados
        bad_dup = json.loads(json.dumps(snapshot_base))
        bad_dup["datos"]["cuentas"][1]["nombre"] = bad_dup["datos"]["cuentas"][0]["nombre"]
        bad_dup["metadata"]["checksum_sha256"] = _checksum_datos_dict(bad_dup["datos"])
        code, _ = self._request("POST", "/respaldo/importar", {"respaldo": bad_dup})
        self.assertEqual(code, 400)

        # 3d. Payload > 10 MiB (por Content-Length y por streaming en chunks) -> HTTP 413
        parsed_url = parse.urlparse(self.base_url)

        # 3d-1: Rechazo inmediato por cabecera Content-Length > 10 MiB sin leer el body completo
        conn = http.client.HTTPConnection(parsed_url.hostname, parsed_url.port, timeout=10)
        try:
            conn.putrequest("POST", "/respaldo/validar")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(10 * 1024 * 1024 + 32))
            conn.endheaders()
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 413)
        finally:
            conn.close()

        # 3d-2: Rechazo en streaming chunked (sin Content-Length previo) al cruzar 10 MiB
        conn2 = http.client.HTTPConnection(parsed_url.hostname, parsed_url.port, timeout=10)
        try:
            conn2.putrequest("POST", "/respaldo/validar")
            conn2.putheader("Content-Type", "application/json")
            conn2.putheader("Transfer-Encoding", "chunked")
            conn2.endheaders()
            bloque = b" " * (1024 * 1024)
            chunk_bytes = f"{len(bloque):x}\r\n".encode("ascii") + bloque + b"\r\n"
            for _ in range(11):
                try:
                    conn2.send(chunk_bytes)
                except (BrokenPipeError, ConnectionResetError):
                    break
            else:
                try:
                    conn2.send(b"0\r\n\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass
            resp2 = conn2.getresponse()
            resp2.read()
            self.assertEqual(resp2.status, 413)
        finally:
            conn2.close()

        # 3e. Payloads malformados y fuera de rango (id > MAX_SQLITE_ID)
        for bad_raw, expected_code in (
            (b"", 400),
            (b"[]", 400),
            (b"{no-json", 400),
        ):
            code, _ = self._request("POST", "/respaldo/validar", bad_raw)
            self.assertEqual(code, expected_code)

        bad_id = json.loads(json.dumps(snapshot_base))
        bad_id["datos"]["cuentas"][0]["id"] = 2**63 + 5
        code, _ = self._request("POST", "/respaldo/validar", bad_id)
        self.assertEqual(code, 422)

        # Verificar que tras todos los rechazos la cuenta extra sigue intacta
        code, cuentas_actuales = self._request("GET", "/cuentas/")
        self.assertEqual(code, 200)
        self.assertEqual(len(cuentas_actuales), 3)

        # 4. Importar snapshot válido restaurando todo y saneando cuenta_predeterminada_id al importar sin prefs
        code, imp_res = self._request(
            "POST",
            "/respaldo/importar",
            {
                "respaldo": snapshot_base,
                "aplicar_preferencias_ui": False,
                "aplicar_configuracion_ia": True,
            },
        )
        self.assertEqual(code, 200, imp_res)
        self.assertTrue(imp_res["restaurado"])
        self.assertFalse(imp_res["preferencias_ui_aplicadas"])
        self.assertTrue(imp_res["configuracion_ia_aplicada"])
        self.assertTrue(imp_res["respaldo_previo_archivo"].startswith("pre_import_"))

        # Verificar que cuenta_predeterminada_id huérfana se limpió a None (sin borrar el título cambiado)
        code, prefs_post = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        self.assertEqual(prefs_post["marca"]["titulo"], "Titulo Cambiado")
        self.assertIsNone(prefs_post["utilidades"]["cuenta_predeterminada_id"])

        # Verificar que los saldos y cuentas volvieron exactamente al snapshot base
        code, cuentas_rest = self._request("GET", "/cuentas/")
        self.assertEqual(code, 200)
        self.assertEqual(len(cuentas_rest), 2)
        self.assertEqual(Decimal(str(cuentas_rest[0]["saldo_actual"])), Decimal("1099.75"))
        self.assertEqual(Decimal(str(cuentas_rest[1]["saldo_actual"])), Decimal("2200.50"))

        # Verificar que un respaldo v1 legacy (calculado antes de añadir preferencias_ui.dashboard) sigue validando e importando
        legacy_snapshot = json.loads(json.dumps(snapshot_base))
        legacy_snapshot["datos"]["preferencias_ui"].pop("dashboard", None)
        legacy_snapshot["metadata"]["checksum_sha256"] = _checksum_datos_dict(
            legacy_snapshot["datos"]
        )
        code, val_legacy = self._request("POST", "/respaldo/validar", legacy_snapshot)
        self.assertEqual(code, 200, val_legacy)
        self.assertTrue(val_legacy["valido"])

        code, imp_legacy = self._request(
            "POST",
            "/respaldo/importar",
            {
                "respaldo": legacy_snapshot,
                "aplicar_preferencias_ui": True,
                "aplicar_configuracion_ia": True,
            },
        )
        self.assertEqual(code, 200, imp_legacy)
        self.assertTrue(imp_legacy["restaurado"])

        # 5. Probar rotación de auto-backups (máximo 5 archivos pre_import_*.json)
        for _ in range(6):
            code, _ = self._request(
                "POST",
                "/respaldo/importar",
                {
                    "respaldo": snapshot_base,
                    "aplicar_preferencias_ui": True,
                    "aplicar_configuracion_ia": True,
                },
            )
            self.assertEqual(code, 200)

        backup_dir = os.path.join(TEST_UI_DIR, "backups")
        archivos_backup = [
            f for f in os.listdir(backup_dir) if f.startswith("pre_import_") and f.endswith(".json")
        ]
        self.assertEqual(len(archivos_backup), 5)

        code, prefs_final = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        self.assertEqual(prefs_final["marca"]["titulo"], "MiTracker")

        # 6. Importar respaldo vacío, sanear logo interno inexistente y crear cuenta nueva sin choque de IDs
        empty_data = {
            "cuentas": [],
            "categorias": [],
            "transacciones": [],
            "transferencias": [],
            "presupuestos": [],
            "configuracion_ia": None,
            "preferencias_ui": {
                **prefs_final,
                "marca": {
                    **prefs_final["marca"],
                    "logo_tipo": "imagen",
                    "logo_imagen_url": "/preferencias/media/logo.png?v=999",
                },
                "utilidades": {
                    **prefs_final["utilidades"],
                    "cuenta_predeterminada_id": 1,
                    "categoria_predeterminada_id": 1,
                },
            },
        }
        empty_backup = {
            "metadata": {
                "formato": "economytracker-backup",
                "version_esquema": 1,
                "alembic_revision": REVISION_INICIAL,
                "exportado_en": "2026-12-14T00:00:00Z",
                "incluye_configuracion_ia": False,
                "incluye_preferencias_ui": True,
                "checksum_sha256": _checksum_datos_dict(empty_data),
                "conteo": {
                    "cuentas": 0,
                    "categorias": 0,
                    "transacciones": 0,
                    "transferencias": 0,
                    "presupuestos": 0,
                },
            },
            "datos": empty_data,
        }
        code, imp_empty = self._request(
            "POST",
            "/respaldo/importar",
            {
                "respaldo": empty_backup,
                "aplicar_preferencias_ui": True,
                "aplicar_configuracion_ia": False,
            },
        )
        self.assertEqual(code, 200, imp_empty)
        self.assertFalse(imp_empty["configuracion_ia_aplicada"])
        self.assertTrue(imp_empty["preferencias_ui_aplicadas"])

        code, prefs_saneadas = self._request("GET", "/preferencias/")
        self.assertEqual(code, 200)
        self.assertEqual(prefs_saneadas["marca"]["logo_tipo"], "icono")
        self.assertIsNone(prefs_saneadas["marca"]["logo_imagen_url"])
        self.assertIsNone(prefs_saneadas["utilidades"]["cuenta_predeterminada_id"])
        self.assertIsNone(prefs_saneadas["utilidades"]["categoria_predeterminada_id"])

        code, nueva_cta = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Post Vacío", "tipo": "Efectivo", "saldo_actual": "10.00"},
        )
        self.assertEqual(code, 201, nueva_cta)


if __name__ == "__main__":
    unittest.main()
