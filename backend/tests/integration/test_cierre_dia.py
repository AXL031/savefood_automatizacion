"""Cierre del día: solo los tickets de caja alimentan el historial que usa el modelo ML.

Los tickets TIENDA son operativos, pero no entran a `venta_diaria` (ADR-009 §5).
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from test_comercio_tienda import comercio, reservar, venta  # noqa: F401  (fixture reutilizada)
from test_entradas_productos import HOY, inv, cliente  # noqa: F401
from app.modules.productos.modelos import SkuProducto
from app.modules.productos.servicio import ORIGEN_BAKERY
from app.modules.ventas import cierre
from app.modules.ventas.modelos import ImportacionVenta, RevisionVenta, VentaDiaria
from app.modules.ventas.servicio import leer_historial

RUTA = "/api/v1/ventas/cierres"
DIA = HOY.date()


@pytest.fixture
def escenario(comercio, monkeypatch):
    monkeypatch.setattr(cierre, "ahora", lambda: HOY)
    (c, sesiones, admin, op, ids), cab, origen, lotes = comercio
    with sesiones.begin() as s:
        s.add(SkuProducto(producto_id=ids[0], origen=ORIGEN_BAKERY, sku_externo="PAN-QA"))
    return comercio


def venta_presencial(c, op, producto_id, cantidad, clave):
    cot = c.post("/api/v1/ventas/cotizaciones", headers=op, json={
        "clave_idempotencia": f"cot-{clave}", "lineas": [{"producto_id": producto_id, "cantidad": cantidad}]})
    assert cot.status_code == 201, cot.text
    q = cot.json()["datos"]
    r = c.post("/api/v1/ventas/tickets", headers=op, json={
        "clave_idempotencia": clave, "cotizacion_id": q["id"], "total_revisado": q["total"],
        "cobro_presencial": {"medio": "EFECTIVO", "importe_recibido": q["total"]}})
    assert r.status_code == 201, r.text
    return r.json()["datos"]


def fila(sesiones, producto_id):
    with sesiones() as s:
        return s.scalar(select(VentaDiaria).where(VentaDiaria.producto_id == producto_id,
                                                  VentaDiaria.fecha_local == DIA))


def test_solo_caja_se_consolida_y_el_modelo_la_lee(escenario):
    (c, sesiones, admin, op, ids), cab, _, _ = escenario
    r, body = reservar(escenario, 5)
    assert r.status_code == 201, r.text
    reserva = r.json()["datos"]
    ticket = venta_presencial(c, op, ids[0], 2, "venta-cierre-001")
    assert fila(sesiones, ids[0]) is None  # Vender no escribe el historial: la jornada sigue abierta.

    abierta = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat()})
    assert abierta.status_code == 409 and abierta.json()["error"]["codigo"] == "JORNADA_ABIERTA"
    assert c.post(RUTA, headers=op, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).status_code == 403

    # Una compra de la tienda en curso ya no bloquea: el canal TIENDA no entra al historial.
    r = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True})
    assert r.status_code == 200, r.text
    datos = r.json()["datos"]
    assert datos["unidades"] == 2 and datos["creadas"] == 1 and not datos["repetido"] and not datos["conflictos"]

    # La venta TIENDA confirmada es un ticket operativo, pero no cambia el cierre ni venta_diaria.
    assert c.post("/api/v1/integracion-tienda/ventas", headers=cab, json=venta(escenario, reserva, body)).status_code == 201
    repetido = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).json()["datos"]
    assert repetido["repetido"] and repetido["cierre_id"] == datos["cierre_id"] and repetido["unidades"] == 2
    venta_dia = fila(sesiones, ids[0])
    assert venta_dia.unidades_vendidas == 2 and venta_dia.revision_actual == 1

    with sesiones() as s:
        historial = leer_historial(s, [ids[0]], DIA, DIA + timedelta(days=1))
    assert [(h.fecha_local, h.unidades_vendidas) for h in historial] == [(DIA, 2)]

    # FUN-001: la cobertura del cierre compara solo canales que van al historial (la venta TIENDA no la baja).
    from app.modules.informes.indicadores import historial_operativo
    with sesiones() as s:
        kpi = historial_operativo(s, DIA, DIA)
    assert kpi == {"unidades_en_tickets": 2, "unidades_cerradas_al_historial": 2, "cobertura_cierre_pct": 100.0}

    repetido = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).json()["datos"]
    assert repetido["repetido"] and repetido["cierre_id"] == datos["cierre_id"]
    with sesiones() as s:
        assert s.scalar(select(func.count()).select_from(RevisionVenta)) == 1

    # Anular después del cierre: un nuevo cierre crea otra revisión y conserva la anterior.
    anulada = c.post(f"/api/v1/ventas/tickets/{ticket['id']}/anular", headers=admin, json={
        "clave_idempotencia": "anular-cierre-001", "motivo": "Venta duplicada en caja", "mercancia_no_entregada": True})
    assert anulada.status_code == 200, anulada.text
    segundo = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).json()["datos"]
    # Sin tickets de caja confirmados el producto pasa a 0; la venta TIENDA sigue sin contarse.
    assert segundo["actualizadas"] == 1 and segundo["unidades"] == 0
    venta_dia = fila(sesiones, ids[0])
    assert venta_dia.unidades_vendidas == 0 and venta_dia.revision_actual == 2
    with sesiones() as s:
        revisiones = s.scalars(select(RevisionVenta.unidades_vendidas).order_by(RevisionVenta.numero_revision)).all()
    assert revisiones == [2, 0]

    lista = c.get(RUTA, headers=op).json()
    assert lista["metadatos"]["hoy"] == DIA.isoformat() and [x["unidades"] for x in lista["datos"]] == [0, 2]


def test_no_sobrescribe_historial_importado_ni_cierra_el_futuro(escenario):
    (c, sesiones, admin, op, ids), _, _, _ = escenario
    with sesiones.begin() as s:
        imp = ImportacionVenta(origen="QA", clave_importacion="historial-qa", huella_contenido="x" * 64,
                               filas_aceptadas=1, estado="COMPLETADA")
        s.add(imp); s.flush()
        v = VentaDiaria(producto_id=ids[0], fecha_local=DIA, unidades_vendidas=40, importacion_id=imp.id, revision_actual=1)
        s.add(v); s.flush()
        s.add(RevisionVenta(venta_id=v.id, numero_revision=1, unidades_vendidas=40, origen_cambio="IMPORTACION",
                            motivo="Historial", importacion_id=imp.id))
    venta_presencial(c, op, ids[0], 2, "venta-conflicto-001")
    r = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).json()["datos"]
    assert r["creadas"] == 0 and r["conflictos"][0]["unidades_historial"] == 40
    assert fila(sesiones, ids[0]).unidades_vendidas == 40

    futuro = c.post(RUTA, headers=admin, json={"fecha": (DIA + timedelta(days=1)).isoformat(), "jornada_terminada": True})
    assert futuro.status_code == 422


def test_cierre_automatico_del_dia_anterior(escenario, monkeypatch):
    (c, sesiones, admin, op, ids), _, _, _ = escenario
    venta_presencial(c, op, ids[0], 3, "venta-automatica-001")
    with sesiones.begin() as s:
        assert cierre.cerrar_dia_anterior(s, instante=HOY).creadas == 0  # Ayer no hubo ventas.
    with sesiones.begin() as s:
        resultado = cierre.cerrar_dia_anterior(s, instante=HOY + timedelta(days=1))
    assert resultado.fecha == DIA and resultado.creadas == 1
    assert fila(sesiones, ids[0]).unidades_vendidas == 3


def test_cierre_evalua_el_pronostico_del_dia_y_alimenta_el_control_de_desviacion(escenario, monkeypatch):
    from app.modules.automatizaciones.modelos import EjecucionAutomatizacion
    from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, Pronostico
    (c, sesiones, admin, op, ids), _, _, _ = escenario
    with sesiones.begin() as s:
        origen = EjecucionAutomatizacion(tipo="GENERAR_PROPUESTA", clave_idempotencia="plan-del-dia-qa",
                                         huella_entrada="a" * 64, datos_entrada_json={}, estado="COMPLETADA")
        modelo = ArtefactoModelo(version_modelo="qa-cierre", ruta_local="qa", sha256="b" * 64,
                                 huella_datos_entrenamiento="c" * 64, fecha_corte_entrenamiento=date(2026, 9, 30),
                                 particion_json={"inicio_prueba": "2026-09-01", "fin_prueba": "2026-09-30"}, estado="LISTO_DEMO")
        s.add_all([origen, modelo]); s.flush()
        corrida = CorridaPronostico(ejecucion_id=origen.id, modelo_id=modelo.id, tipo="DEMO_PROGRAMADA",
                                    clave_ejecucion="corrida-cierre-qa", huella_datos_entrada="d" * 64,
                                    fecha_objetivo=DIA, estado="COMPLETADA")
        s.add(corrida); s.flush()
        s.add(Pronostico(corrida_id=corrida.id, producto_id=ids[0], estado="DISPONIBLE", cantidad_pronosticada=1))
        corrida_id = corrida.id
    venta_presencial(c, op, ids[0], 3, "venta-evaluada-001")
    r = c.post(RUTA, headers=admin, json={"fecha": DIA.isoformat(), "jornada_terminada": True}).json()["datos"]
    assert len(r["evaluaciones"]) == 1
    with sesiones() as s:
        tarea = s.get(EjecucionAutomatizacion, r["evaluaciones"][0])
    assert tarea.tipo == "EVALUAR_PRONOSTICO" and tarea.estado == "PENDIENTE"
    assert tarea.datos_entrada_json["corrida_id"] == corrida_id

    # El worker ejecuta la evaluación: 1 prevista frente a 3 vendidas (WAPE 66,67 %) abre el aviso.
    from app.modules.operaciones.modelos import AvisoOperacion
    from app.modules.pronosticos.manejadores import evaluacion_programada
    from app.workers.tasks.manejadores import ContextoEjecucion
    monkeypatch.setenv("DESVIACION_MIN_PARES", "1")
    with sesiones.begin() as s:
        salida = evaluacion_programada(s, ContextoEjecucion(tarea.id, tarea.tipo, tarea.clave_idempotencia,
                                                             tarea.datos_entrada_json))
    assert salida["evaluaciones_nuevas"] == 1
    assert salida["control_desviacion"]["control"] == "DESVIACION" and salida["control_desviacion"]["wape"] == 66.67
    with sesiones() as s:
        aviso = s.scalar(select(AvisoOperacion))
    assert aviso.datos["accion"] == "REENTRENAR" and aviso.datos["corrida_id"] == corrida_id
