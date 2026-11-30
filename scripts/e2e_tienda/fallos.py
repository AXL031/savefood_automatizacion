"""Escenarios de fallo INT-001/002/005/008 contra FoodSave real (E2E aislado). Payme falso."""
import json
import os
import sys
import urllib.request
from uuid import uuid4

sys.path.insert(0, "/w")
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from checkout.base_datos import engine
from checkout.modelos import PagoTiendaPrueba
from checkout.payme_cliente import obtener_cliente_payme
from checkout.principal import app
from tests.test_payme import CONFIG, resultado


class PaymeFalso:
    config = CONFIG
    estado = "AUTORIZADO"
    def nonce(self): return "nonce-e2e"
    def consultar(self, merchant, operacion, tid):
        with Session(engine) as s:
            t = resultado(s.scalar(select(PagoTiendaPrueba).where(PagoTiendaPrueba.operacion == operacion)), self.estado, tid)["transaction"]
        return {"success": True, "merchant_code": merchant, "operation": {"merchant_operation_number": operacion,
                "amount": t["amount"], "currency": "604", "transactions": [t]}}


payme = PaymeFalso()
app.dependency_overrides[obtener_cliente_payme] = lambda: payme
c = TestClient(app)


def cuerpo(pid, n, cot):
    return {"clave_checkout": str(uuid4()), "metodo": "CARD", "lineas": [{"producto_id": pid, "cantidad": n}],
            "comprador": {"nombres": "Cliente", "apellidos": "Sintetico", "correo": "sintetico@example.com"},
            "entrega": {"nombre_receptor": "Cliente Sintetico", "celular": "987654321", "direccion": "Calle E2E 1",
                        "distrito": "Lima", "referencia": ""},
            "origen_catalogo": cot["origen"], "cotizacion_hash": cot["huella"], "total_revisado": cot["total"]}

FS = os.environ.get("E2E_FOODSAVE", "http://e2e-fs:8000") + "/api/v1"
pan, torta = json.loads(os.environ["PRODUCTOS"])
r = {}


def fs(metodo, ruta, cuerpo_=None, token=None):
    req = urllib.request.Request(FS + ruta, method=metodo, data=json.dumps(cuerpo_).encode() if cuerpo_ is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


admin = fs("POST", "/autenticacion/iniciar-sesion", {"correo": "admin-e2e@example.com", "contrasena": "clave-e2e-solo-pruebas-sinteticas"})[1]["datos"]["token_acceso"]
origen = c.get("/api/v1/catalogo").json()["datos"]["origen"]


def cotizar(pid, n):
    return c.post("/api/v1/pagos/cotizar", json={"lineas": [{"producto_id": pid, "cantidad": n}], "origen_catalogo": origen})


# INT-005: pago pendiente (p. ej. CIP de PagoEfectivo) no se trata como aprobado.
payme.estado = "PENDIENTE"
cot = cotizar(pan, 1).json()["datos"]; b = cuerpo(pan, 1, cot)
p = c.post("/api/v1/pagos", json=b).json()["datos"]["pago"]
v = c.post(f"/api/v1/pagos/{p['id']}/verificar", json={"transaction_id": "tx-pend-1"}, headers={"Authorization": "Bearer " + b["clave_checkout"]}).json()["datos"]
r["INT-005"] = {"estado": v["estado"], "pagado": v["pagado"], "ticket": (v.get("comercial") or {}).get("ticket")}

# INT-008: venta aprobada; sincronizar dos veces más (respuesta perdida / reintento).
payme.estado = "AUTORIZADO"
cot = cotizar(pan, 1).json()["datos"]; b = cuerpo(pan, 1, cot); cap = {"Authorization": "Bearer " + b["clave_checkout"]}
p = c.post("/api/v1/pagos", json=b).json()["datos"]["pago"]
v = c.post(f"/api/v1/pagos/{p['id']}/verificar", json={"transaction_id": "tx-ok-2"}, headers=cap).json()["datos"]
t1 = (v.get("comercial") or {}).get("ticket", {}) or {}
s1 = c.post(f"/api/v1/pagos/{p['id']}/sincronizar", headers=cap).json()["datos"]
s2 = c.post(f"/api/v1/pagos/{p['id']}/sincronizar", headers=cap).json()["datos"]
r["INT-008"] = {"ticket": t1.get("numero"), "tras_reintentos": [((x.get("comercial") or {}).get("ticket") or {}).get("numero") for x in (s1, s2)]}

# INT-002: cambio de precio entre cotización y pago.
cot = cotizar(pan, 1).json()["datos"]
precio = fs("PUT", f"/ventas/precios/{pan}", {"clave_idempotencia": "precio-e2e-cambio", "precio": "4.10", "version_actual": 1}, admin)
pago_viejo = c.post("/api/v1/pagos", json=cuerpo(pan, 1, cot))
r["INT-002"] = {"cambio_precio": precio[0], "pago_con_cotizacion_vieja": (pago_viejo.status_code, pago_viejo.json().get("error", {}).get("codigo")),
                "cotizacion_nueva_total": cotizar(pan, 1).json()["datos"]["total"]}

# INT-001: producto desactivado con el carrito abierto (FUN-003).
cot = cotizar(torta, 1).json()["datos"]
des = fs("PATCH", f"/productos/{torta}", {"activo": False}, admin)
q = cotizar(torta, 1)
pago_inactivo = c.post("/api/v1/pagos", json=cuerpo(torta, 1, cot))
r["INT-001"] = {"desactivar": des[0], "cotizar": (q.status_code, q.json().get("error", {}).get("codigo")),
                "pagar": (pago_inactivo.status_code, pago_inactivo.json().get("error", {}).get("codigo"))}

# INT-010 por identificador: capacidad de otro pago no abre este.
r["INT-010"] = c.get(f"/api/v1/pagos/{p['id']}", headers={"Authorization": "Bearer " + b["clave_checkout"][:-1] + "0"}).status_code
print("FALLOS " + json.dumps(r, ensure_ascii=False))
