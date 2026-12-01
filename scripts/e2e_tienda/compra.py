"""Recorrido de compra E2E: API real de la tienda (in-process, modo api) ↔ FoodSave real por HTTP.

Solo Payme es falso (no hay credenciales de preproducción): se reutiliza el fake de tests/test_payme.py.
"""
import json
import os
import sys
from uuid import uuid4

sys.path.insert(0, "/w")
assert os.environ["TIENDA_MODO"] == "api"
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from checkout.base_datos import engine
from checkout.modelos import PagoTiendaPrueba
from checkout.payme_cliente import obtener_cliente_payme
from checkout.principal import app
from tests.test_payme import CONFIG, resultado

PRODUCTOS = json.loads(os.environ["PRODUCTOS"])
salida = {}


class PaymeFalso:
    config = CONFIG
    estado = "AUTORIZADO"
    def nonce(self): return "nonce-e2e"
    def consultar(self, merchant, operacion, tid):
        with Session(engine) as s:
            pago = s.scalar(select(PagoTiendaPrueba).where(PagoTiendaPrueba.operacion == operacion))
            r = resultado(pago, self.estado, tid)
        return {"success": True, "merchant_code": merchant, "operation": {
            "merchant_operation_number": operacion, "amount": r["transaction"]["amount"], "currency": "604",
            "transactions": [r["transaction"]]}}


payme = PaymeFalso()
app.dependency_overrides[obtener_cliente_payme] = lambda: payme
c = TestClient(app)


def cuerpo(pid, n, cot):
    return {"clave_checkout": str(uuid4()), "metodo": "CARD", "lineas": [{"producto_id": pid, "cantidad": n}],
            "comprador": {"nombres": "Cliente", "apellidos": "Sintetico", "correo": "sintetico@example.com"},
            "entrega": {"nombre_receptor": "Cliente Sintetico", "celular": "987654321", "direccion": "Calle E2E 1",
                        "distrito": "Lima", "referencia": ""},
            "origen_catalogo": cot["origen"], "cotizacion_hash": cot.get("huella"), "total_revisado": cot["total"]}


catalogo = c.get("/api/v1/catalogo").json()["datos"]
salida["catalogo_modo"] = catalogo["modo"]
salida["catalogo_claves"] = sorted(catalogo["productos"][0]) if catalogo["productos"] else []
salida["catalogo_estados"] = {p["id"]: p["estado_stock"] for p in catalogo["productos"]}
origen = catalogo["origen"]
pan, torta = PRODUCTOS

# Compra aprobada (pan, 2 unidades).
cot = c.post("/api/v1/pagos/cotizar", json={"lineas": [{"producto_id": pan, "cantidad": 2}], "origen_catalogo": origen}).json()["datos"]
salida["cotizacion"] = {k: cot[k] for k in ("total", "moneda")} | {"lineas": [{k: l[k] for k in ("cantidad", "disponible", "cantidad_maxima", "estado_stock")} for l in cot["lineas"]]}
body = cuerpo(pan, 2, cot)
r = c.post("/api/v1/pagos", json=body)
salida["checkout"] = r.status_code
pago = r.json()["datos"]["pago"]
cap = {"Authorization": "Bearer " + body["clave_checkout"]}
salida["pedido_ajeno"] = c.get(f"/api/v1/pagos/{pago['id']}", headers={"Authorization": "Bearer " + str(uuid4())}).status_code
v = c.post(f"/api/v1/pagos/{pago['id']}/verificar", json={"transaction_id": "tx-e2e-1"}, headers=cap).json()["datos"]
salida["verificado"] = {"estado": v["estado"], "pagado": v["pagado"], "comercial": v.get("comercial")}
# Repetición: mismo checkout y re-verificación no deben duplicar ticket ni salida.
salida["checkout_repetido"] = c.post("/api/v1/pagos", json=body).json()["datos"]["pago"]["id"] == pago["id"]
v2 = c.post(f"/api/v1/pagos/{pago['id']}/verificar", json={"transaction_id": "tx-e2e-1"}, headers=cap).json()["datos"]
salida["reverificado_ticket"] = (v2.get("comercial") or {}).get("ticket")

# Pago rechazado (torta, 1 unidad).
payme.estado = "DENEGADO"
cot2 = c.post("/api/v1/pagos/cotizar", json={"lineas": [{"producto_id": torta, "cantidad": 1}], "origen_catalogo": origen}).json()["datos"]
body2 = cuerpo(torta, 1, cot2)
p2 = c.post("/api/v1/pagos", json=body2).json()["datos"]["pago"]
d = c.post(f"/api/v1/pagos/{p2['id']}/verificar", json={"transaction_id": "tx-e2e-2"},
           headers={"Authorization": "Bearer " + body2["clave_checkout"]}).json()["datos"]
salida["denegado"] = {"estado": d["estado"], "pagado": d["pagado"], "comercial": d.get("comercial")}

# Stock insuficiente / por encima del tope público (torta en últimas unidades: tope 1).
cot3 = c.post("/api/v1/pagos/cotizar", json={"lineas": [{"producto_id": torta, "cantidad": 2}], "origen_catalogo": origen}).json()["datos"]
salida["sobre_tope_disponible"] = cot3["lineas"][0]["disponible"]
r3 = c.post("/api/v1/pagos", json=cuerpo(torta, 2, cot3))
salida["sobre_tope_pago"] = (r3.status_code, r3.json().get("error", {}).get("codigo"))
print(json.dumps(salida, ensure_ascii=False, default=str))
