"""Pruebas de integración del simulador de operación continua."""
import random
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.base_datos import obtener_sesion
from app.modules.automatizaciones.modelos import ProgramacionDemo
from app.modules.automatizaciones.servicio import crear_o_recuperar_ejecucion
from app.modules.comercio.modelos import PublicacionProducto
from app.modules.planificacion.modelos import ElementoPlan, PlanProduccion
from app.modules.planificacion.servicio import generar_plan
from app.modules.productos.modelos import Producto
from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, Pronostico
from app.modules.pronosticos.servicio import fecha_pronosticable
from app.modules.simulacion import servicio
from app.modules.ventas.modelos import ImportacionVenta, VentaDiaria
from app.modules.ventas.modelos_caja import LineaTicketVenta, PrecioVenta, TicketVenta
from test_api_inicializacion_ventas import FECHAS, archivos, cabecera, cliente, token


@pytest.fixture
def entorno(cliente):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    operador = cabecera(token(cliente, "operador@example.com", "clave-segura-operador"))
    carga = cliente.post(
        "/api/v1/inicializacion/confirmar",
        headers=admin,
        data={**FECHAS, "clave_importacion": "sim-test-carga"},
        files=archivos(),
    )
    assert carga.status_code == 201, carga.text
    with contextmanager(cliente.app.dependency_overrides[obtener_sesion])() as sesion:
        sesiones = sessionmaker(bind=sesion.get_bind(), expire_on_commit=False)
    with sesiones.begin() as s:
        productos = {p.codigo: p.id for p in s.scalars(select(Producto))}
    return cliente, sesiones, admin, operador, productos


def test_simulacion_deshabilitada_rechaza_cambios(entorno, monkeypatch):
    monkeypatch.delenv("SIMULACION_HABILITADA", raising=False)
    http, _, admin, _, _ = entorno

    est = http.get("/api/v1/simulacion/estado", headers=admin)
    assert est.status_code == 200
    assert est.json()["datos"]["habilitada"] is False

    patch = http.patch("/api/v1/simulacion", headers=admin, json={"pausada": True})
    assert patch.status_code == 409
    assert patch.json()["error"]["codigo"] == "SIMULACION_DESHABILITADA"

    post = http.post("/api/v1/simulacion/ejecutar", headers=admin)
    assert post.status_code == 409


def test_operacion_continua_permite_fechas_posteriores_a_fin_prueba(entorno, monkeypatch):
    _, sesiones, _, _, _ = entorno
    with sesiones.begin() as s:
        modelo = ArtefactoModelo(
            version_modelo="sim-v1",
            ruta_local="sim",
            sha256="a" * 64,
            huella_datos_entrenamiento="b" * 64,
            fecha_corte_entrenamiento=date(2022, 6, 30),
            particion_json={"inicio_prueba": "2022-07-01", "fin_prueba": "2022-08-31"},
            estado="LISTO_DEMO",
        )
        s.add(modelo)
        s.flush()
        monkeypatch.setenv("PRONOSTICO_OPERACION_CONTINUA", "0")
        assert fecha_pronosticable(modelo, date(2022, 8, 15)) is True
        assert fecha_pronosticable(modelo, date(2022, 9, 1)) is False
        assert fecha_pronosticable(modelo, date(2022, 6, 30)) is False

        monkeypatch.setenv("PRONOSTICO_OPERACION_CONTINUA", "1")
        assert fecha_pronosticable(modelo, date(2022, 9, 1)) is True
        assert fecha_pronosticable(modelo, date(2026, 11, 29)) is True
        assert fecha_pronosticable(modelo, date(2022, 6, 30)) is False


