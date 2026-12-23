# tests/test_cuentas_multimoneda_etapa12.py
from decimal import Decimal
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from urllib import error, request

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import models  # noqa: E402
from services.migraciones import (  # noqa: E402
    REVISION_0002,
    REVISION_ACTUAL,
    _crear_engine_migracion_sqlite,
    ejecutar_migraciones,
)

TEST_DB_PATH = "/tmp/test_economy_etapa12.db"
TEST_UI_DIR = "/tmp/test_ui_data_etapa12"
TEST_DB_MIGR_V2 = "/tmp/test_economy_etapa12_migr_v2.db"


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


class _MockDolarApiState:
    caido: bool = True
    dolares: list[dict] = [
        {
            "moneda": "USD",
            "casa": "oficial",
            "nombre": "Oficial",
            "compra": 1000.0,
            "venta": 1050.0,
            "fechaActualizacion": "2026-12-23T12:00:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "blue",
            "nombre": "Blue",
            "compra": 1240.0,
            "venta": 1260.0,
            "fechaActualizacion": "2026-12-23T12:05:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "tarjeta",
            "nombre": "Tarjeta",
            "compra": None,
            "venta": 1680.0,
            "fechaActualizacion": "2026-12-23T12:00:00.000Z",
        },
    ]
    cotizaciones: list[dict] = [
        {
            "moneda": "USD",
            "casa": "oficial",
            "nombre": "Dólar",
            "compra": 1000.0,
            "venta": 1050.0,
            "fechaActualizacion": "2026-12-23T12:00:00.000Z",
        },
        {
            "moneda": "EUR",
            "casa": "oficial",
            "nombre": "Euro",
            "compra": 1090.0,
            "venta": 1140.0,
            "fechaActualizacion": "2026-12-23T12:00:00.000Z",
        },
    ]


