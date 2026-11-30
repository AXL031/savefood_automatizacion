"""FUN-007: cerrar sesión revoca en el servidor los tokens ya emitidos (administración y tienda)."""
import time

from test_api_inicializacion_ventas import cabecera, cliente, token  # noqa: F401
from test_tienda_sesion import RUTA, TOKEN_FALSO, claims, con_claims
from app.modules.tienda.autenticacion import obtener_verificador


def test_cerrar_sesion_administrativa_revoca_todos_los_tokens(cliente):
    otro_dispositivo = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    actual = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    operador = cabecera(token(cliente, "operador@example.com", "clave-segura-operador"))
    assert cliente.get("/api/v1/autenticacion/mi-perfil", headers=actual).status_code == 200

    assert cliente.post("/api/v1/autenticacion/cerrar-sesion", headers=actual).status_code == 200
    for revocado in (actual, otro_dispositivo):
        r = cliente.get("/api/v1/autenticacion/mi-perfil", headers=revocado)
        assert r.status_code == 401 and r.json()["error"]["codigo"] == "SESION_CERRADA"
    # Las sesiones de otros usuarios no cambian.
    assert cliente.get("/api/v1/autenticacion/mi-perfil", headers=operador).status_code == 200
    assert cliente.post("/api/v1/autenticacion/cerrar-sesion").status_code == 401

    time.sleep(1.1)  # Granularidad de `iat`: un inicio posterior vuelve a ser válido.
    nuevo = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    assert cliente.get("/api/v1/autenticacion/mi-perfil", headers=nuevo).status_code == 200


def test_cerrar_sesion_de_la_tienda_revoca_el_token_del_cliente(cliente):
    con_claims(cliente, claims())
    try:
        datos = cliente.post(f"{RUTA}/google", json={"id_token": TOKEN_FALSO}).json()["datos"]
        tienda = cabecera(datos["token"])
        assert cliente.get(RUTA, headers=tienda).status_code == 200
        assert cliente.post(f"{RUTA}/cerrar", headers=tienda).status_code == 200
        r = cliente.get(RUTA, headers=tienda)
        assert r.status_code == 401 and r.json()["error"]["codigo"] == "SESION_CERRADA"
        time.sleep(1.1)
        nuevo = cabecera(cliente.post(f"{RUTA}/google", json={"id_token": TOKEN_FALSO}).json()["datos"]["token"])
        assert cliente.get(RUTA, headers=nuevo).status_code == 200
    finally:
        cliente.app.dependency_overrides.pop(obtener_verificador, None)
