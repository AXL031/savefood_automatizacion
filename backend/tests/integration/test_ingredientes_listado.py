"""QA-003: el listado agrupado de ingredientes da los mismos conteos que la consulta por ingrediente."""
from contextlib import contextmanager

from test_api_inicializacion_ventas import FECHAS, archivos, cabecera, cliente, token  # noqa: F401
from app.core.base_datos import obtener_sesion
from app.modules.ingredientes.servicio import listar_ingredientes, uso_ingrediente


def test_listado_agrupado_equivale_a_consultas_individuales(cliente):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    r = cliente.post("/api/v1/inicializacion/confirmar", data=dict(FECHAS, clave_importacion="carga-ingredientes"),
                     files=archivos(), headers=admin)
    assert r.status_code == 201, r.text
    with contextmanager(cliente.app.dependency_overrides[obtener_sesion])() as s:
        filas = listar_ingredientes(s)
        assert filas and any(uso.en_uso for _, uso in filas)
        for ingrediente, uso in filas:
            assert uso == uso_ingrediente(s, ingrediente.id)
