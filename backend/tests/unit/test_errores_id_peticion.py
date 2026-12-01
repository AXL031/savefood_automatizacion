"""OPS-003: los 500 llevan id de petición y se registran con traza, sin el mensaje de la excepción."""
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errores import configurar_errores


def _app():
    app = FastAPI()
    configurar_errores(app)

    @app.get("/falla")
    def falla():
        raise ValueError("correo=persona@example.com clave=secreta")  # dato sensible simulado

    @app.get("/ok")
    def ok():
        return {"datos": 1}
    return app


def test_error_interno_con_id_y_traza_sin_mensaje(caplog):
    cliente = TestClient(_app(), raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="foodsave.api"):
        r = cliente.get("/falla", headers={"X-Request-ID": "peticion-prueba-0001"})
    assert r.status_code == 500
    assert r.headers["X-Request-ID"] == "peticion-prueba-0001"
    assert r.json()["error"] == {"codigo": "ERROR_INTERNO", "mensaje": "No se pudo completar la solicitud.",
                                 "id_peticion": "peticion-prueba-0001"}
    registro = caplog.text
    assert "peticion-prueba-0001" in registro and "ValueError" in registro and ":falla" in registro
    assert "persona@example.com" not in registro and "secreta" not in registro


def test_respuesta_normal_lleva_id_y_rechaza_ids_invalidos():
    cliente = TestClient(_app())
    propio = cliente.get("/ok", headers={"X-Request-ID": "x" * 200})  # demasiado largo: se genera uno nuevo
    assert propio.status_code == 200 and len(propio.headers["X-Request-ID"]) == 32
    assert cliente.get("/ok").headers["X-Request-ID"] != propio.headers["X-Request-ID"]