def test_asegurar_base_y_historial_rellena_hasta_ayer(entorno, monkeypatch):
    monkeypatch.setenv("SIMULACION_HABILITADA", "1")
    _, sesiones, _, _, productos = entorno

    with sesiones.begin() as s:
        ultimo = s.scalar(select(func.max(VentaDiaria.fecha_local)))
        existentes = set(
            s.scalars(select(VentaDiaria.fecha_local).where(VentaDiaria.producto_id == productos["baguette"]))
        )
        imp = ImportacionVenta(
            origen="QA",
            clave_importacion="qa-semanas",
            huella_contenido="q" * 64,
            filas_aceptadas=28,
            estado="COMPLETADA",
        )
        s.add(imp)
        s.flush()
        for atras in range(0, 28):
            dia = ultimo - timedelta(days=atras)
            if dia not in existentes:
                s.add(
                    VentaDiaria(
                        producto_id=productos["baguette"],
                        fecha_local=dia,
                        unidades_vendidas=12,
                        importacion_id=imp.id,
                        revision_actual=1,
                    )
                )

    instante = datetime.combine(ultimo + timedelta(days=4), time(15, 0), tzinfo=timezone.utc)
    with sesiones.begin() as s:
        res_base = servicio.asegurar_base(s)
        assert res_base["precios"] == len(productos)
        assert res_base["fichas"] == len(productos)
        assert s.scalar(select(func.count()).select_from(PrecioVenta)) == len(productos)
        assert s.scalar(select(func.count()).select_from(PublicacionProducto)) == len(productos)

        res_hist = servicio.asegurar_historial(s, instante)
        ayer_esperado = (ultimo + timedelta(days=3)).isoformat()
        assert res_hist["hasta"] == ayer_esperado
        assert len(res_hist["simulados"]) == 3

        # Idempotente en segunda ejecución
        res_hist2 = servicio.asegurar_historial(s, instante)
        assert res_hist2["simulados"] == []
        assert res_hist2["hasta"] == ayer_esperado


def test_asegurar_plan_produccion_y_ventas_en_vivo(entorno, monkeypatch):
    monkeypatch.setenv("SIMULACION_HABILITADA", "1")
    monkeypatch.setenv("PRONOSTICO_OPERACION_CONTINUA", "1")
    _, sesiones, _, _, productos = entorno

    hoy_local = datetime.now(ZoneInfo("America/Lima")).date()
    instante = datetime.combine(hoy_local, time(12, 30), tzinfo=ZoneInfo("America/Lima")).astimezone(timezone.utc)

    with sesiones.begin() as s:
        servicio.asegurar_base(s)
        tarea = crear_o_recuperar_ejecucion(s, "GENERAR_PROPUESTA", "sim-test-plan", {})
        modelo = ArtefactoModelo(
            version_modelo="sim-v1",
            ruta_local="sim",
            sha256="a" * 64,
            huella_datos_entrenamiento="b" * 64,
            fecha_corte_entrenamiento=date(2022, 6, 30),
            particion_json={"inicio_prueba": "2022-07-01", "fin_prueba": "2022-08-31"},
            estado="LISTO_DEMO",
        )
        s.add(modelo)
        s.flush()
        corrida = CorridaPronostico(
            ejecucion_id=tarea.id,
            modelo_id=modelo.id,
            tipo="DEMO_PROGRAMADA",
            clave_ejecucion="sim-test-plan",
            huella_datos_entrada="c" * 64,
            fecha_objetivo=hoy_local,
            estado="COMPLETADA",
        )
        s.add(corrida)
        s.flush()
        for codigo, cant in (("baguette", 25), ("croissant", 18), ("banette", 12)):
            if codigo in productos:
                s.add(
                    Pronostico(
                        corrida_id=corrida.id,
                        producto_id=productos[codigo],
                        estado="DISPONIBLE",
                        cantidad_pronosticada=cant,
                    )
                )
        s.flush()
        plan = generar_plan(s, corrida_id=corrida.id, clave_ejecucion="sim-test-plan")
        assert plan.id is not None

        res_prod = servicio.asegurar_produccion(s, instante)
        assert res_prod["plan_id"] == plan.id
        assert len(res_prod["produccion"]) >= 1

        # Segunda vez ya no produce nada porque está completo
        res_prod2 = servicio.asegurar_produccion(s, instante)
        assert res_prod2["produccion"] == []

    monkeypatch.setattr(servicio, "PROPORCION_TIENDA", 0.5)
    res_ventas = servicio.vender(sesiones, instante, random.Random(42))
    assert res_ventas["tickets"] >= 1
    assert res_ventas["unidades"] >= 1
    assert res_ventas["errores"] == 0

    with sesiones() as s:
        resumen = servicio.resumen(s, instante)
        assert resumen["habilitada"] is True
        assert sum(resumen["tickets_hoy"].values()) >= 1
        assert Decimal(resumen["ingresos_hoy"]) > 0


