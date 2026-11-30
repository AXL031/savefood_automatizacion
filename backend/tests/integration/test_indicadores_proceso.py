"""Indicadores AS-IS / TO-BE calculados en vivo: pronóstico frente a la regla manual, control y merma."""
from datetime import date, datetime, timedelta, timezone

from test_entradas_productos import HOY, inv, cliente  # noqa: F401  (fixtures reutilizadas)
from app.modules.desperdicio import servicio as desperdicio
from app.modules.operaciones.servicio import aviso

RUTA = "/api/v1/informes/indicadores"
DIA = HOY.date()


def _evaluacion(sesiones, ids):
    """Dos productos evaluados el DIA: el modelo acierta más que repetir la semana anterior."""
    from app.modules.automatizaciones.modelos import EjecucionAutomatizacion, IntentoAutomatizacion
    from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, EvaluacionPronostico, Pronostico
    from app.modules.ventas.modelos import ImportacionVenta, RevisionVenta, VentaDiaria
    with sesiones.begin() as s:
        imp = ImportacionVenta(origen="QA", clave_importacion="indicadores-qa", huella_contenido="i" * 64,
                               filas_aceptadas=4, estado="COMPLETADA")
        e = EjecucionAutomatizacion(tipo="GENERAR_PROPUESTA", clave_idempotencia="indicadores-plan", huella_entrada="a" * 64,
                                    datos_entrada_json={}, estado="COMPLETADA",
                                    inicio_en=HOY, fin_en=HOY + timedelta(seconds=12))
        fallida = EjecucionAutomatizacion(tipo="EVALUAR_PRONOSTICO", clave_idempotencia="indicadores-falla", huella_entrada="f" * 64,
                                          datos_entrada_json={}, estado="FALLIDA", inicio_en=HOY, fin_en=HOY)
        m = ArtefactoModelo(version_modelo="qa-indicadores", ruta_local="qa", sha256="b" * 64, huella_datos_entrenamiento="c" * 64,
                            fecha_corte_entrenamiento=date(2026, 9, 30), particion_json={}, estado="LISTO_DEMO")
        s.add_all([imp, e, fallida, m]); s.flush()
        s.add_all([IntentoAutomatizacion(ejecucion_id=fallida.id, numero_intento=n, inicio_en=HOY, fin_en=HOY, estado="FALLIDA")
                   for n in (1, 2, 3)])
        c = CorridaPronostico(ejecucion_id=e.id, modelo_id=m.id, tipo="DEMO_PROGRAMADA", clave_ejecucion="indicadores-qa",
                              huella_datos_entrada="d" * 64, fecha_objetivo=DIA, estado="COMPLETADA")
        s.add(c); s.flush()
        # (producto, venta hace 7 días, pronóstico, venta real)
        for producto_id, hace_7, previsto, real in [(ids[0], 20, 11, 10), (ids[1], 4, 9, 10)]:
            anterior = VentaDiaria(producto_id=producto_id, fecha_local=DIA - timedelta(days=7), unidades_vendidas=hace_7,
                                   importacion_id=imp.id, revision_actual=1)
            dia = VentaDiaria(producto_id=producto_id, fecha_local=DIA, unidades_vendidas=real,
                              importacion_id=imp.id, revision_actual=1)
            s.add_all([anterior, dia]); s.flush()
            r = RevisionVenta(venta_id=dia.id, numero_revision=1, unidades_vendidas=real, origen_cambio="IMPORTACION",
                              motivo="QA", importacion_id=imp.id)
            p = Pronostico(corrida_id=c.id, producto_id=producto_id, cantidad_pronosticada=previsto, estado="DISPONIBLE")
            s.add_all([r, p]); s.flush()
            s.add(EvaluacionPronostico(ejecucion_id=e.id, corrida_id=c.id, pronostico_id=p.id, revision_venta_id=r.id,
                                       producto_id=producto_id, cantidad_pronosticada=previsto, unidades_reales=real,
                                       error_absoluto=abs(real - previsto)))
        aviso(s, "tarea-fallida:99", "Falló la evaluación del pronóstico", {})


def test_indicadores_comparan_modelo_y_regla_manual(inv, monkeypatch):
    monkeypatch.setattr(desperdicio, "ahora", lambda: HOY)
    c, sesiones, admin, op, ids = inv
    _evaluacion(sesiones, ids)
    assert c.post("/api/v1/desperdicio/revisar-vencidos", headers=admin).status_code == 200

    assert c.get(RUTA, headers=op).json()["datos"]["periodo"]["hasta"] == DIA.isoformat()
    # Ejecuciones y avisos se fechan con el reloj real; el período cubre desde el escenario hasta hoy.
    manana = (datetime.now(timezone.utc) + timedelta(days=1)).date()
    r = c.get(f"{RUTA}?desde=2026-10-01&hasta={manana.isoformat()}", headers=op)
    assert r.status_code == 200, r.text
    d = r.json()["datos"]

    p = d["pronostico"]
    assert p["pares"] == 2 and p["pares_con_linea_base"] == 2
    # Modelo: |10-11| + |10-9| = 2 sobre 20 → 10 %. Regla manual: |10-20| + |10-4| = 16 → 80 %.
    assert p["modelo"]["wape_pct"] == 10.0 and p["linea_base"]["wape_pct"] == 80.0 and p["mejora_wape_puntos"] == 70.0
    assert p["linea_base"]["unidades_faltantes"] == 6 and p["linea_base"]["unidades_sobrantes"] == 10

    a = d["automatizacion"]
    assert a["ejecuciones"] == 2 and a["completadas"] == 1 and a["fallidas"] == 1 and a["tasa_exito_pct"] == 50.0
    assert a["con_reintento"] == 1 and a["duracion_mediana_s"] == 12.0

    assert d["control"]["fallos_definitivos"] == {"total": 1, "resueltos": 0}
    assert d["control"]["merma"]["total"] == 1
    assert d["merma"]["unidades_producto"] == 4 and d["merma"]["valor_estimado"] == "10.00"
    assert d["riesgo_excedente_actual"]["productos"] == 0
    assert c.get(RUTA + "?desde=2026-10-29&hasta=2026-10-28", headers=op).status_code == 422
    assert c.get(RUTA).status_code == 401
