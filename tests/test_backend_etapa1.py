# tests/test_backend_etapa1.py
from decimal import Decimal
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from urllib import error, parse, request


TEST_DB_PATH = "/tmp/test_economy_etapa1.db"


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class BackendEtapa1TestCase(unittest.TestCase):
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

        # Esperar a que /health responda 200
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

    def _crear_cuenta(self, nombre: str, tipo: str = "Banco", saldo: str = "0.00") -> dict:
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

    def test_01_health_y_openapi(self) -> None:
        code, body = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(body, {"status": "ok"})

        code, schema = self._request("GET", "/openapi.json")
        self.assertEqual(code, 200)
        self.assertIn("/cuentas/", schema["paths"])
        self.assertIn("/categorias/", schema["paths"])
        self.assertIn("/transacciones/", schema["paths"])
        self.assertIn("/transferencias/", schema["paths"])
        self.assertIn("/presupuestos/resumen", schema["paths"])

    def test_02_crud_cuentas_y_restricciones(self) -> None:
        c1 = self._crear_cuenta("Cuenta Principal", "Banco", "500.00")
        c2 = self._crear_cuenta("Cuenta Temporal", "Efectivo", "0.00")

        # Nombre duplicado -> 400
        code, _ = self._request(
            "POST",
            "/cuentas/",
            {"nombre": "Cuenta Principal", "tipo": "Banco", "saldo_actual": "10.00"},
        )
        self.assertEqual(code, 400)

        # Listar y obtener
        code, listado = self._request("GET", "/cuentas/")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(listado), 2)

        code, detalle = self._request("GET", f"/cuentas/{c1['id']}")
        self.assertEqual(code, 200)
        self.assertEqual(detalle["nombre"], "Cuenta Principal")

        code, _ = self._request("GET", "/cuentas/999999")
        self.assertEqual(code, 404)

        # PATCH válido y validaciones de PATCH
        code, upd = self._request(
            "PATCH", f"/cuentas/{c2['id']}", {"nombre": "Caja Chica"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(upd["nombre"], "Caja Chica")

        code, _ = self._request("PATCH", f"/cuentas/{c2['id']}", {})
        self.assertEqual(code, 422)

        code, _ = self._request("PATCH", f"/cuentas/{c2['id']}", {"nombre": None})
        self.assertEqual(code, 422)

        code, _ = self._request(
            "PATCH", f"/cuentas/{c2['id']}", {"nombre": "X", "campo_invalido": "999.00"}
        )
        self.assertEqual(code, 422)

        # Ajuste rápido de saldo actual permitido en Etapa 12
        code, upd_saldo = self._request(
            "PATCH", f"/cuentas/{c2['id']}", {"saldo_actual": "999.00"}
        )
        self.assertEqual(code, 200, upd_saldo)
        self.assertEqual(Decimal(str(upd_saldo["saldo_actual"])), Decimal("999.00"))

        # Eliminar cuenta sin movimientos -> 204
        code, _ = self._request("DELETE", f"/cuentas/{c2['id']}")
        self.assertEqual(code, 204)

        # Bloqueo al eliminar cuenta con transacciones -> 409
        cat = self._crear_categoria("General Cuenta Test")
        code, _ = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "50.00",
                "motivo": "Ingreso test",
                "tipo": "INGRESO",
                "cuenta_id": c1["id"],
                "categoria_id": cat["id"],
            },
        )
        self.assertEqual(code, 201)

        code, _ = self._request("DELETE", f"/cuentas/{c1['id']}")
        self.assertEqual(code, 409)

    def test_03_crud_categorias_y_cascada(self) -> None:
        cat_tx = self._crear_categoria("Alimentos")
        cat_cascada = self._crear_categoria("Ocio Cascada")

        # Duplicado -> 400
        code, _ = self._request("POST", "/categorias/", {"nombre": "Alimentos"})
        self.assertEqual(code, 400)

        # PATCH
        code, upd = self._request(
            "PATCH", f"/categorias/{cat_tx['id']}", {"nombre": "Supermercado"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(upd["nombre"], "Supermercado")

        # Bloqueo DELETE con transacciones -> 409
        cta = self._crear_cuenta("Cuenta Cat Test", "Efectivo", "100.00")
        code, _ = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "20.00",
                "motivo": "Compra",
                "tipo": "EGRESO",
                "cuenta_id": cta["id"],
                "categoria_id": cat_tx["id"],
            },
        )
        self.assertEqual(code, 201)
        code, _ = self._request("DELETE", f"/categorias/{cat_tx['id']}")
        self.assertEqual(code, 409)

        # Categoría con presupuesto pero sin transacciones -> DELETE 204 en cascada
        code, pres = self._request(
            "POST",
            "/presupuestos/",
            {
                "mes_anio": "2026-11",
                "monto_limite": "5000.00",
                "categoria_id": cat_cascada["id"],
            },
        )
        self.assertEqual(code, 201)

        code, _ = self._request("DELETE", f"/categorias/{cat_cascada['id']}")
        self.assertEqual(code, 204)

        code, _ = self._request("GET", f"/presupuestos/{pres['id']}")
        self.assertEqual(code, 404)

    def test_04_transacciones_precision_filtros_patch_delete(self) -> None:
        cta_a = self._crear_cuenta("Cuenta Precision", "Efectivo", "0.30")
        cta_b = self._crear_cuenta("Cuenta Destino Tx", "Banco", "100.00")
        cat = self._crear_categoria("Varios Tx")

        # Precisión decimal: 0.30 - 0.10 - 0.20 == 0.00
        for monto in ("0.10", "0.20"):
            code, _ = self._request(
                "POST",
                "/transacciones/",
                {
                    "monto": monto,
                    "motivo": f"Egreso {monto}",
                    "tipo": "EGRESO",
                    "cuenta_id": cta_a["id"],
                    "categoria_id": cat["id"],
                },
            )
            self.assertEqual(code, 201)

        code, cta_a_actual = self._request("GET", f"/cuentas/{cta_a['id']}")
        self.assertEqual(Decimal(cta_a_actual["saldo_actual"]), Decimal("0.00"))

        # Rechazo egreso mayor al saldo -> 400 y saldo intacto
        code, _ = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "0.01",
                "motivo": "Sobregiro",
                "tipo": "EGRESO",
                "cuenta_id": cta_a["id"],
                "categoria_id": cat["id"],
            },
        )
        self.assertEqual(code, 400)

        # Aumento de egreso válido en misma cuenta: 100 - 80 -> editar a 90 -> saldo 10
        code, tx_egreso = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "80.00",
                "motivo": "Pago parcial",
                "tipo": "EGRESO",
                "cuenta_id": cta_b["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-01T00:30:00-03:00",  # -> 2026-12-01T03:30:00Z
            },
        )
        self.assertEqual(code, 201)
        self.assertEqual(tx_egreso["fecha"], "2026-12-01T03:30:00Z")

        code, tx_upd = self._request(
            "PATCH",
            f"/transacciones/{tx_egreso['id']}",
            {"monto": "90.00"},
        )
        self.assertEqual(code, 200, tx_upd)
        _, cta_b_act = self._request("GET", f"/cuentas/{cta_b['id']}")
        self.assertEqual(Decimal(cta_b_act["saldo_actual"]), Decimal("10.00"))

        # Rechazo PATCH si dejaría cuenta en negativo
        code, _ = self._request(
            "PATCH",
            f"/transacciones/{tx_egreso['id']}",
            {"monto": "105.00"},
        )
        self.assertEqual(code, 400)

        # Cambio de cuenta en PATCH: mueve egreso de 90 de cta_b -> cta_a (que no tiene saldo -> 400)
        code, _ = self._request(
            "PATCH",
            f"/transacciones/{tx_egreso['id']}",
            {"cuenta_id": cta_a["id"]},
        )
        self.assertEqual(code, 400)

        # Ingreso en cta_a de 200 y luego cambio de cuenta válido desde cta_b -> cta_a
        code, tx_ing = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "200.00",
                "motivo": "Sueldo",
                "tipo": "INGRESO",
                "cuenta_id": cta_a["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-05T12:00:00Z",
            },
        )
        self.assertEqual(code, 201)

        code, _ = self._request(
            "PATCH",
            f"/transacciones/{tx_egreso['id']}",
            {"cuenta_id": cta_a["id"]},
        )
        self.assertEqual(code, 200)
        _, cta_a_act = self._request("GET", f"/cuentas/{cta_a['id']}")
        _, cta_b_act = self._request("GET", f"/cuentas/{cta_b['id']}")
        self.assertEqual(Decimal(cta_a_act["saldo_actual"]), Decimal("110.00"))
        self.assertEqual(Decimal(cta_b_act["saldo_actual"]), Decimal("100.00"))

        # Cambio de EGRESO -> INGRESO en cta_a: +180 (de -90 a +90) => 110 + 180 = 290
        code, _ = self._request(
            "PATCH",
            f"/transacciones/{tx_egreso['id']}",
            {"tipo": "INGRESO"},
        )
        self.assertEqual(code, 200)
        _, cta_a_act = self._request("GET", f"/cuentas/{cta_a['id']}")
        self.assertEqual(Decimal(cta_a_act["saldo_actual"]), Decimal("290.00"))

        # Gastar 250 de cta_a (queda 40) y tratar de eliminar tx_ing (200) -> 400
        code, tx_gasto_grande = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "250.00",
                "motivo": "Alquiler",
                "tipo": "EGRESO",
                "cuenta_id": cta_a["id"],
                "categoria_id": cat["id"],
                "fecha": "2026-12-10T10:00:00Z",
            },
        )
        self.assertEqual(code, 201)
        code, _ = self._request("DELETE", f"/transacciones/{tx_ing['id']}")
        self.assertEqual(code, 400)

        # Eliminar el egreso grande devuelve 250 -> saldo 290
        code, _ = self._request("DELETE", f"/transacciones/{tx_gasto_grande['id']}")
        self.assertEqual(code, 204)
        _, cta_a_act = self._request("GET", f"/cuentas/{cta_a['id']}")
        self.assertEqual(Decimal(cta_a_act["saldo_actual"]), Decimal("290.00"))

        # GET /transacciones/ con filtros y paginación
        code, lista = self._request(
            "GET",
            "/transacciones/",
            params={
                "cuenta_id": cta_a["id"],
                "tipo": "INGRESO",
                "fecha_desde": "2026-12-01T00:00:00Z",
                "fecha_hasta": "2026-12-31T23:59:59Z",
                "skip": 0,
                "limit": 10,
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(lista), 2)

        # Rango de fechas inválido -> 400
        code, _ = self._request(
            "GET",
            "/transacciones/",
            params={
                "fecha_desde": "2026-12-31T00:00:00Z",
                "fecha_hasta": "2026-12-01T00:00:00Z",
            },
        )
        self.assertEqual(code, 400)

    def test_05_transferencias_crud_y_validaciones(self) -> None:
        origen = self._crear_cuenta("Origen Tr", "Banco", "300.00")
        destino = self._crear_cuenta("Destino Tr", "Billetera", "50.00")
        tercera = self._crear_cuenta("Tercera Tr", "Efectivo", "20.00")
        cat = self._crear_categoria("Cat Tr")

        # Cuentas iguales -> 422
        code, _ = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "50.00",
                "motivo": "Misma cuenta",
                "cuenta_origen_id": origen["id"],
                "cuenta_destino_id": origen["id"],
            },
        )
        self.assertEqual(code, 422)

        # Saldo insuficiente -> 400
        code, _ = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "300.01",
                "motivo": "Exceso",
                "cuenta_origen_id": origen["id"],
                "cuenta_destino_id": destino["id"],
            },
        )
        self.assertEqual(code, 400)

        # Crear válida: origen=200, destino=150
        code, tr = self._request(
            "POST",
            "/transferencias/",
            {
                "monto": "100.00",
                "motivo": "Fondeo",
                "cuenta_origen_id": origen["id"],
                "cuenta_destino_id": destino["id"],
            },
        )
        self.assertEqual(code, 201)

        # Filtro cuenta_id
        code, lista = self._request(
            "GET", "/transferencias/", params={"cuenta_id": destino["id"]}
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(lista), 1)

        # PATCH con origen == destino resultante (solo cambia destino al origen actual) -> 400
        code, _ = self._request(
            "PATCH",
            f"/transferencias/{tr['id']}",
            {"cuenta_destino_id": origen["id"]},
        )
        self.assertEqual(code, 400)

        # PATCH cambiando monto y destino -> tercera: origen=150, destino=50, tercera=170
        code, _ = self._request(
            "PATCH",
            f"/transferencias/{tr['id']}",
            {"monto": "150.00", "cuenta_destino_id": tercera["id"]},
        )
        self.assertEqual(code, 200)
        _, o_act = self._request("GET", f"/cuentas/{origen['id']}")
        _, d_act = self._request("GET", f"/cuentas/{destino['id']}")
        _, t_act = self._request("GET", f"/cuentas/{tercera['id']}")
        self.assertEqual(Decimal(o_act["saldo_actual"]), Decimal("150.00"))
        self.assertEqual(Decimal(d_act["saldo_actual"]), Decimal("50.00"))
        self.assertEqual(Decimal(t_act["saldo_actual"]), Decimal("170.00"))

        # Gastar 100 de tercera (queda 70) e intentar borrar transferencia de 150 -> 400
        code, tx_gasto = self._request(
            "POST",
            "/transacciones/",
            {
                "monto": "100.00",
                "motivo": "Gasto desde tercera",
                "tipo": "EGRESO",
                "cuenta_id": tercera["id"],
                "categoria_id": cat["id"],
            },
        )
        self.assertEqual(code, 201)
        code, _ = self._request("DELETE", f"/transferencias/{tr['id']}")
        self.assertEqual(code, 400)

        # Revertir gasto y luego eliminar transferencia -> 204 y saldos restaurados
        code, _ = self._request("DELETE", f"/transacciones/{tx_gasto['id']}")
        self.assertEqual(code, 204)
        code, _ = self._request("DELETE", f"/transferencias/{tr['id']}")
        self.assertEqual(code, 204)
        _, o_fin = self._request("GET", f"/cuentas/{origen['id']}")
        _, t_fin = self._request("GET", f"/cuentas/{tercera['id']}")
        self.assertEqual(Decimal(o_fin["saldo_actual"]), Decimal("300.00"))
        self.assertEqual(Decimal(t_fin["saldo_actual"]), Decimal("20.00"))

    def test_06_presupuestos_y_resumen_mensual(self) -> None:
        cta = self._crear_cuenta("Cuenta Pres", "Banco", "5000.00")
        cat_comida = self._crear_categoria("Comida Pres")
        cat_transporte = self._crear_categoria("Transporte Pres")

        # Formato mes_anio inválido -> 422 (incluyendo años fuera de rango y salto de línea en query)
        for mes_invalido in ("2026-13", "0000-01", "9999-12"):
            code, _ = self._request(
                "POST",
                "/presupuestos/",
                {
                    "mes_anio": mes_invalido,
                    "monto_limite": "100.00",
                    "categoria_id": cat_comida["id"],
                },
            )
            self.assertEqual(code, 422, mes_invalido)

        for mes_invalido in ("0000-01", "9999-12", "2026-12\n"):
            code, _ = self._request(
                "GET", "/presupuestos/resumen", params={"mes_anio": mes_invalido}
            )
            self.assertEqual(code, 422, mes_invalido)

        # Crear presupuestos para 2026-12
        code, p_comida = self._request(
            "POST",
            "/presupuestos/",
            {
                "mes_anio": "2026-12",
                "monto_limite": "200.00",
                "categoria_id": cat_comida["id"],
            },
        )
        self.assertEqual(code, 201)

        code, p_transp = self._request(
            "POST",
            "/presupuestos/",
            {
                "mes_anio": "2026-12",
                "monto_limite": "100.00",
                "categoria_id": cat_transporte["id"],
            },
        )
        self.assertEqual(code, 201)

        # Duplicado misma categoría y mes -> 400
        code, _ = self._request(
            "POST",
            "/presupuestos/",
            {
                "mes_anio": "2026-12",
                "monto_limite": "300.00",
                "categoria_id": cat_comida["id"],
            },
        )
        self.assertEqual(code, 400)

        # Transacciones:
        # - Comida: 250.00 EGRESO en 2026-12 (excedido)
        # - Comida: 500.00 INGRESO en 2026-12 (NO debe sumarse)
        # - Comida: 90.00 EGRESO en 2026-11 (otro mes, NO debe sumarse)
        # - Transporte: 25.00 EGRESO en 2026-12 (25%)
        movimientos = [
            ("250.00", "EGRESO", cat_comida["id"], "2026-12-15T15:00:00Z"),
            ("500.00", "INGRESO", cat_comida["id"], "2026-12-16T15:00:00Z"),
            ("90.00", "EGRESO", cat_comida["id"], "2026-11-30T23:59:59Z"),
            ("25.00", "EGRESO", cat_transporte["id"], "2026-12-01T00:00:00Z"),
        ]
        for monto, tipo, cat_id, fecha in movimientos:
            code, _ = self._request(
                "POST",
                "/transacciones/",
                {
                    "monto": monto,
                    "motivo": "Mov pres",
                    "tipo": tipo,
                    "cuenta_id": cta["id"],
                    "categoria_id": cat_id,
                    "fecha": fecha,
                },
            )
            self.assertEqual(code, 201)

        code, resumen = self._request(
            "GET", "/presupuestos/resumen", params={"mes_anio": "2026-12"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(resumen), 2)

        por_cat = {item["categoria_id"]: item for item in resumen}
        r_comida = por_cat[cat_comida["id"]]
        self.assertEqual(Decimal(r_comida["monto_limite"]), Decimal("200.00"))
        self.assertEqual(Decimal(r_comida["monto_gastado"]), Decimal("250.00"))
        self.assertEqual(Decimal(r_comida["monto_disponible"]), Decimal("-50.00"))
        self.assertEqual(Decimal(r_comida["porcentaje_consumido"]), Decimal("125.00"))
        self.assertTrue(r_comida["excedido"])

        r_transp = por_cat[cat_transporte["id"]]
        self.assertEqual(Decimal(r_transp["monto_gastado"]), Decimal("25.00"))
        self.assertEqual(Decimal(r_transp["monto_disponible"]), Decimal("75.00"))
        self.assertEqual(Decimal(r_transp["porcentaje_consumido"]), Decimal("25.00"))
        self.assertFalse(r_transp["excedido"])

        # PATCH y DELETE presupuesto
        code, p_upd = self._request(
            "PATCH", f"/presupuestos/{p_comida['id']}", {"monto_limite": "300.00"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(Decimal(p_upd["monto_limite"]), Decimal("300.00"))

        code, _ = self._request("DELETE", f"/presupuestos/{p_transp['id']}")
        self.assertEqual(code, 204)


if __name__ == "__main__":
    unittest.main()
