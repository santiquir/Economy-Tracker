# tests/test_divisas_etapa7.py
from decimal import Decimal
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

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_PATH = "/tmp/test_economy_etapa7.db"
TEST_UI_DIR = "/tmp/test_ui_data_etapa7"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _MockDolarApiState:
    caido: bool = True
    dolares: list[dict] = [
        {
            "moneda": "USD",
            "casa": "oficial",
            "nombre": "Oficial",
            "compra": 1000.0,
            "venta": 1050.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "blue",
            "nombre": "Blue",
            "compra": 1240.0,
            "venta": 1260.0,
            "fechaActualizacion": "2026-12-14T12:05:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "bolsa",
            "nombre": "Bolsa",
            "compra": 1190.0,
            "venta": 1200.0,
            "fechaActualizacion": "2026-12-14T12:05:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "contadoconliqui",
            "nombre": "Contado con liquidación",
            "compra": 1205.0,
            "venta": 1215.0,
            "fechaActualizacion": "2026-12-14T12:05:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "mayorista",
            "nombre": "Mayorista",
            "compra": 1010.0,
            "venta": 1020.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "cripto",
            "nombre": "Cripto",
            "compra": 1220.0,
            "venta": 1245.0,
            "fechaActualizacion": "2026-12-14T12:05:00.000Z",
        },
        {
            "moneda": "USD",
            "casa": "tarjeta",
            "nombre": "Tarjeta",
            "compra": None,
            "venta": 1680.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
    ]
    cotizaciones: list[dict] = [
        {
            "moneda": "USD",
            "casa": "oficial",
            "nombre": "Dólar",
            "compra": 1000.0,
            "venta": 1050.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "EUR",
            "casa": "oficial",
            "nombre": "Euro",
            "compra": 1090.0,
            "venta": 1140.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "BRL",
            "casa": "oficial",
            "nombre": "Real Brasileño",
            "compra": 175.0,
            "venta": 188.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "CLP",
            "casa": "oficial",
            "nombre": "Peso Chileno",
            "compra": 1.02,
            "venta": 1.12,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
        {
            "moneda": "UYU",
            "casa": "oficial",
            "nombre": "Peso Uruguayo",
            "compra": 23.5,
            "venta": 25.0,
            "fechaActualizacion": "2026-12-14T12:00:00.000Z",
        },
    ]


class _MockDolarApiHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if _MockDolarApiState.caido:
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b"Service Unavailable")
            return

        if self.path == "/v1/dolares":
            payload = _MockDolarApiState.dolares
        elif self.path == "/v1/cotizaciones":
            payload = _MockDolarApiState.cotizaciones
        else:
            self.send_response(404)
            self.end_headers()
            return

        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


class DivisasEtapa7TestCase(unittest.TestCase):
    mock_server: ThreadingHTTPServer | None = None
    mock_thread: threading.Thread | None = None
    proc: subprocess.Popen | None = None
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

        _MockDolarApiState.caido = True
        mock_port = _puerto_libre()
        cls.mock_server = ThreadingHTTPServer(("127.0.0.1", mock_port), _MockDolarApiHandler)
        cls.mock_thread = threading.Thread(
            target=cls.mock_server.serve_forever, daemon=True
        )
        cls.mock_thread.start()

        app_port = _puerto_libre()
        cls.base_url = f"http://127.0.0.1:{app_port}"

        env = os.environ.copy()
        env["IA_API_KEY"] = ""
        env["IA_HABILITADA"] = "true"
        env["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
        env["UI_DATA_DIR"] = TEST_UI_DIR
        env["DOLARAPI_URL_BASE"] = f"http://127.0.0.1:{mock_port}"
        env["DOLARAPI_TIMEOUT_SEGUNDOS"] = "2"
        env["DOLARAPI_CACHE_TTL_SEGUNDOS"] = "1"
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
                str(app_port),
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
        if cls.mock_server is not None:
            cls.mock_server.shutdown()
            cls.mock_server.server_close()
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

    @classmethod
    def _request(cls, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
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
            return exc.code, json.loads(raw) if raw else {}

    def test_01_arranque_sin_internet_sin_cache_no_rompe_sistema(self) -> None:
        _MockDolarApiState.caido = True

        code, cot = self._request("GET", "/divisas/cotizaciones")
        self.assertEqual(code, 200, cot)
        self.assertFalse(cot["disponible"])
        self.assertFalse(cot["en_linea"])
        self.assertFalse(cot["desactualizado"])
        self.assertEqual(cot["origen"], "sin_datos")
        self.assertEqual(cot["dolares"], [])
        self.assertEqual(cot["monedas"], [])

        code_ind, det = self._request("GET", "/divisas/dolares/blue")
        self.assertEqual(code_ind, 503, det)

        # El resto del sistema sigue operando sin errores
        for ruta in ("/health", "/reportes/dashboard"):
            c, _ = self._request("GET", ruta)
            self.assertEqual(c, 200, ruta)

    def test_02_carga_en_vivo_brecha_aliases_y_tarjeta_compra_null(self) -> None:
        _MockDolarApiState.caido = False

        code, cot = self._request("GET", "/divisas/cotizaciones?forzar=true")
        self.assertEqual(code, 200, cot)
        self.assertTrue(cot["disponible"])
        self.assertTrue(cot["en_linea"])
        self.assertFalse(cot["desactualizado"])
        self.assertEqual(cot["origen"], "en_vivo")
        self.assertIsNotNone(cot["ultimo_exito_en"])

        dolares = {d["codigo"]: d for d in cot["dolares"]}
        self.assertEqual(len(dolares), 7)
        self.assertIsNone(dolares["tarjeta"]["compra"])
        self.assertEqual(Decimal(str(dolares["tarjeta"]["venta"])), Decimal("1680.00"))
        # Brecha blue: (1260 - 1050) / 1050 * 100 = 20.00%
        self.assertEqual(
            Decimal(str(dolares["blue"]["brecha_oficial_porcentaje"])),
            Decimal("20.00"),
        )

        # Monedas excluye USD duplicado
        monedas = {m["codigo"]: m for m in cot["monedas"]}
        self.assertEqual(set(monedas.keys()), {"eur", "brl", "clp", "uyu"})

        # Hit de cache_fresco sin ?forzar=true incluso si el mock cae dentro del TTL
        _MockDolarApiState.caido = True
        code_fresco, fresco = self._request("GET", "/divisas/cotizaciones")
        self.assertEqual(code_fresco, 200, fresco)
        self.assertEqual(fresco["origen"], "cache_fresco")
        self.assertTrue(fresco["en_linea"])
        self.assertFalse(fresco["desactualizado"])
        _MockDolarApiState.caido = False

        # Caché persistente escrito en disco
        cache_file = os.path.join(TEST_UI_DIR, "cache_divisas.json")
        self.assertTrue(os.path.exists(cache_file))

        # Consulta puntual y aliases
        for casa, esperada in (("blue", "blue"), ("mep", "bolsa"), ("ccl", "contadoconliqui")):
            c_ind, res_ind = self._request("GET", f"/divisas/dolares/{casa}")
            self.assertEqual(c_ind, 200, (casa, res_ind))
            self.assertEqual(res_ind["cotizacion"]["casa"], esperada)

        c_404, _ = self._request("GET", "/divisas/dolares/no_existe")
        self.assertEqual(c_404, 404)

    def test_03_caida_internet_conserva_ultima_informacion_cargada(self) -> None:
        cache_file = os.path.join(TEST_UI_DIR, "cache_divisas.json")
        with open(cache_file, "rb") as fh:
            cache_bytes_antes = fh.read()

        # 1. Cortar internet tras haber cargado cotizaciones en test_02
        _MockDolarApiState.caido = True
        time.sleep(1.1)  # Expirar TTL de 1 segundo

        code, offline = self._request("GET", "/divisas/cotizaciones?forzar=true")
        self.assertEqual(code, 200, offline)
        self.assertTrue(offline["disponible"])
        self.assertFalse(offline["en_linea"])
        self.assertTrue(offline["desactualizado"])
        self.assertEqual(offline["origen"], "cache_offline")
        self.assertIsNotNone(offline["ultimo_exito_en"])

        # Confirmar que el caché en disco no fue sobrescrito al estar offline
        with open(cache_file, "rb") as fh:
            cache_bytes_despues = fh.read()
        self.assertEqual(cache_bytes_antes, cache_bytes_despues)

        dolares = {d["codigo"]: d for d in offline["dolares"]}
        self.assertEqual(Decimal(str(dolares["blue"]["venta"])), Decimal("1260.00"))
        self.assertEqual(Decimal(str(dolares["oficial"]["venta"])), Decimal("1050.00"))
        monedas = {m["codigo"]: m for m in offline["monedas"]}
        self.assertEqual(Decimal(str(monedas["eur"]["venta"])), Decimal("1140.00"))

        code_blue, res_blue = self._request("GET", "/divisas/dolares/blue?forzar=true")
        self.assertEqual(code_blue, 200, res_blue)
        self.assertFalse(res_blue["en_linea"])
        self.assertTrue(res_blue["desactualizado"])
        self.assertEqual(res_blue["origen"], "cache_offline")
        self.assertEqual(
            Decimal(str(res_blue["cotizacion"]["venta"])), Decimal("1260.00")
        )

        # 2. Verificar resiliencia de disco ante caché corrupto ("dolares": null) y respuestas inválidas
        from pathlib import Path
        from services import divisas as divisas_srv

        with open(cache_file, "w", encoding="utf-8") as fh:
            json.dump(
                {"ultimo_exito_en": "2026-12-14T12:00:00Z", "dolares": None, "monedas": []},
                fh,
            )
        self.assertIsNone(divisas_srv._cargar_cache_disco_sin_lock(Path(cache_file)))

        # Restaurar caché válido en disco
        with open(cache_file, "wb") as fh:
            fh.write(cache_bytes_antes)

        # Respuestas negativas/sin precios no deben generar ítems válidos
        malos = divisas_srv._normalizar_lista_dolares(
            [{"casa": "blue", "nombre": "Blue", "compra": -10, "venta": -20}]
        )
        self.assertEqual(malos, [])

    def test_04_widgets_divisas_en_tablero_dashboard(self) -> None:
        tablero_divisas = {
            "compacto": True,
            "widgets": [
                {
                    "id": "w_dolar_blue",
                    "tipo": "dolar_casa",
                    "ancho": "sm",
                    "config": {"codigo": "blue"},
                },
                {
                    "id": "w_dolar_mep",
                    "tipo": "dolar_casa",
                    "ancho": "sm",
                    "config": {"codigo": "bolsa"},
                },
                {
                    "id": "w_patrimonio_blue",
                    "tipo": "patrimonio_en_divisa",
                    "ancho": "sm",
                    "config": {"codigo": "blue"},
                },
                {
                    "id": "w_pizarra_dolares",
                    "tipo": "pizarra_dolares",
                    "ancho": "lg",
                    "config": {},
                },
                {
                    "id": "w_cotizaciones_monedas",
                    "tipo": "cotizaciones_monedas",
                    "ancho": "md",
                    "config": {},
                },
                {
                    "id": "w_conversor_divisas",
                    "tipo": "conversor_divisas",
                    "ancho": "md",
                    "config": {
                        "codigo": "blue",
                        "direccion": "A_ARS",
                        "punta": "venta",
                        "monto": 100,
                    },
                },
            ],
        }
        code, res = self._request("PATCH", "/preferencias/", {"dashboard": tablero_divisas})
        self.assertEqual(code, 200, res)
        guardados = res["dashboard"]["widgets"]
        self.assertEqual(len(guardados), 6)
        self.assertEqual([w["tipo"] for w in guardados], [
            "dolar_casa",
            "dolar_casa",
            "patrimonio_en_divisa",
            "pizarra_dolares",
            "cotizaciones_monedas",
            "conversor_divisas",
        ])
        self._request("POST", "/preferencias/reset", {})


if __name__ == "__main__":
    unittest.main()
