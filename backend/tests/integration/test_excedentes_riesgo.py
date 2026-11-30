"""Riesgo de excedente: simulación FEFO, fuentes de demanda y avisos preventivos."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from test_entradas_productos import HOY, cuerpo, inv, cliente  # noqa: F401  (fixtures reutilizadas)
from app.modules.desperdicio import servicio as desperdicio
from app.modules.excedentes.servicio import LoteRiesgo, simular_fefo
from app.modules.operaciones.modelos import AvisoOperacion
from app.modules.ventas.modelos import ImportacionVenta, VentaDiaria

RUTA = "/api/v1/excedentes"
DIA = HOY.date()


def test_simulacion_fefo_vende_primero_el_lote_que_vence_antes():
    lotes = [LoteRiesgo(2, "TARDE", 10, DIA + timedelta(days=2), 2),
             LoteRiesgo(1, "HOY", 8, DIA, 0)]
    simular_fefo(lotes, Decimal(5))
    # Día 0: 5 del lote HOY (quedan 3 que vencen). Días 1 y 2: 10 del lote TARDE.
    assert {l.codigo_lote: l.excedente_esperado for l in lotes} == {"HOY": 3, "TARDE": 0}


def _historial(sesiones, producto_id, unidades_por_dia):
    with sesiones.begin() as s:
        imp = ImportacionVenta(origen="QA", clave_importacion="riesgo-qa", huella_contenido="r" * 64,
                               filas_aceptadas=len(unidades_por_dia), estado="COMPLETADA")
        s.add(imp); s.flush()
        for atras, unidades in enumerate(unidades_por_dia, start=1):
            s.add(VentaDiaria(producto_id=producto_id, fecha_local=DIA - timedelta(days=atras),
                              unidades_vendidas=unidades, importacion_id=imp.id, revision_actual=1))


def _pronostico(sesiones, producto_id, cantidad):
    from app.modules.automatizaciones.modelos import EjecucionAutomatizacion
    from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, Pronostico
    with sesiones.begin() as s:
        e = EjecucionAutomatizacion(tipo="GENERAR_PROPUESTA", clave_idempotencia="riesgo-corrida", huella_entrada="a" * 64,
                                    datos_entrada_json={}, estado="COMPLETADA")
        m = ArtefactoModelo(version_modelo="qa-riesgo", ruta_local="qa", sha256="b" * 64, huella_datos_entrenamiento="c" * 64,
                            fecha_corte_entrenamiento=date(2026, 9, 30), particion_json={}, estado="LISTO_DEMO")
        s.add_all([e, m]); s.flush()
        c = CorridaPronostico(ejecucion_id=e.id, modelo_id=m.id, tipo="DEMO_PROGRAMADA", clave_ejecucion="riesgo-qa",
                              huella_datos_entrada="d" * 64, fecha_objetivo=DIA, estado="COMPLETADA")
        s.add(c); s.flush()
        s.add(Pronostico(corrida_id=c.id, producto_id=producto_id, cantidad_pronosticada=cantidad, estado="DISPONIBLE"))


def test_riesgo_por_producto_con_pronostico_historial_y_avisos(inv, monkeypatch):
    monkeypatch.setattr(desperdicio, "ahora", lambda: HOY)
    c, sesiones, admin, op, ids = inv
    assert c.post("/api/v1/inventario/entradas-productos", headers=admin, json=cuerpo(inv)).status_code == 201
    # Pan: 35 u. vendibles hasta mañana; vende ~10 u./día según el historial → sobran 15.
    _historial(sesiones, ids[0], [10, 12, 8])
    # Croissant: 20 u.; el pronóstico del día dice 12 → se venden antes del límite.
    _pronostico(sesiones, ids[1], 12)

    r = c.get(RUTA + "/riesgo", headers=op)
    assert r.status_code == 200, r.text
    cuerpo_r = r.json()
    por_id = {x["producto_id"]: x for x in cuerpo_r["datos"]}
    pan, croissant = por_id[ids[0]], por_id[ids[1]]
    assert pan["stock_vendible"] == 35 and pan["fuente_demanda"] == "PROMEDIO_HISTORIAL_7_DIAS"
    assert pan["demanda_diaria"] == "10.00" and pan["excedente_esperado"] == 15 and pan["nivel"] == "ALTO"
    assert "HISTORICO" not in {l["codigo_lote"] for l in pan["lotes"]}  # El lote vencido es merma, no stock.
    assert croissant["fuente_demanda"] == "PRONOSTICO" and croissant["nivel"] == "BAJO"
    assert cuerpo_r["datos"][0]["producto_id"] == ids[0]  # ALTO primero.
    assert cuerpo_r["metadatos"]["por_nivel"]["ALTO"] == 1 and cuerpo_r["metadatos"]["excedente_esperado_total"] == 15

    assert c.post(RUTA + "/revisar", headers=op).status_code == 403
    primera = c.post(RUTA + "/revisar", headers=admin).json()["datos"]
    assert len(primera["avisos"]) == 1
    assert c.post(RUTA + "/revisar", headers=admin).json()["datos"]["avisos"] == []
    with sesiones() as s:
        aviso = s.scalar(select(AvisoOperacion).where(AvisoOperacion.clave.like("excedente:%")))
        assert aviso.titulo == "Riesgo de excedente · Pan de prueba"
        assert "Excedente esperado: 15 u." in aviso.datos["descripcion"]
        assert s.scalar(select(func.count()).select_from(AvisoOperacion)) == 1


def test_sin_demanda_conocida_el_riesgo_es_desconocido(inv, monkeypatch):
    monkeypatch.setattr(desperdicio, "ahora", lambda: HOY)
    c, _, admin, op, ids = inv
    assert c.post("/api/v1/inventario/entradas-productos", headers=admin, json=cuerpo(inv)).status_code == 201
    datos = c.get(RUTA + "/riesgo", headers=op).json()["datos"]
    assert {x["nivel"] for x in datos} == {"DESCONOCIDO"}
    assert all(x["excedente_esperado"] is None for x in datos)
