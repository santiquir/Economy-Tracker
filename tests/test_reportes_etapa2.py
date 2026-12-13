# tests/test_reportes_etapa2.py
from decimal import Decimal
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from urllib import error, parse, request


TEST_DB_PATH = "/tmp/test_economy_etapa2.db"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ReportesEtapa2TestCase(unittest.TestCase):
    proc: subprocess.Popen | None = None
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if os.path.exists(TEST_DB_PATH):
            os.remove(TEST_DB_PATH)

        port = _puerto_libre()
        cls.base_url = f"http://127.0.0.1:{port}"

        env = os.environ.copy()
        env["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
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
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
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
                status_code, _ = cls._request("GET", "/health")
                if status_code == 200:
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
    def _request(
        cls,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> tuple[int, dict | list | None]:
        url = f"{cls.base_url}{path}"
        if params:
            query = parse.urlencode(
                {k: v for k, v in params.items() if v is not None}
            )
            if query:
                url = f"{url}?{query}"

        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw else None)
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            body = json.loads(raw) if raw else None
            return exc.code, body

    def _crear_cuenta(self, nombre: str, tipo: str, saldo: str) -> dict:
        code, body = self._request(
            "POST",
            "/cuentas/",
            {"nombre": nombre, "tipo": tipo, "saldo_actual": saldo},
        )
        self.assertEqual(code, 201, body)
        return body

    def _crear_categoria(self, nombre: str) -> dict:
        code, body = self._request("POST", "/categorias/", {"nombre": nombre})
        self.assertEqual(code, 201, body)
        return body

    def _crear_tx(
        self,
        monto: str,
        tipo: str,
        cuenta_id: int,
        categoria_id: int,
        fecha: str,
        motivo: str = "Movimiento",
    ) -> dict:
        code, body = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": monto,
                "motivo": motivo,
                "tipo": tipo,
                "cuenta_id": cuenta_id,
                "categoria_id": categoria_id,
                "fecha": fecha,
            },
        )
        self.assertEqual(code, 201, body)
        return body

    def test_01_estado_vacio_sin_division_por_cero(self) -> None:
        code, pat = self._request("GET", "/reportes/patrimonio")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(pat["patrimonio_total"]), Decimal("0.00"))
        self.assertEqual(pat["cantidad_cuentas"], 0)
        self.assertEqual(pat["cuentas"], [])
        self.assertEqual(pat["por_tipo"], [])

        code, flujo = self._request(
            "GET", "/reportes/flujo", params={"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(flujo["ingresos_totales"]), Decimal("0.00"))
        self.assertEqual(Decimal(flujo["egresos_totales"]), Decimal("0.00"))
        self.assertEqual(Decimal(flujo["balance_neto"]), Decimal("0.00"))
        self.assertIsNone(flujo["tasa_ahorro_porcentaje"])
        self.assertTrue(flujo["fecha_inicio"].endswith("Z"))
        self.assertTrue(flujo["fecha_fin"].endswith("Z"))
        comp = flujo["comparacion_mes_anterior"]
        self.assertEqual(comp["mes_anterior"], "2026-11")
        self.assertIsNone(comp["variacion_ingresos_porcentaje"])
        self.assertIsNone(comp["variacion_egresos_porcentaje"])
        self.assertIsNone(comp["variacion_balance_porcentaje"])
        self.assertIsNone(comp["diferencia_tasa_ahorro_puntos"])

        code, cat_dist = self._request(
            "GET", "/reportes/categorias", params={"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(cat_dist["total_periodo"]), Decimal("0.00"))
        self.assertEqual(cat_dist["categorias"], [])

        code, evol = self._request(
            "GET", "/reportes/evolucion", params={"meses": 3, "mes_hasta": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertEqual([i["mes_anio"] for i in evol["serie"]], ["2026-10", "2026-11", "2026-12"])
        self.assertEqual(Decimal(evol["promedio_ingresos"]), Decimal("0.00"))

        code, dash = self._request(
            "GET", "/reportes/dashboard", params={"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(dash["ultimas_transacciones"], [])
        self.assertEqual(dash["presupuestos"]["cantidad_presupuestos"], 0)

    def test_02_patrimonio_y_exclusion_transferencias_en_flujo(self) -> None:
        c_banco = self._crear_cuenta("Banco Nacion", "Banco", "600.00")
        c_billetera = self._crear_cuenta("Mercado Pago", "Billetera Virtual", "250.00")
        self._crear_cuenta("Caja Efectivo", "Efectivo", "150.00")

        # Transferencia interna en 2025-05: no debe alterar patrimonio total ni flujo
        code, _ = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "100.00",
                "motivo": "Fondeo interno",
                "cuenta_origen_id": c_banco["id"],
                "cuenta_destino_id": c_billetera["id"],
                "fecha": "2025-05-10T12:00:00Z",
            },
        )
        self.assertEqual(code, 201)

        code, pat = self._request("GET", "/reportes/patrimonio")
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(pat["patrimonio_total"]), Decimal("1000.00"))
        self.assertEqual(pat["cantidad_cuentas"], 3)

        por_tipo = {item["tipo"]: item for item in pat["por_tipo"]}
        self.assertEqual(Decimal(por_tipo["Banco"]["saldo_total"]), Decimal("500.00"))
        self.assertEqual(Decimal(por_tipo["Banco"]["porcentaje_total"]), Decimal("50.00"))
        self.assertEqual(
            Decimal(por_tipo["Billetera Virtual"]["saldo_total"]), Decimal("350.00")
        )
        self.assertEqual(
            Decimal(por_tipo["Billetera Virtual"]["porcentaje_total"]), Decimal("35.00")
        )
        self.assertEqual(Decimal(por_tipo["Efectivo"]["porcentaje_total"]), Decimal("15.00"))

        # Flujo de 2025-05 debe seguir en 0.00 pese a la transferencia
        code, flujo = self._request(
            "GET", "/reportes/flujo", params={"mes_anio": "2025-05"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(flujo["ingresos_totales"]), Decimal("0.00"))
        self.assertEqual(Decimal(flujo["egresos_totales"]), Decimal("0.00"))

    def test_03_flujo_comparacion_mensual_y_validaciones(self) -> None:
        cta = self._crear_cuenta("Cuenta Flujo", "Banco", "500.00")
        cat = self._crear_categoria("Flujo Cat")

        # 2026-11: ingresos 1000.00, egresos 1200.00 -> balance -200.00 (tasa ahorro -20.00%)
        self._crear_tx("1000.00", "INGRESO", cta["id"], cat["id"], "2026-11-05T10:00:00Z")
        self._crear_tx("1200.00", "EGRESO", cta["id"], cat["id"], "2026-11-10T10:00:00Z")

        # 2026-12: ingresos 1500.00, egresos 900.00 -> balance +600.00 (tasa ahorro +40.00%)
        self._crear_tx("1500.00", "INGRESO", cta["id"], cat["id"], "2026-12-02T10:00:00Z")
        self._crear_tx("900.00", "EGRESO", cta["id"], cat["id"], "2026-12-15T10:00:00Z")

        code, flujo = self._request(
            "GET",
            "/reportes/flujo",
            params={"mes_anio": "2026-12", "cuenta_id": cta["id"]},
        )
        self.assertEqual(code, 200, flujo)
        self.assertEqual(Decimal(flujo["ingresos_totales"]), Decimal("1500.00"))
        self.assertEqual(Decimal(flujo["egresos_totales"]), Decimal("900.00"))
        self.assertEqual(Decimal(flujo["balance_neto"]), Decimal("600.00"))
        self.assertEqual(Decimal(flujo["tasa_ahorro_porcentaje"]), Decimal("40.00"))

        comp = flujo["comparacion_mes_anterior"]
        self.assertEqual(comp["mes_anterior"], "2026-11")
        self.assertEqual(Decimal(comp["ingresos_mes_anterior"]), Decimal("1000.00"))
        self.assertEqual(Decimal(comp["egresos_mes_anterior"]), Decimal("1200.00"))
        self.assertEqual(Decimal(comp["balance_mes_anterior"]), Decimal("-200.00"))
        self.assertEqual(Decimal(comp["diferencia_ingresos"]), Decimal("500.00"))
        self.assertEqual(Decimal(comp["diferencia_egresos"]), Decimal("-300.00"))
        self.assertEqual(Decimal(comp["diferencia_balance"]), Decimal("800.00"))
        self.assertEqual(Decimal(comp["variacion_ingresos_porcentaje"]), Decimal("50.00"))
        self.assertEqual(Decimal(comp["variacion_egresos_porcentaje"]), Decimal("-25.00"))
        # (600 - (-200)) / |-200| * 100 = +400.00%
        self.assertEqual(Decimal(comp["variacion_balance_porcentaje"]), Decimal("400.00"))
        # 40.00 - (-20.00) = +60.00 puntos porcentuales
        self.assertEqual(Decimal(comp["diferencia_tasa_ahorro_puntos"]), Decimal("60.00"))

        # Borde de cambio de año y límite inferior 1900-01 -> 1899-12 sin HTTP 500
        code, f_ene = self._request("GET", "/reportes/flujo", params={"mes_anio": "2026-01"})
        self.assertEqual(code, 200)
        self.assertEqual(f_ene["comparacion_mes_anterior"]["mes_anterior"], "2025-12")

        code, f_1900 = self._request("GET", "/reportes/flujo", params={"mes_anio": "1900-01"})
        self.assertEqual(code, 200)
        self.assertEqual(f_1900["comparacion_mes_anterior"]["mes_anterior"], "1899-12")

        # Rango libre -> comparacion_mes_anterior es None
        code, f_libre = self._request(
            "GET",
            "/reportes/flujo",
            params={
                "fecha_desde": "2026-11-01T00:00:00Z",
                "fecha_hasta": "2026-12-31T23:59:59Z",
                "cuenta_id": cta["id"],
            },
        )
        self.assertEqual(code, 200)
        self.assertIsNone(f_libre["mes_anio"])
        self.assertIsNone(f_libre["comparacion_mes_anterior"])
        self.assertEqual(Decimal(f_libre["ingresos_totales"]), Decimal("2500.00"))
        self.assertEqual(Decimal(f_libre["egresos_totales"]), Decimal("2100.00"))

        # Errores de validación
        for bad_params in (
            {"mes_anio": "2026-12", "fecha_desde": "2026-12-01T00:00:00Z"},
            {"fecha_desde": "2026-12-01T00:00:00Z"},
            {"fecha_desde": "2026-12-31T00:00:00Z", "fecha_hasta": "2026-12-01T00:00:00Z"},
        ):
            code, _ = self._request("GET", "/reportes/flujo", params=bad_params)
            self.assertEqual(code, 400, bad_params)

        code, _ = self._request("GET", "/reportes/flujo", params={"cuenta_id": 999999})
        self.assertEqual(code, 404)

    def test_04_distribucion_por_categorias(self) -> None:
        cta = self._crear_cuenta("Cuenta Cat Dist", "Efectivo", "2000.00")
        cat_a = self._crear_categoria("Vivienda Dist")
        cat_b = self._crear_categoria("Comida Dist")
        cat_ing = self._crear_categoria("Honorarios Dist")
        self._crear_categoria("Sin Uso Dist")

        self._crear_tx("300.00", "EGRESO", cta["id"], cat_a["id"], "2026-08-05T10:00:00Z")
        self._crear_tx("100.00", "EGRESO", cta["id"], cat_b["id"], "2026-08-08T10:00:00Z")
        self._crear_tx("800.00", "INGRESO", cta["id"], cat_ing["id"], "2026-08-01T10:00:00Z")

        code, dist_egr = self._request(
            "GET",
            "/reportes/categorias",
            params={"mes_anio": "2026-08", "tipo": "EGRESO", "cuenta_id": cta["id"]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(dist_egr["total_periodo"]), Decimal("400.00"))
        self.assertEqual(len(dist_egr["categorias"]), 2)
        self.assertEqual(dist_egr["categorias"][0]["categoria_nombre"], "Vivienda Dist")
        self.assertEqual(
            Decimal(dist_egr["categorias"][0]["porcentaje_total"]), Decimal("75.00")
        )
        self.assertEqual(
            Decimal(dist_egr["categorias"][1]["porcentaje_total"]), Decimal("25.00")
        )

        code, dist_ing = self._request(
            "GET",
            "/reportes/categorias",
            params={"mes_anio": "2026-08", "tipo": "INGRESO", "cuenta_id": cta["id"]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(dist_ing["total_periodo"]), Decimal("800.00"))
        self.assertEqual(len(dist_ing["categorias"]), 1)
        self.assertEqual(dist_ing["categorias"][0]["categoria_nombre"], "Honorarios Dist")

    def test_05_evolucion_mensual_zero_filling(self) -> None:
        cta = self._crear_cuenta("Cuenta Evol", "Banco", "1000.00")
        cat = self._crear_categoria("Cat Evol")

        # Meses consultados: 2024-01, 2024-02 (vacío), 2024-03, 2024-04 (vacío)
        self._crear_tx("400.00", "INGRESO", cta["id"], cat["id"], "2024-01-10T10:00:00Z")
        self._crear_tx("100.00", "EGRESO", cta["id"], cat["id"], "2024-01-20T10:00:00Z")
        self._crear_tx("200.00", "EGRESO", cta["id"], cat["id"], "2024-03-15T10:00:00Z")

        code, evol = self._request(
            "GET",
            "/reportes/evolucion",
            params={"meses": 4, "mes_hasta": "2024-04", "cuenta_id": cta["id"]},
        )
        self.assertEqual(code, 200, evol)
        self.assertEqual(evol["mes_desde"], "2024-01")
        self.assertEqual(evol["mes_hasta"], "2024-04")
        self.assertEqual(Decimal(evol["ingresos_acumulados"]), Decimal("400.00"))
        self.assertEqual(Decimal(evol["egresos_acumulados"]), Decimal("300.00"))
        self.assertEqual(Decimal(evol["balance_acumulado"]), Decimal("100.00"))
        self.assertEqual(Decimal(evol["promedio_ingresos"]), Decimal("100.00"))
        self.assertEqual(Decimal(evol["promedio_egresos"]), Decimal("75.00"))

        serie = {item["mes_anio"]: item for item in evol["serie"]}
        self.assertEqual(list(serie.keys()), ["2024-01", "2024-02", "2024-03", "2024-04"])
        self.assertEqual(Decimal(serie["2024-02"]["ingresos"]), Decimal("0.00"))
        self.assertEqual(Decimal(serie["2024-02"]["egresos"]), Decimal("0.00"))
        self.assertIsNone(serie["2024-02"]["tasa_ahorro_porcentaje"])
        self.assertEqual(Decimal(serie["2024-01"]["tasa_ahorro_porcentaje"]), Decimal("75.00"))

    def test_06_dashboard_consolidado_coherente(self) -> None:
        cta = self._crear_cuenta("Cuenta Dash", "Banco", "1000.00")
        cat_sup = self._crear_categoria("Super Dash")
        cat_ocio = self._crear_categoria("Ocio Dash")

        # Presupuestos para 2026-09 (mes dedicado limpio)
        code, _ = self._request(
            "POST",
            "/presupuestos/",
            {"mes_anio": "2026-09", "monto_limite": "300.00", "categoria_id": cat_sup["id"]},
        )
        self.assertEqual(code, 201)
        code, _ = self._request(
            "POST",
            "/presupuestos/",
            {"mes_anio": "2026-09", "monto_limite": "100.00", "categoria_id": cat_ocio["id"]},
        )
        self.assertEqual(code, 201)

        # Transacciones en 2026-09
        self._crear_tx("500.00", "INGRESO", cta["id"], cat_sup["id"], "2026-09-01T10:00:00Z", "Ingreso Dash")
        self._crear_tx("200.00", "EGRESO", cta["id"], cat_sup["id"], "2026-09-05T10:00:00Z", "Compra Dash")
        self._crear_tx("150.00", "EGRESO", cta["id"], cat_ocio["id"], "2026-09-10T10:00:00Z", "Salida Dash")

        code, dash = self._request(
            "GET",
            "/reportes/dashboard",
            params={"mes_anio": "2026-09", "meses_evolucion": 3, "limite_recientes": 2},
        )
        self.assertEqual(code, 200, dash)
        self.assertEqual(dash["mes_anio"], "2026-09")
        self.assertEqual(Decimal(dash["flujo_mensual"]["ingresos_totales"]), Decimal("500.00"))
        self.assertEqual(Decimal(dash["flujo_mensual"]["egresos_totales"]), Decimal("350.00"))
        self.assertEqual(Decimal(dash["egresos_por_categoria"]["total_periodo"]), Decimal("350.00"))

        pres = dash["presupuestos"]
        self.assertEqual(pres["cantidad_presupuestos"], 2)
        self.assertEqual(pres["cantidad_excedidos"], 1)
        self.assertEqual(Decimal(pres["total_presupuestado"]), Decimal("400.00"))
        self.assertEqual(Decimal(pres["total_gastado_presupuestado"]), Decimal("350.00"))

        self.assertEqual(len(dash["evolucion_mensual"]["serie"]), 3)
        self.assertEqual(len(dash["ultimas_transacciones"]), 2)
        self.assertEqual(dash["ultimas_transacciones"][0]["motivo"], "Salida Dash")
        self.assertTrue(dash["ultimas_transacciones"][0]["fecha"].endswith("Z"))

    def test_07_casos_borde_adicionales(self) -> None:
        # 1. Evolución límite inferior 1900-01 con 24 meses -> mes_desde = 1898-02
        code, evol_1900 = self._request(
            "GET",
            "/reportes/evolucion",
            params={"meses": 24, "mes_hasta": "1900-01"},
        )
        self.assertEqual(code, 200, evol_1900)
        self.assertEqual(evol_1900["mes_desde"], "1898-02")
        self.assertEqual(len(evol_1900["serie"]), 24)

        # 2. Validaciones en /categorias y /evolucion
        for bad_path, bad_params, expected in (
            ("/reportes/categorias", {"cuenta_id": 999999}, 404),
            ("/reportes/categorias", {"tipo": "OTRO"}, 422),
            (
                "/reportes/categorias",
                {
                    "fecha_desde": "2026-12-31T00:00:00Z",
                    "fecha_hasta": "2026-12-01T00:00:00Z",
                },
                400,
            ),
            ("/reportes/evolucion", {"cuenta_id": 999999}, 404),
            ("/reportes/evolucion", {"meses": 0}, 422),
            ("/reportes/evolucion", {"meses": 25}, 422),
        ):
            code, _ = self._request("GET", bad_path, params=bad_params)
            self.assertEqual(code, expected, (bad_path, bad_params))

        # 3. Balance negativo que empeora (-200 -> -300 => -50.00%) y frontera UTC -03:00
        cta = self._crear_cuenta("Cuenta Borde", "Banco", "1000.00")
        cat = self._crear_categoria("Cat Borde")
        # 2023-05: 100 - 300 = -200
        self._crear_tx("100.00", "INGRESO", cta["id"], cat["id"], "2023-05-10T10:00:00Z")
        self._crear_tx("300.00", "EGRESO", cta["id"], cat["id"], "2023-05-15T10:00:00Z")
        # 2023-06 (con offset -03:00 en 2023-05-31T22:00:00-03:00 == 2023-06-01T01:00:00Z): 0 - 300 = -300
        self._crear_tx("300.00", "EGRESO", cta["id"], cat["id"], "2023-05-31T22:00:00-03:00")

        code, flujo_borde = self._request(
            "GET",
            "/reportes/flujo",
            params={"mes_anio": "2023-06", "cuenta_id": cta["id"]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(flujo_borde["egresos_totales"]), Decimal("300.00"))
        self.assertEqual(Decimal(flujo_borde["balance_neto"]), Decimal("-300.00"))
        self.assertIsNone(flujo_borde["tasa_ahorro_porcentaje"])
        self.assertEqual(
            Decimal(flujo_borde["comparacion_mes_anterior"]["variacion_balance_porcentaje"]),
            Decimal("-50.00"),
        )
        self.assertIsNone(
            flujo_borde["comparacion_mes_anterior"]["diferencia_tasa_ahorro_puntos"]
        )


if __name__ == "__main__":
    unittest.main()
