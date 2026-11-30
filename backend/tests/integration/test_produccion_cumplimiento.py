"""Producción real frente al plan: cumplimiento por producto y por día."""
from test_api_inicializacion_ventas import cliente  # noqa: F401
from test_planificacion_m02 import escenario, solicitar  # noqa: F401
from test_operacion_integrada import configurar

RUTA = "/api/v1/produccion/cumplimiento"


def test_cumplimiento_refleja_tandas_registradas(escenario):
    c, _, admin, operador, _, ids = escenario
    pid = ids["baguette"]
    configurar(c, admin, pid)
    plan = solicitar(escenario).json()["datos"]["id"]

    antes = c.get(RUTA + "?desde=2022-08-24&hasta=2022-08-24", headers=operador).json()["datos"]
    linea = next(l for l in antes["detalle_planes"][0]["lineas"] if l["producto_id"] == pid)
    assert antes["planes"] == 1 and linea["producido"] == 0 and linea["planificado"] == 6

    entrada = {"clave_idempotencia": "produccion-cumplimiento", "plan_id": plan, "fecha": "2022-08-24",
               "lineas": [{"producto_id": pid, "cantidad": 2, "fecha_caducidad": "2022-08-24"}]}
    assert c.post("/api/v1/operaciones/producciones", headers=operador, json=entrada).status_code == 200

    datos = c.get(RUTA + "?desde=2022-08-24&hasta=2022-08-24", headers=operador).json()["datos"]
    linea = next(l for l in datos["detalle_planes"][0]["lineas"] if l["producto_id"] == pid)
    assert linea["producido"] == 2 and linea["pendiente"] == 4 and linea["cumplimiento_pct"] == 33.33
    dia = datos["serie_diaria"][0]
    assert dia["fecha"] == "2022-08-24" and dia["producido"] == 2 and dia["vendido"] == 0
    assert datos["producido"] == 2 and datos["cumplimiento_pct"] == round(100 * 2 / datos["planificado"], 2)

    assert c.get(RUTA + "?desde=2022-08-25&hasta=2022-08-24", headers=operador).status_code == 422
    assert c.get(RUTA + "?desde=2022-08-25&hasta=2022-08-26", headers=operador).json()["datos"]["planes"] == 0
    assert c.get(RUTA).status_code == 401
