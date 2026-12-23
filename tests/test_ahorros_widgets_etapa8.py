# tests/test_ahorros_widgets_etapa8.py
from concurrent.futures import ThreadPoolExecutor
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
from urllib import error, parse, request

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB_PATH = "/tmp/test_economy_etapa8.db"
TEST_UI_DIR = "/tmp/test_ui_data_etapa8"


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


def _iniciar_mock_ia():
    estado = {"ultimo_user_prompt": ""}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            body = json.loads(raw)
            mensajes = body.get("messages", [])
            user_msg = next((m.get("content", "") for m in mensajes if m.get("role") == "user"), "")
            estado["ultimo_user_prompt"] = user_msg
            resp_json = {
                "choices": [
                    {
                        "message": {
                            "content": "Diagnóstico IA con análisis de ahorros e hitos OK."
                        }
                    }
                ]
            }
            payload = json.dumps(resp_json).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, estado, f"http://127.0.0.1:{port}/v1"


class AhorrosYWidgetsEtapa8TestCase(unittest.TestCase):
    proc: subprocess.Popen | None = None
    base_url: str = ""
    mock_server = None
    mock_estado: dict = {}
    mock_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        for path in (TEST_DB_PATH, f"{TEST_DB_PATH}-wal", f"{TEST_DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
        if os.path.exists(TEST_UI_DIR):
            shutil.rmtree(TEST_UI_DIR)

        cls.mock_server, cls.mock_estado, cls.mock_url = _iniciar_mock_ia()
        port = _puerto_libre()
        cls.base_url = f"http://127.0.0.1:{port}"

        env = os.environ.copy()
        env["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
        env["UI_DATA_DIR"] = TEST_UI_DIR
        env["IA_API_KEY"] = "MOCK_KEY_ETAPA8"
        env["IA_HABILITADA"] = "true"
        env["IA_PROVEEDOR"] = "openai_compatible"
        env["IA_MODELO"] = "mock-finanzas"
        env["IA_URL_BASE"] = cls.mock_url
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
                raise RuntimeError(f"Uvicorn falló:\n{out.decode()}\n{err.decode()}")
            try:
                code, _ = cls._request("GET", "/health")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Timeout iniciando uvicorn.")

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
    def _request(
        cls,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> tuple[int, dict | list | str]:
        qs = f"?{parse.urlencode(params)}" if params else ""
        url = f"{cls.base_url}{path}{qs}"
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                if not raw:
                    return resp.status, {}
                ctype = resp.headers.get("content-type", "")
                if "application/json" in ctype:
                    return resp.status, json.loads(raw)
                return resp.status, raw
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return exc.code, raw

    def test_01_crud_ahorros_con_meta_y_sin_meta_hitos_y_limites(self) -> None:
        # 1. Crear cuenta base con 1000.00 y categoría
        code, cta = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Banco Ahorro", "tipo": "Banco", "saldo_actual": "1000.00"},
        )
        self.assertEqual(code, 201, cta)
        code, cat = self._request("POST", "/categorias/", {"nombre": "General"})
        self.assertEqual(code, 201, cat)

        # 2. Ahorro CON meta (400.00) con hitos automáticos y depósito inicial 150.00
        code, ah_meta = self._request(
            "POST",
            "/ahorros/",
            {
                "nombre": "Fondo Laptop",
                "descripcion": "Equipo de trabajo",
                "icono": "💻",
                "color": "#3b82f6",
                "monto_objetivo": "400.00",
                "deposito_inicial": "150.00",
                "generar_hitos_automaticos": True,
            },
        )
        self.assertEqual(code, 201, ah_meta)
        self.assertTrue(ah_meta["tiene_meta"])
        self.assertEqual(Decimal(ah_meta["monto_actual"]), Decimal("150.00"))
        self.assertEqual(Decimal(ah_meta["porcentaje_progreso"]), Decimal("37.50"))
        self.assertEqual(ah_meta["hitos_totales"], 4)
        self.assertEqual(ah_meta["hitos_alcanzados"], 1)  # 25% = 100.00 alcanzado

        # 3. Ahorro SIN meta (abierto por hitos) con hitos personalizados
        code, ah_libre = self._request(
            "POST",
            "/ahorros/",
            {
                "nombre": "Reserva Abierta",
                "icono": "",
                "monto_objetivo": None,
                "deposito_inicial": "100.00",
                "hitos": [
                    {"titulo": "Primer escalón", "monto_hito": "200.00"},
                    {"titulo": "Segundo escalón", "monto_hito": "500.00"},
                ],
            },
        )
        self.assertEqual(code, 201, ah_libre)
        self.assertFalse(ah_libre["tiene_meta"])
        self.assertIsNone(ah_libre["monto_objetivo"])
        self.assertIsNone(ah_libre["porcentaje_progreso"])
        self.assertEqual(ah_libre["proximo_hito_titulo"], "Primer escalón")
        self.assertEqual(Decimal(ah_libre["monto_faltante_proximo_hito"]), Decimal("100.00"))

        # 4. Depositar en ahorro abierto y alcanzar "Primer escalón" (100 + 150 = 250)
        code, op = self._request(
            "POST",
            f"/ahorros/{ah_libre['id']}/movimientos",
            {"tipo": "DEPOSITO", "monto": "150.00", "motivo": "Aporte extra"},
        )
        self.assertEqual(code, 201, op)
        self.assertIn("Primer escalón", op["hitos_recien_alcanzados"])
        self.assertEqual(Decimal(op["ahorro"]["monto_actual"]), Decimal("250.00"))
        self.assertEqual(op["ahorro"]["hitos_alcanzados"], 1)
        self.assertEqual(op["ahorro"]["proximo_hito_titulo"], "Segundo escalón")
        # Patrimonio 1000 - (150 + 250 = 400) = 600.00 libre
        self.assertEqual(Decimal(op["saldo_libre_disponible"]), Decimal("600.00"))

        # 5. Bloqueo si intentan depositar más del saldo libre disponible (> 600.00)
        code, err_dep = self._request(
            "POST",
            f"/ahorros/{ah_meta['id']}/movimientos",
            {"tipo": "DEPOSITO", "monto": "650.00", "motivo": "Exceso"},
        )
        self.assertEqual(code, 400, err_dep)

        # 6. Retiro que baja del hito "Primer escalón" (250 - 100 = 150) desmarca el hito
        code, op_ret = self._request(
            "POST",
            f"/ahorros/{ah_libre['id']}/movimientos",
            {"tipo": "RETIRO", "monto": "100.00", "motivo": "Retiro parcial"},
        )
        self.assertEqual(code, 201, op_ret)
        self.assertEqual(op_ret["ahorro"]["hitos_alcanzados"], 0)
        self.assertEqual(Decimal(op_ret["saldo_libre_disponible"]), Decimal("700.00"))

        # Volver a subirlo para las pruebas siguientes (150 + 150 = 300; total ahorrado = 150 + 300 = 450, libre = 550)
        code, _ = self._request(
            "POST",
            f"/ahorros/{ah_libre['id']}/movimientos",
            {"tipo": "DEPOSITO", "monto": "150.00", "motivo": "Reposición"},
        )
        self.assertEqual(code, 201)

    def test_02_advertencia_gasto_sobre_ahorros_confirmacion_y_descuento_automatico(self) -> None:
        code, cuentas = self._request("GET", "/cuentas/")
        self.assertEqual(code, 200)
        cta = cuentas[0]
        code, cats = self._request("GET", "/categorias/")
        cat = cats[0]

        code, ahorros = self._request("GET", "/ahorros/")
        ah_meta = next(a for a in ahorros if a["tiene_meta"])
        ah_libre = next(a for a in ahorros if not a["tiene_meta"])

        # Estado actual: cuenta = 1000.00, ah_meta = 150.00, ah_libre = 300.00 -> total_ahorrado = 450.00, libre = 550.00
        # 1. Gasto de 650.00 (> 550.00 libre) sin confirmación -> HTTP 409 ADVERTENCIA_USO_AHORROS
        code, warn = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "650.00",
                "motivo": "Arreglo auto urgente",
                "tipo": "EGRESO",
                "cuenta_id": cta["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-14T15:00:00Z",
            },
        )
        self.assertEqual(code, 409, warn)
        self.assertEqual(warn["detail"]["codigo"], "ADVERTENCIA_USO_AHORROS")
        self.assertEqual(Decimal(warn["detail"]["monto_faltante_ahorros"]), Decimal("100.00"))
        self.assertEqual(Decimal(warn["detail"]["patrimonio_resultante"]), Decimal("350.00"))

        # Confirmar que NO se alteró nada tras el 409
        _, cta_check = self._request("GET", f"/cuentas/{cta['id']}")
        self.assertEqual(Decimal(cta_check["saldo_actual"]), Decimal("1000.00"))

        # 2. Reenviar con confirmar_uso_ahorros=True (sin origen explícito -> prioriza ahorro sin meta)
        code, tx_ok = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "650.00",
                "motivo": "Arreglo auto urgente",
                "tipo": "EGRESO",
                "cuenta_id": cta["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-14T15:00:00Z",
                "confirmar_uso_ahorros": True,
            },
        )
        self.assertEqual(code, 201, tx_ok)

        # Cuenta quedó en 350.00; ah_libre (sin meta) pasó de 300.00 a 200.00; ah_meta sigue en 150.00
        _, ah_libre_post = self._request("GET", f"/ahorros/{ah_libre['id']}")
        _, ah_meta_post = self._request("GET", f"/ahorros/{ah_meta['id']}")
        self.assertEqual(Decimal(ah_libre_post["monto_actual"]), Decimal("200.00"))
        self.assertEqual(Decimal(ah_meta_post["monto_actual"]), Decimal("150.00"))

        # Verificar movimiento USO_GASTO registrado
        code, movs = self._request("GET", f"/ahorros/{ah_libre['id']}/movimientos")
        self.assertEqual(code, 200)
        usos = [m for m in movs if m["tipo"] == "USO_GASTO"]
        self.assertEqual(len(usos), 1)
        self.assertEqual(Decimal(usos[0]["monto"]), Decimal("100.00"))

        # 3. Editar la transacción subiéndola a 750.00 (100 más -> déficit extra 100.00) especificando ahorro_origen_id = ah_meta
        code, warn_patch = self._request(
            "PATCH",
            f"/transacciones/{tx_ok['id']}",
            {"monto": "750.00"},
        )
        self.assertEqual(code, 409, warn_patch)
        self.assertEqual(warn_patch["detail"]["codigo"], "ADVERTENCIA_USO_AHORROS")

        code, patch_ok = self._request(
            "PATCH",
            f"/transacciones/{tx_ok['id']}",
            {
                "monto": "750.00",
                "confirmar_uso_ahorros": True,
                "ahorro_origen_id": ah_meta["id"],
            },
        )
        self.assertEqual(code, 200, patch_ok)
        _, ah_meta_after_patch = self._request("GET", f"/ahorros/{ah_meta['id']}")
        self.assertEqual(Decimal(ah_meta_after_patch["monto_actual"]), Decimal("50.00"))
        # 25% = 100.00 se desmarca al bajar a 50.00
        self.assertEqual(ah_meta_after_patch["hitos_alcanzados"], 0)

        # 4. Ingreso de 100.00 y luego DELETE /transacciones/{id} disparando advertencia 409
        code, tx_ing = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "100.00",
                "motivo": "Venta menor",
                "tipo": "INGRESO",
                "cuenta_id": cta["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-14T16:00:00Z",
            },
        )
        self.assertEqual(code, 201)
        # Ahora cuenta = 350; ahorrado = 250; libre = 100. Depositamos 100 en ah_meta -> libre = 0
        code, _ = self._request(
            "POST",
            f"/ahorros/{ah_meta['id']}/movimientos",
            {"tipo": "DEPOSITO", "monto": "100.00", "motivo": "Reponer"},
        )
        self.assertEqual(code, 201)

        code, warn_del = self._request("DELETE", f"/transacciones/{tx_ing['id']}")
        self.assertEqual(code, 409, warn_del)
        self.assertEqual(warn_del["detail"]["codigo"], "ADVERTENCIA_USO_AHORROS")

        code, _ = self._request(
            "DELETE",
            f"/transacciones/{tx_ing['id']}",
            params={"confirmar_uso_ahorros": "true", "ahorro_origen_id": ah_meta["id"]},
        )
        self.assertEqual(code, 204)

    def test_03_dashboard_ia_y_respaldo_incluyen_ahorros_e_invariante(self) -> None:
        # 1. Dashboard consolidado incluye bloque ahorros
        code, dash = self._request(
            "GET",
            "/reportes/dashboard",
            params={"mes_anio": "2026-12"},
        )
        self.assertEqual(code, 200, dash)
        self.assertIn("ahorros", dash)
        ah = dash["ahorros"]
        self.assertEqual(ah["cantidad_ahorros"], 2)
        self.assertGreater(Decimal(ah["usado_por_gastos_mes_periodo"]), Decimal("0.00"))
        self.assertGreaterEqual(ah["cantidad_alertas_uso_ahorro_mes"], 2)

        # 2. IA recibe datos de ahorros en el snapshot JSON enviado al proveedor
        code, _ = self._request("PATCH", "/ia/configuracion", {"activa": True})
        self.assertEqual(code, 200)
        code, ia_resp = self._request(
            "POST",
            "/ia/analizar",
            {"mes_anio": "2026-12", "consulta": "Revisá mis ahorros"},
        )
        self.assertEqual(code, 200, ia_resp)
        prompt_enviado = self.mock_estado["ultimo_user_prompt"]
        self.assertIn('"ahorros":', prompt_enviado)
        self.assertIn("Fondo Laptop", prompt_enviado)
        self.assertIn("Reserva Abierta", prompt_enviado)

        # 3. Exportar e importar respaldo v3 con ahorros, hitos, movimientos de ahorro y cuentas multimoneda
        code, exp = self._request("GET", "/respaldo/exportar")
        self.assertEqual(code, 200, exp)
        self.assertEqual(exp["metadata"]["version_esquema"], 3)
        self.assertEqual(exp["metadata"]["conteo"]["ahorros"], 2)
        self.assertEqual(len(exp["datos"]["ahorros"]), 2)
        self.assertGreater(len(exp["datos"]["hitos_ahorro"]), 0)
        self.assertGreater(len(exp["datos"]["movimientos_ahorro"]), 0)

        # Respaldo inválido si total_ahorrado > patrimonio_total -> HTTP 400
        invalido = json.loads(json.dumps(exp))
        invalido["datos"]["ahorros"][0]["monto_actual"] = "999999.00"
        invalido["metadata"]["checksum_sha256"] = _checksum_datos_dict(invalido["datos"])
        code, _ = self._request("POST", "/respaldo/validar", invalido)
        self.assertEqual(code, 400)

        # Importación limpia restaura los 2 ahorros intactos
        code, imp = self._request(
            "POST",
            "/respaldo/importar",
            {
                "respaldo": exp,
                "aplicar_preferencias_ui": True,
                "aplicar_configuracion_ia": True,
            },
        )
        self.assertEqual(code, 200, imp)
        self.assertEqual(imp["conteo"]["ahorros"], 2)
        code, ahs_rest = self._request("GET", "/ahorros/")
        self.assertEqual(code, 200)
        self.assertEqual(len(ahs_rest), 2)

    def test_04_widgets_nuevos_personalizacion_y_estaticos(self) -> None:
        # 1. Guardar tablero con anotador (nota 3000 chars), lista_tareas, vencimientos, reloj, calculadora, resumen_ahorros y título/icono custom / sin icono
        nota_larga = ("Línea de prueba\n" * 200)[:3000]
        tablero = {
            "compacto": True,
            "widgets": [
                {
                    "id": "w_kpi_patrimonio",
                    "tipo": "kpi_patrimonio",
                    "ancho": "sm",
                    "config": {
                        "titulo_custom": "Mi Capital",
                        "mostrar_icono": False,
                        "col": 1,
                        "row": 1,
                        "cols": 3,
                    },
                },
                {
                    "id": "w_anotador_1",
                    "tipo": "anotador",
                    "ancho": "md",
                    "config": {
                        "nota": nota_larga,
                        "titulo_custom": "Notas rápidas",
                        "icono_custom": "🗒️",
                        "col": 4,
                        "row": 1,
                        "cols": 4,
                    },
                },
                {
                    "id": "w_lista_1",
                    "tipo": "lista_tareas",
                    "ancho": "md",
                    "config": {
                        "items": [
                            {"id": "t1", "texto": "Pagar luz", "hecho": True},
                            {"id": "t2", "texto": "Transferir alquiler", "hecho": False},
                        ],
                        "col": 8,
                        "row": 1,
                        "cols": 4,
                    },
                },
                {
                    "id": "w_venc_1",
                    "tipo": "vencimientos",
                    "ancho": "md",
                    "config": {
                        "vencimientos": [
                            {
                                "id": "v1",
                                "titulo": "Internet Fibra",
                                "dia_mes": 10,
                                "monto": 25000.0,
                                "meses_pagados": ["2026-12"],
                            }
                        ],
                        "col": 1,
                        "row": 2,
                        "cols": 4,
                    },
                },
                {"id": "w_reloj", "tipo": "reloj", "ancho": "sm", "config": {"formato24": True, "mostrar_segundos": False, "col": 5, "row": 2, "cols": 3}},
                {"id": "w_calc", "tipo": "calculadora", "ancho": "sm", "config": {"col": 8, "row": 2, "cols": 3}},
                {"id": "w_ah", "tipo": "resumen_ahorros", "ancho": "md", "config": {"col": 1, "row": 3, "cols": 4}},
                {"id": "w_ritmo", "tipo": "ritmo_gasto", "ancho": "md", "config": {"col": 5, "row": 3, "cols": 4}},
                {"id": "w_top", "tipo": "top_gastos", "ancho": "md", "config": {"col": 9, "row": 3, "cols": 4}},
                {"id": "w_cal", "tipo": "calendario_actividad", "ancho": "md", "config": {"col": 1, "row": 4, "cols": 4}},
            ],
        }
        code, prefs = self._request("PATCH", "/preferencias/", {"dashboard": tablero})
        self.assertEqual(code, 200, prefs)
        ws = {w["id"]: w for w in prefs["dashboard"]["widgets"]}
        self.assertFalse(ws["w_kpi_patrimonio"]["config"]["mostrar_icono"])
        self.assertEqual(ws["w_kpi_patrimonio"]["config"]["titulo_custom"], "Mi Capital")
        self.assertEqual(len(ws["w_anotador_1"]["config"]["nota"]), len(nota_larga))
        self.assertEqual(len(ws["w_lista_1"]["config"]["items"]), 2)
        self.assertEqual(ws["w_venc_1"]["config"]["vencimientos"][0]["dia_mes"], 10)

        # 2. Rechazos 422 para estructuras arbitrarias o items inválidos
        for bad_cfg in (
            {"anidado": {"x": 1}},
            {"items": [{"texto": "Sin id"}]},
            {"vencimientos": [{"id": "v", "titulo": "Mal mes", "dia_mes": 5, "monto": 10, "meses_pagados": ["no-es-mes"]}]},
        ):
            code, _ = self._request(
                "PATCH",
                "/preferencias/",
                {
                    "dashboard": {
                        "compacto": True,
                        "widgets": [{"id": "w_bad", "tipo": "anotador", "ancho": "md", "config": bad_cfg}],
                    }
                },
            )
            self.assertEqual(code, 422, bad_cfg)

        # 3. HTML y estáticos sirven la nueva sección #ahorros
        code, html = self._request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn('data-view="ahorros"', html)

        code, js_ah = self._request("GET", "/static/js/views/ahorros.js")
        self.assertEqual(code, 200)
        self.assertIn("renderAhorros", js_ah)

    def test_05_invariante_cuenta_y_concurrencia_depositos(self) -> None:
        # 1. Crear cuenta nueva con saldo inicial 500.00 (sin transacciones) -> libre sube en 500.00
        code, res_pre = self._request("GET", "/ahorros/resumen")
        self.assertEqual(code, 200)
        libre_antes = Decimal(res_pre["saldo_libre_disponible"])

        code, cta_sin_tx = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Caja Respaldo Ahorro", "tipo": "Efectivo", "saldo_actual": "500.00"},
        )
        self.assertEqual(code, 201, cta_sin_tx)

        # Depositar casi todo el saldo libre en un nuevo ahorro para que esa cuenta lo respalde
        code, ahorros = self._request("GET", "/ahorros/")
        ah_id = ahorros[0]["id"]
        deposito = libre_antes + Decimal("450.00")
        code, op = self._request(
            "POST",
            f"/ahorros/{ah_id}/movimientos",
            {"tipo": "DEPOSITO", "monto": str(deposito), "motivo": "Reserva respaldada"},
        )
        self.assertEqual(code, 201, op)

        # Intentar borrar la cuenta sin transacciones cuyo saldo respalda los ahorros -> HTTP 409
        code, err_del_cta = self._request("DELETE", f"/cuentas/{cta_sin_tx['id']}")
        self.assertEqual(code, 409, err_del_cta)

        # 2. Concurrencia: 4 hilos intentando depositar 40.00 simultáneamente cuando solo quedan 50.00 libres
        def intentar_deposito(idx: int) -> int:
            c, _ = self._request(
                "POST",
                f"/ahorros/{ah_id}/movimientos",
                {"tipo": "DEPOSITO", "monto": "40.00", "motivo": f"Concurrente {idx}"},
            )
            return c

        with ThreadPoolExecutor(max_workers=4) as pool:
            codigos = list(pool.map(intentar_deposito, range(4)))

        self.assertNotIn(500, codigos, f"Se detectó HTTP 500 bajo concurrencia: {codigos}")
        self.assertEqual(codigos.count(201), 1, f"Debió aprobar exactamente 1 depósito: {codigos}")
        self.assertEqual(codigos.count(400), 3, f"Debieron rechazarse 3 por saldo libre: {codigos}")

        code, res_post = self._request("GET", "/ahorros/resumen")
        self.assertEqual(code, 200)
        self.assertLessEqual(
            Decimal(res_post["total_ahorrado"]),
            Decimal(res_post["patrimonio_total"]),
        )


if __name__ == "__main__":
    unittest.main()
