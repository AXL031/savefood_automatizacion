"""FUN-003 / T01: alta, edición y desactivación manual de productos."""
from fastapi.testclient import TestClient

from test_api_inicializacion_ventas import FECHAS, archivos, cabecera, cliente, token  # noqa: F401

RUTA = "/api/v1/productos"


def _cargar(cliente: TestClient, admin: dict) -> None:
    r = cliente.post("/api/v1/inicializacion/confirmar", data=dict(FECHAS, clave_importacion="carga-productos"),
                     files=archivos(), headers=admin)
    assert r.status_code == 201, r.text


def test_alta_exige_carga_inicial_y_administrador(cliente: TestClient):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    operador = cabecera(token(cliente, "operador@example.com", "clave-segura-operador"))
    antes = cliente.post(RUTA, json={"codigo": "PAN-MAIZ", "nombre": "Pan de maíz"}, headers=admin)
    assert antes.status_code == 409 and antes.json()["error"]["codigo"] == "CARGA_INICIAL_PENDIENTE"
    _cargar(cliente, admin)
    assert cliente.post(RUTA, json={"codigo": "PAN-MAIZ", "nombre": "Pan de maíz"}, headers=operador).status_code == 403
    assert cliente.patch(f"{RUTA}/1", json={"activo": False}, headers=operador).status_code == 403


def test_alta_edicion_desactivacion_y_duplicado(cliente: TestClient):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    _cargar(cliente, admin)
    creado = cliente.post(RUTA, json={"codigo": " PAN-MAIZ ", "nombre": "Pan   de maíz"}, headers=admin)
    assert creado.status_code == 201, creado.text
    datos = creado.json()["datos"]
    assert datos["codigo"] == "PAN-MAIZ" and datos["nombre"] == "Pan de maíz"
    assert datos["activo"] is True and datos["demostrar"] is False  # Fuera del plan hasta tener pronóstico.

    duplicado = cliente.post(RUTA, json={"codigo": "PAN-MAIZ", "nombre": "Otro"}, headers=admin)
    assert duplicado.status_code == 409 and duplicado.json()["error"]["codigo"] == "CODIGO_DUPLICADO"
    assert cliente.post(RUTA, json={"codigo": "X", "nombre": "  "}, headers=admin).status_code == 422
    assert cliente.post(RUTA, json={"codigo": "X", "nombre": "Y", "demostrar": True}, headers=admin).status_code == 422

    pid = datos["id"]
    renombrado = cliente.patch(f"{RUTA}/{pid}", json={"nombre": "Pan de maíz morado"}, headers=admin).json()["datos"]
    assert renombrado["nombre"] == "Pan de maíz morado" and renombrado["codigo"] == "PAN-MAIZ"
    assert cliente.patch(f"{RUTA}/{pid}", json={}, headers=admin).status_code == 422
    assert cliente.patch(f"{RUTA}/99999", json={"activo": False}, headers=admin).status_code == 404

    inactivo = cliente.patch(f"{RUTA}/{pid}", json={"activo": False}, headers=admin).json()["datos"]
    assert inactivo["activo"] is False
    fila = next(p for p in cliente.get(RUTA, headers=admin).json()["datos"] if p["id"] == pid)
    assert fila["activo"] is False and fila["sku_externo"] is None
    # El selector de Automatización usa la misma elegibilidad que el diagnóstico.
    sin_sku = cliente.patch(f"{RUTA}/{pid}", json={"activo": True}, headers=admin)
    assert sin_sku.status_code == 200
    elegibles = cliente.get(RUTA, params={"solo_pronosticables": "true"}, headers=admin).json()["datos"]
    assert len(elegibles) == 3 and pid not in {p["id"] for p in elegibles}
    assert cliente.patch(f"{RUTA}/{pid}", json={"activo": False}, headers=admin).status_code == 200

    # Un producto inactivo no aparece en la caja.
    caja = cliente.get("/api/v1/ventas/catalogo", headers=admin).json()["datos"]["productos"]
    assert pid not in {p["id"] for p in caja}


def test_repetir_la_carga_sigue_siendo_idempotente_con_productos_manuales(cliente: TestClient):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    _cargar(cliente, admin)
    assert cliente.post(RUTA, json={"codigo": "PAN-MAIZ", "nombre": "Pan de maíz"}, headers=admin).status_code == 201
    repetida = cliente.post("/api/v1/inicializacion/confirmar", data=dict(FECHAS, clave_importacion="carga-productos"),
                            files=archivos(), headers=admin)
    assert repetida.status_code in (200, 201), repetida.text
