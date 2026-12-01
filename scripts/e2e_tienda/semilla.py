"""Siembra SINTÉTICA de FoodSave para el E2E aislado (scripts/e2e-tienda.py). Nunca contra la base viva."""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

assert "e2e-pg" in os.environ["DATABASE_URL"], "Solo se ejecuta contra la base temporal del E2E"

from pwdlib import PasswordHash
from app.core.base_datos import SessionLocal
from app.modules.autenticacion.modelos import Usuario
from app.modules.inventario.modelos import LoteProducto
from app.modules.productos.modelos import Producto

BASE = "http://127.0.0.1:8000/api/v1"
CLAVE = "clave-e2e-solo-pruebas-sinteticas"
hoy = datetime.now(ZoneInfo("America/Lima")).date()


def http(metodo, ruta, cuerpo=None, token=None):
    req = urllib.request.Request(BASE + ruta, method=metodo, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())["datos"]


with SessionLocal.begin() as s:
    s.add(Usuario(correo="admin-e2e@example.com", nombre="Admin E2E", rol="ADMINISTRADOR", activo=True,
                  hash_contrasena=PasswordHash.recommended().hash(CLAVE)))
    productos = []
    for codigo, nombre, saldo in [("PAN-E2E", "Pan E2E", 10), ("TORTA-E2E", "Torta E2E", 3)]:
        p = Producto(codigo=codigo, nombre=nombre, activo=True); s.add(p); s.flush(); productos.append(p.id)
        s.add(LoteProducto(producto_id=p.id, codigo_lote=f"{codigo}-L1", lote_informado=True, saldo_disponible=saldo,
                           fecha_ingreso=hoy, fecha_limite_venta=hoy + timedelta(days=1), fecha_caducidad=hoy + timedelta(days=2)))

token = http("POST", "/autenticacion/iniciar-sesion", {"correo": "admin-e2e@example.com", "contrasena": CLAVE})["token_acceso"]
for i, pid in enumerate(productos):
    http("PUT", f"/ventas/precios/{pid}", {"clave_idempotencia": f"precio-e2e-{i:03d}", "precio": "3.50", "version_actual": 0}, token)
    http("PUT", f"/tienda-admin/productos/{pid}", {"version_actual": 0, "publicado": True, "categoria": "panes",
                                                    "descripcion": "Producto sintético E2E", "presentacion": "Unidad", "imagen": ""}, token)
http("POST", "/tienda-admin/sincronizar", {}, token)

from app.modules.comercio.despachador import ciclo  # Un ciclo del outbox: PUT a la tienda real.
ciclo()
estado = http("GET", "/tienda-admin/estado", None, token)
print(json.dumps({"productos": productos, "token_admin": "<omitido>", "entregas": estado["entregas"][:2]}))