def test_ajustar_pausa_e_intensidad_y_permisos(entorno, monkeypatch):
    monkeypatch.setenv("SIMULACION_HABILITADA", "1")
    http, sesiones, admin, operador, _ = entorno

    assert http.patch("/api/v1/simulacion", headers=operador, json={"pausada": True}).status_code == 403

    r1 = http.patch("/api/v1/simulacion", headers=admin, json={"pausada": True, "intensidad": "1.50"})
    assert r1.status_code == 200
    assert r1.json()["datos"]["pausada"] is True
    assert r1.json()["datos"]["intensidad"] == "1.50"

    v = servicio.vender(sesiones)
    assert v["pausada"] is True
    assert v["tickets"] == 0

    r2 = http.patch("/api/v1/simulacion", headers=admin, json={"pausada": False})
    assert r2.status_code == 200
    assert r2.json()["datos"]["pausada"] is False


def test_clave_publica_solo_con_web_local(entorno, monkeypatch):
    """ARQ-008: la clave versionada no crea cuenta si la web se publica fuera del equipo."""
    monkeypatch.delenv("SIMULACION_ADMIN_CORREO", raising=False)
    monkeypatch.delenv("SIMULACION_ADMIN_CLAVE", raising=False)
    monkeypatch.setenv("SIMULACION_HABILITADA", "1")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://foodsave.example.com")
    _, sesiones, _, _, _ = entorno
    with sesiones.begin() as s:
        assert servicio.administrador_demo(s) is False
    monkeypatch.setenv("SIMULACION_ADMIN_CLAVE", "otra-clave-larga-de-demo-2026")
    with sesiones.begin() as s:
        assert servicio.administrador_demo(s) is True


def test_administrador_fijo_por_defecto_puede_iniciar_sesion(entorno, monkeypatch):
    monkeypatch.delenv("SIMULACION_ADMIN_CORREO", raising=False)
    monkeypatch.delenv("SIMULACION_ADMIN_CLAVE", raising=False)
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    http, sesiones, _, _, _ = entorno

    # Fuera de la demostración nunca se crea la cuenta de clave pública.
    monkeypatch.setenv("SIMULACION_HABILITADA", "0")
    with sesiones.begin() as s:
        assert servicio.administrador_demo(s) is False
    monkeypatch.setenv("SIMULACION_HABILITADA", "1")
    with sesiones.begin() as s:
        assert servicio.administrador_demo(s) is True
        assert servicio.administrador_demo(s) is False

    login = http.post(
        "/api/v1/autenticacion/iniciar-sesion",
        json={"correo": servicio.ADMIN_CORREO_DEFECTO, "contrasena": servicio.ADMIN_CLAVE_DEFECTO},
    )
    assert login.status_code == 200, login.text
    perfil = http.get(
        "/api/v1/autenticacion/mi-perfil",
        headers={"Authorization": f"Bearer {login.json()['datos']['token_acceso']}"},
    )
    assert perfil.status_code == 200
    assert perfil.json()["datos"]["rol"] == "ADMINISTRADOR"