class _MockDolarApiHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        if _MockDolarApiState.caido:
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b'{"error": "offline"}')
            return
        if self.path == "/v1/dolares":
            body = json.dumps(_MockDolarApiState.dolares).encode("utf-8")
        elif self.path == "/v1/cotizaciones":
            body = json.dumps(_MockDolarApiState.cotizaciones).encode("utf-8")
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class CuentasMultimonedaEtapa12TestCase(unittest.TestCase):
    proc: subprocess.Popen | None = None
    mock_server: ThreadingHTTPServer | None = None
    base_url: str = ""
    mock_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm", TEST_DB_MIGR_V2):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

        _MockDolarApiState.caido = True
        mock_port = _puerto_libre()
        cls.mock_server = ThreadingHTTPServer(("127.0.0.1", mock_port), _MockDolarApiHandler)
        threading.Thread(target=cls.mock_server.serve_forever, daemon=True).start()
        cls.mock_url = f"http://127.0.0.1:{mock_port}"

        port = _puerto_libre()
        cls.base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
        env["UI_DATA_DIR"] = TEST_UI_DIR
        env["DOLARAPI_URL_BASE"] = cls.mock_url
        env["DOLARAPI_TIMEOUT_SEGUNDOS"] = "2"
        env["DOLARAPI_CACHE_TTL_SEGUNDOS"] = "300"
        env["IA_HABILITADA"] = "false"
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
                out, err = cls.proc.communicate()
                raise RuntimeError(
                    f"El servidor falló al iniciar:\n{out.decode()}\n{err.decode()}"
                )
            try:
                code, _ = cls._request("GET", "/health")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Timeout esperando /health")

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
        if cls.mock_server is not None:
            cls.mock_server.shutdown()
            cls.mock_server.server_close()
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm", TEST_DB_MIGR_V2):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

    @classmethod
    def _request(cls, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | list]:
        url = f"{cls.base_url}{path}"
        data = None
        headers = {}
        if payload is not None:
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
                return exc.code, {"detail": raw}

    def test_01_offline_sin_cache_no_rompe(self) -> None:
        _MockDolarApiState.caido = True
        code, banco = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Banco ARS", "tipo": "Banco", "saldo_actual": "100000.00"},
        )
        self.assertEqual(code, 201, banco)
        self.assertEqual(banco["moneda"], "ARS")
        self.assertTrue(banco["incluir_en_patrimonio"])
        self.assertEqual(banco["origen_cotizacion"], "nativa")

        code, steam = self._request(
            "POST",
            "/cuentas/",
            {
                "nombre": "Steam",
                "tipo": "Plataforma / Juegos",
                "moneda": "USD",
                "referencia_cotizacion": "tarjeta",
                "saldo_actual": "5.00",
                "incluir_en_patrimonio": False,
            },
        )
        self.assertEqual(code, 201, steam)
        self.assertEqual(steam["moneda"], "USD")
        self.assertEqual(steam["referencia_cotizacion"], "tarjeta")
        self.assertFalse(steam["incluir_en_patrimonio"])
        self.assertEqual(steam["origen_cotizacion"], "sin_datos")
        self.assertIsNone(steam["saldo_equivalente_ars"])

        code, pat = self._request("GET", "/reportes/patrimonio")
        self.assertEqual(code, 200, pat)
        self.assertEqual(Decimal(str(pat["patrimonio_total"])), Decimal("100000.00"))
        self.assertEqual(pat["cantidad_cuentas"], 2)
        self.assertEqual(pat["cantidad_cuentas_incluidas"], 1)
        self.assertEqual(pat["cantidad_cuentas_excluidas"], 1)
        self.assertFalse(pat["cotizacion_pendiente"])

    def test_02_steam_excluida_y_conversion_tarjeta_ars(self) -> None:
        _MockDolarApiState.caido = False
        code, pat = self._request("GET", "/reportes/patrimonio?forzar_cotizacion=true")
        self.assertEqual(code, 200, pat)
        self.assertEqual(Decimal(str(pat["patrimonio_total"])), Decimal("100000.00"))
        self.assertEqual(Decimal(str(pat["total_excluido_ars"])), Decimal("8400.00"))

        steam_item = next(c for c in pat["cuentas"] if c["nombre"] == "Steam")
        self.assertEqual(Decimal(str(steam_item["saldo_actual"])), Decimal("5.00"))
        self.assertEqual(Decimal(str(steam_item["tasa_ars"])), Decimal("1680.00"))
        self.assertEqual(Decimal(str(steam_item["saldo_equivalente_ars"])), Decimal("8400.00"))
        self.assertEqual(Decimal(str(steam_item["porcentaje_total"])), Decimal("0.00"))

        # Crear categoría, presupuesto y ahorrar TODO el ARS (100000)
        code, cat = self._request("POST", "/categorias/", {"nombre": "Juegos"})
        self.assertEqual(code, 201, cat)
        code, pres = self._request(
            "POST",
            "/presupuestos/",
            {"mes_anio": "2026-12", "monto_limite": "5000.00", "categoria_id": cat["id"]},
        )
        self.assertEqual(code, 201, pres)
        code, ahorro = self._request(
            "POST",
            "/ahorros/",
            {"nombre": "Fondo Total", "deposito_inicial": "100000.00"},
        )
        self.assertEqual(code, 201, ahorro)

        # Gastar 2.50 USD en Steam NO dispara 409 de ahorros ni afecta flujo/presupuesto ARS
        code, tx_steam = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "2.50",
                "motivo": "Juego indie en oferta",
                "tipo": "EGRESO",
                "cuenta_id": steam_item["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-20T15:00:00Z",
            },
        )
        self.assertEqual(code, 201, tx_steam)

        code, steam_act = self._request("GET", f"/cuentas/{steam_item['id']}")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(steam_act["saldo_actual"])), Decimal("2.50"))
        self.assertEqual(Decimal(str(steam_act["saldo_equivalente_ars"])), Decimal("4200.00"))

        code, flujo_gral = self._request("GET", "/reportes/flujo?mes_anio=2026-12")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(flujo_gral["egresos_totales"])), Decimal("0.00"))

        code, flujo_steam = self._request(
            "GET", f"/reportes/flujo?mes_anio=2026-12&cuenta_id={steam_item['id']}"
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(flujo_steam["egresos_totales"])), Decimal("2.50"))

        code, pres_res = self._request("GET", "/presupuestos/resumen?mes_anio=2026-12")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(pres_res[0]["monto_gastado"])), Decimal("0.00"))

    def test_03_cuentas_extranjeras_incluidas_y_edicion_saldo(self) -> None:
        code, caja_usd = self._request(
            "POST",
            "/cuentas/",
            {
                "nombre": "Caja Ahorro USD",
                "tipo": "Banco",
                "moneda": "USD",
                "referencia_cotizacion": "mep",  # se normaliza a 'bolsa', fallback a 'blue' si falta
                "saldo_actual": "100.00",
                "incluir_en_patrimonio": True,
            },
        )
        self.assertEqual(code, 201, caja_usd)
        self.assertEqual(caja_usd["referencia_cotizacion"], "bolsa")

        # Fijar referencia explícita 'blue' (1260.00)
        code, caja_usd = self._request(
            "PATCH",
            f"/cuentas/{caja_usd['id']}",
            {"referencia_cotizacion": "blue"},
        )
        self.assertEqual(code, 200, caja_usd)
        self.assertEqual(Decimal(str(caja_usd["tasa_ars"])), Decimal("1260.00"))
        self.assertEqual(Decimal(str(caja_usd["saldo_equivalente_ars"])), Decimal("126000.00"))

        code, eur = self._request(
            "POST",
            "/cuentas/",
            {
                "nombre": "Cuenta EUR",
                "tipo": "Banco",
                "moneda": "EUR",
                "saldo_actual": "50.00",
                "incluir_en_patrimonio": True,
            },
        )
        self.assertEqual(code, 201, eur)
        self.assertEqual(Decimal(str(eur["saldo_equivalente_ars"])), Decimal("57000.00"))

        code, pat = self._request("GET", "/reportes/patrimonio")
        self.assertEqual(code, 200)
        # 100000 ARS + 126000 USD->ARS + 57000 EUR->ARS = 283000.00
        self.assertEqual(Decimal(str(pat["patrimonio_total"])), Decimal("283000.00"))

        # Transacción de 10 USD en cuenta incluida convierte a 12600 ARS en reportes consolidados
        code, cats = self._request("GET", "/categorias/")
        cat_id = cats[0]["id"]
        code, _ = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "10.00",
                "motivo": "Suscripción exterior",
                "tipo": "EGRESO",
                "cuenta_id": caja_usd["id"],
                "categoria_id": cat_id,
                "fecha": "2026-12-21T10:00:00Z",
            },
        )
        self.assertEqual(code, 201)

        code, flujo = self._request("GET", "/reportes/flujo?mes_anio=2026-12")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(flujo["egresos_totales"])), Decimal("12600.00"))

        code, pres_res = self._request("GET", "/presupuestos/resumen?mes_anio=2026-12")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(str(pres_res[0]["monto_gastado"])), Decimal("12600.00"))

        # Protección 409 al bajar saldo o excluir cuenta si dejaría ahorros (100000) sin respaldo
        code, banco_list = self._request("GET", "/cuentas/")
        banco_ars = next(c for c in banco_list if c["nombre"] == "Banco ARS")
        code, err_bajar = self._request(
            "PATCH",
            f"/cuentas/{banco_ars['id']}",
            {"saldo_actual": "0.00"},
        )
        # Todavía respaldan Caja USD (113400) + EUR (57000) = 170400 >= 100000 -> permitido
        self.assertEqual(code, 200, err_bajar)

        code, err_exc = self._request(
            "PATCH",
            f"/cuentas/{caja_usd['id']}",
            {"incluir_en_patrimonio": False},
        )
        # Quedarían solo 57000 EUR < 100000 ahorrados -> debe bloquear con 409
        self.assertEqual(code, 409, err_exc)

    def test_04_guardas_transferencia_moneda_y_ahorros(self) -> None:
        code, cuentas = self._request("GET", "/cuentas/")
        self.assertEqual(code, 200)
        banco_ars = next(c for c in cuentas if c["nombre"] == "Banco ARS")
        caja_usd = next(c for c in cuentas if c["nombre"] == "Caja Ahorro USD")
        steam = next(c for c in cuentas if c["nombre"] == "Steam")

        # Rechazar transferencia directa ARS -> USD
        code, err_mon = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "10.00",
                "motivo": "Cruce inválido",
                "cuenta_origen_id": banco_ars["id"],
                "cuenta_destino_id": caja_usd["id"],
            },
        )
        self.assertEqual(code, 400, err_mon)

        # Rechazar transferencia USD incluida -> USD excluida si deja ahorros sin respaldo (90 USD -> 0 USD, queda 57000 EUR < 100000)
        code, err_ah = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "90.00",
                "motivo": "Cargar todo a Steam",
                "cuenta_origen_id": caja_usd["id"],
                "cuenta_destino_id": steam["id"],
            },
        )
        self.assertEqual(code, 409, err_ah)

        # Transferencia pequeña USD -> USD permitida
        code, tr_ok = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "5.00",
                "motivo": "Recarga Steam",
                "cuenta_origen_id": caja_usd["id"],
                "cuenta_destino_id": steam["id"],
            },
        )
        self.assertEqual(code, 201, tr_ok)

    def test_05_respaldo_v3_y_retrocompatibilidad_v2(self) -> None:
        code, exp = self._request(
            "GET",
            "/respaldo/exportar?incluir_preferencias_ui=false&incluir_configuracion_ia=false",
        )
        self.assertEqual(code, 200, exp)
        self.assertEqual(exp["metadata"]["version_esquema"], 3)
        self.assertEqual(exp["metadata"]["alembic_revision"], REVISION_ACTUAL)
        steam = next(c for c in exp["datos"]["cuentas"] if c["nombre"] == "Steam")
        self.assertEqual(steam["moneda"], "USD")
        self.assertEqual(steam["referencia_cotizacion"], "tarjeta")
        self.assertFalse(steam["incluir_en_patrimonio"])

        # Validar respaldo legacy v2 (sin moneda / referencia_cotizacion / incluir_en_patrimonio)
        datos_v2 = {
            "cuentas": [
                {"id": 1, "nombre": "Legacy ARS", "tipo": "Banco", "saldo_actual": "500.00"}
            ],
            "categorias": [],
            "transacciones": [],
            "transferencias": [],
            "presupuestos": [],
            "ahorros": [],
            "hitos_ahorro": [],
            "movimientos_ahorro": [],
            "configuracion_ia": None,
            "preferencias_ui": None,
        }
        payload_v2 = {
            "metadata": {
                "formato": "economytracker-backup",
                "version_esquema": 2,
                "alembic_revision": REVISION_0002,
                "exportado_en": "2026-12-14T16:45:00Z",
                "incluye_configuracion_ia": False,
                "incluye_preferencias_ui": False,
                "checksum_sha256": _checksum_datos_dict(datos_v2),
                "conteo": {
                    "cuentas": 1,
                    "categorias": 0,
                    "transacciones": 0,
                    "transferencias": 0,
                    "presupuestos": 0,
                    "ahorros": 0,
                },
            },
            "datos": datos_v2,
        }
        code, val_v2 = self._request("POST", "/respaldo/validar", payload_v2)
        self.assertEqual(code, 200, val_v2)
        self.assertTrue(val_v2["valido"])
        self.assertTrue(val_v2["checksum_verificado"])

    def test_06_migracion_legacy_0002_a_0003_sin_perder_datos(self) -> None:
        env_v2 = os.environ.copy()
        env_v2["DATABASE_URL"] = f"sqlite:///{TEST_DB_MIGR_V2}"
        alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
        subprocess.run(
            [alembic_bin, "upgrade", REVISION_0002],
            cwd=PROJECT_ROOT,
            env=env_v2,
            capture_output=True,
            text=True,
            check=True,
        )
        eng = create_engine(f"sqlite:///{TEST_DB_MIGR_V2}")
        try:
            with eng.begin() as conn:
                conn.execute(text("DROP TABLE alembic_version"))
                conn.execute(
                    text(
                        "INSERT INTO cuentas (id, nombre, tipo, saldo_actual) "
                        "VALUES (1, 'Cuenta v2', 'Efectivo', 1234.56)"
                    )
                )

            rev = ejecutar_migraciones(eng)
            self.assertEqual(rev, REVISION_ACTUAL)

            with eng.connect() as conn:
                fila = conn.execute(
                    text(
                        "SELECT saldo_actual, moneda, referencia_cotizacion, incluir_en_patrimonio "
                        "FROM cuentas WHERE id = 1"
                    )
                ).one()
                mc = MigrationContext.configure(conn)
                diffs = compare_metadata(mc, models.Base.metadata)

            self.assertEqual(Decimal(str(fila[0])), Decimal("1234.56"))
            self.assertEqual(fila[1], "ARS")
            self.assertIsNone(fila[2])
            self.assertEqual(bool(fila[3]), True)
            self.assertEqual(diffs, [])
        finally:
            eng.dispose()

    def test_07_autoreparacion_db_bloqueada_con_alembic_tmp_cuentas_y_backup(self) -> None:
        db_roto = "/tmp/test_economy_etapa12_roto_tmp.db"
        backup_dir = "/tmp/test_ui_backups_etapa12_t7"
        for p in (db_roto, f"{db_roto}-wal", f"{db_roto}-shm"):
            if os.path.exists(p):
                os.remove(p)
        if os.path.exists(backup_dir):
            shutil.rmtree(backup_dir)

        env_v2 = os.environ.copy()
        env_v2["DATABASE_URL"] = f"sqlite:///{db_roto}"
        alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
        subprocess.run(
            [alembic_bin, "upgrade", REVISION_0002],
            cwd=PROJECT_ROOT,
            env=env_v2,
            capture_output=True,
            text=True,
            check=True,
        )

        eng = create_engine(f"sqlite:///{db_roto}")
        prev_ui_dir = os.environ.get("UI_DATA_DIR")
        os.environ["UI_DATA_DIR"] = backup_dir
        try:
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO cuentas (id, nombre, tipo, saldo_actual) "
                        "VALUES (1, 'Banco Real', 'Banco', 75000.00), "
                        "(2, 'MP Real', 'Billetera Virtual', 25000.00)"
                    )
                )
                conn.execute(text("INSERT INTO categorias (id, nombre) VALUES (1, 'Super')"))
                conn.execute(
                    text(
                        "INSERT INTO transacciones (id, fecha, monto, motivo, tipo, cuenta_id, categoria_id) "
                        "VALUES (1, '2026-12-01T12:00:00+00:00', 5000.00, 'Compra', 'EGRESO', 1, 1)"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO transferencias (id, fecha, monto, motivo, cuenta_origen_id, cuenta_destino_id) "
                        "VALUES (1, '2026-12-02T12:00:00+00:00', 1000.00, 'Pase', 1, 2)"
                    )
                )
                # Simular tabla temporal huérfana dejada por un batch_alter_table abortado
                conn.execute(
                    text(
                        "CREATE TABLE _alembic_tmp_cuentas ("
                        "id INTEGER PRIMARY KEY, nombre VARCHAR(100) NOT NULL, "
                        "tipo VARCHAR(50) NOT NULL, saldo_actual NUMERIC(12, 2) NOT NULL)"
                    )
                )

            rev = ejecutar_migraciones(eng)
            self.assertEqual(rev, REVISION_ACTUAL)

            backups = list(
                f
                for f in os.listdir(os.path.join(backup_dir, "backups"))
                if f.startswith("pre_migracion_") and f.endswith(".db")
            )
            self.assertGreaterEqual(len(backups), 1)

            with eng.connect() as conn:
                tablas = {
                    row[0]
                    for row in conn.execute(
                        text("SELECT name FROM sqlite_master WHERE type='table'")
                    ).fetchall()
                }
                self.assertNotIn("_alembic_tmp_cuentas", tablas)

                cuentas = conn.execute(
                    text(
                        "SELECT id, nombre, saldo_actual, moneda, incluir_en_patrimonio "
                        "FROM cuentas ORDER BY id"
                    )
                ).fetchall()
                tx_count = conn.execute(text("SELECT COUNT(*) FROM transacciones")).scalar_one()
                tr_count = conn.execute(text("SELECT COUNT(*) FROM transferencias")).scalar_one()
                mc = MigrationContext.configure(conn)
                diffs = compare_metadata(mc, models.Base.metadata)

            self.assertEqual(len(cuentas), 2)
            self.assertEqual(cuentas[0][1], "Banco Real")
            self.assertEqual(Decimal(str(cuentas[0][2])), Decimal("75000.00"))
            self.assertEqual(cuentas[0][3], "ARS")
            self.assertEqual(bool(cuentas[0][4]), True)
            self.assertEqual(tx_count, 1)
            self.assertEqual(tr_count, 1)
            self.assertEqual(diffs, [])
        finally:
            if prev_ui_dir is None:
                os.environ.pop("UI_DATA_DIR", None)
            else:
                os.environ["UI_DATA_DIR"] = prev_ui_dir
            eng.dispose()
            for p in (db_roto, f"{db_roto}-wal", f"{db_roto}-shm"):
                if os.path.exists(p):
                    os.remove(p)
            if os.path.exists(backup_dir):
                shutil.rmtree(backup_dir)

    def test_08_cli_alembic_upgrade_y_downgrade_con_datos_y_fks(self) -> None:
        db_cli = "/tmp/test_economy_etapa12_cli_fk.db"
        for p in (db_cli, f"{db_cli}-wal", f"{db_cli}-shm"):
            if os.path.exists(p):
                os.remove(p)

        env_cli = os.environ.copy()
        env_cli["DATABASE_URL"] = f"sqlite:///{db_cli}"
        alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
        try:
            subprocess.run(
                [alembic_bin, "upgrade", REVISION_0002],
                cwd=PROJECT_ROOT,
                env=env_cli,
                capture_output=True,
                text=True,
                check=True,
            )
            eng = create_engine(f"sqlite:///{db_cli}")
            try:
                with eng.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO cuentas (id, nombre, tipo, saldo_actual) "
                            "VALUES (1, 'Origen', 'Banco', 3000.00), (2, 'Destino', 'Efectivo', 1000.00)"
                        )
                    )
                    conn.execute(text("INSERT INTO categorias (id, nombre) VALUES (1, 'Gasto')"))
                    conn.execute(
                        text(
                            "INSERT INTO transacciones (id, fecha, monto, motivo, tipo, cuenta_id, categoria_id) "
                            "VALUES (1, '2026-12-03T10:00:00+00:00', 250.00, 'Cafe', 'EGRESO', 1, 1)"
                        )
                    )
                    conn.execute(
                        text(
                            "INSERT INTO transferencias (id, fecha, monto, motivo, cuenta_origen_id, cuenta_destino_id) "
                            "VALUES (1, '2026-12-04T10:00:00+00:00', 500.00, 'Retiro', 1, 2)"
                        )
                    )
            finally:
                eng.dispose()

            for args in (
                ["upgrade", "head"],
                ["downgrade", REVISION_0002],
                ["upgrade", "head"],
            ):
                subprocess.run(
                    [alembic_bin, *args],
                    cwd=PROJECT_ROOT,
                    env=env_cli,
                    capture_output=True,
                    text=True,
                    check=True,
                )

            eng_check = create_engine(f"sqlite:///{db_cli}")
            try:
                with eng_check.connect() as conn:
                    ctas = conn.execute(
                        text("SELECT nombre, saldo_actual, moneda, incluir_en_patrimonio FROM cuentas ORDER BY id")
                    ).fetchall()
                    tx_cnt = conn.execute(text("SELECT COUNT(*) FROM transacciones")).scalar_one()
                    tr_cnt = conn.execute(text("SELECT COUNT(*) FROM transferencias")).scalar_one()
                self.assertEqual(len(ctas), 2)
                self.assertEqual(Decimal(str(ctas[0][1])), Decimal("3000.00"))
                self.assertEqual(ctas[0][2], "ARS")
                self.assertEqual(bool(ctas[0][3]), True)
                self.assertEqual(tx_cnt, 1)
                self.assertEqual(tr_cnt, 1)
            finally:
                eng_check.dispose()
        finally:
            for p in (db_cli, f"{db_cli}-wal", f"{db_cli}-shm"):
                if os.path.exists(p):
                    os.remove(p)

    def test_09_rollback_atomico_ddl_ante_fallo_intermedio(self) -> None:
        db_rb = "/tmp/test_economy_etapa12_rollback_ddl.db"
        if os.path.exists(db_rb):
            os.remove(db_rb)

        base_eng = create_engine(f"sqlite:///{db_rb}")
        try:
            with base_eng.begin() as conn:
                conn.execute(text("CREATE TABLE demo (id INTEGER PRIMARY KEY, nombre TEXT)"))
                conn.execute(text("INSERT INTO demo (id, nombre) VALUES (1, 'Intacto')"))

            mig_eng = _crear_engine_migracion_sqlite(base_eng)
            try:
                with self.assertRaises(RuntimeError):
                    with mig_eng.begin() as conn:
                        conn.exec_driver_sql(
                            "CREATE TABLE _alembic_tmp_demo (id INTEGER PRIMARY KEY, nombre TEXT, extra TEXT)"
                        )
                        conn.exec_driver_sql("DROP TABLE demo")
                        raise RuntimeError("Fallo simulado a mitad de migración DDL")
            finally:
                mig_eng.dispose()

            with base_eng.connect() as conn:
                tablas = {
                    row[0]
                    for row in conn.execute(
                        text("SELECT name FROM sqlite_master WHERE type='table'")
                    ).fetchall()
                }
                fila = conn.execute(text("SELECT id, nombre FROM demo")).one()

            self.assertIn("demo", tablas)
            self.assertNotIn("_alembic_tmp_demo", tablas)
            self.assertEqual(fila, (1, "Intacto"))
        finally:
            base_eng.dispose()
            if os.path.exists(db_rb):
                os.remove(db_rb)


if __name__ == "__main__":
    unittest.main()
