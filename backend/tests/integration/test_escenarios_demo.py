"""Escenarios obligatorios de la sustentación, de punta a punta y con Telegram aislado.

Escenario A · ENTRADA → PROCESAMIENTO → DECISIÓN → ACCIÓN → SALIDA → VERIFICACIÓN
Escenario B · ERROR/EVENTO → DETECCIÓN → DECISIÓN → ACCIÓN CORRECTIVA → REGISTRO/NOTIFICACIÓN

Cada paso deja una prueba verificable en la base o en la API; ningún mensaje sale a la red.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from test_api_inicializacion_ventas import cliente  # noqa: F401
from test_planificacion_m02 import escenario, saldos, solicitar  # noqa: F401
from test_compras_l02 import compra, generar  # noqa: F401
from test_aprobacion_envio_l03 import TelegramEnvio, aprobar, publicar
from app.integrations.proveedores import telegram as canal
from app.modules.automatizaciones.avisos import avisar_fallo_definitivo
from app.modules.automatizaciones.modelos import EjecucionAutomatizacion, IntentoAutomatizacion
from app.modules.compras.envios import ejecutar_envio
from app.modules.notificaciones import servicio as notificaciones
from app.modules.notificaciones.modelos import NotificacionExterna
from app.modules.operaciones.modelos import AvisoOperacion
from app.modules.proveedores.servicio import ServicioProveedores


def test_escenario_a_funcionamiento_normal(compra):
    entorno = compra[0]
    http, sesiones, admin, operador, _, ids = entorno
    stock = saldos(sesiones)

    # ENTRADA + PROCESAMIENTO: pronóstico, stock y recetas → plan con faltantes calculados.
    plan = solicitar(entorno).json()["datos"]
    linea = next(l for l in plan["elementos"] if l["producto_id"] == ids["baguette"])
    assert linea["cantidad_producir"] == 6
    # DECISIÓN: hay faltantes y proveedor válido → propuesta GENERADA con un pedido.
    propuesta = generar(entorno, plan["id"]).json()["datos"]
    assert propuesta["estado"] == "GENERADA" and len(propuesta["pedidos"]) == 1
    pedido = propuesta["pedidos"][0]
    assert pedido["estado"] == "PENDIENTE_APROBACION"
    # ACCIÓN: el administrador aprueba; el worker envía por Telegram (transporte aislado).
    assert aprobar(entorno, pedido).status_code == 202
    tareas, _ = publicar(sesiones)
    fake = TelegramEnvio(sesiones)
    assert ejecutar_envio(*tareas[0], sesiones=sesiones, cliente=fake)["estado"] == "ENVIADO"
    # SALIDA: el pedido queda ENVIADO con el message_id de Telegram.
    final = http.get(f'/api/v1/pedidos/{pedido["id"]}', headers=operador).json()["datos"]
    assert final["estado"] == "ENVIADO" and final["envio"]["message_id"] == 987
    # VERIFICACIÓN: un solo mensaje, ningún cambio de stock por planificar o pedir, y el indicador lo refleja.
    assert len(fake.llamadas) == 1 and saldos(sesiones) == stock
    assert ejecutar_envio(*tareas[0], sesiones=sesiones, cliente=fake)["estado"] == "OMITIDO"
    hoy = datetime.now(timezone.utc).date()
    rango = f"desde={(hoy - timedelta(days=1)).isoformat()}&hasta={(hoy + timedelta(days=1)).isoformat()}"
    indicadores = http.get(f"/api/v1/informes/indicadores?{rango}", headers=operador).json()["datos"]
    assert indicadores["compras"]["enviados"] == 1 and indicadores["compras"]["aprobacion_a_envio_mediana_s"] is not None
    cumplimiento = http.get("/api/v1/produccion/cumplimiento?desde=2022-08-24&hasta=2022-08-24", headers=operador).json()["datos"]
    assert cumplimiento["planes"] == 1 and cumplimiento["planificado"] >= 6


def test_escenario_b_proveedor_invalido_bloquea_y_se_corrige(compra):
    entorno, proveedor_id, _, _ = compra
    http, sesiones, admin, _, _, _ = entorno
    # ERROR: el único proveedor del insumo está desactivado.
    with sesiones.begin() as s:
        ServicioProveedores(s).cambiar_estado(proveedor_id, False)
    plan = solicitar(entorno).json()["datos"]
    # DETECCIÓN + DECISIÓN: la validación global bloquea la compra, pero conserva el plan y explica la causa.
    bloqueada = generar(entorno, plan["id"]).json()["datos"]
    assert bloqueada["estado"] == "BLOQUEADA" and bloqueada["pedidos"] == [] and bloqueada["incidencias"]
    assert http.get(f'/api/v1/planes/{plan["id"]}', headers=admin).status_code == 200
    # ACCIÓN CORRECTIVA: reactivar el proveedor, cancelar la propuesta bloqueada y generar de nuevo.
    with sesiones.begin() as s:
        ServicioProveedores(s).cambiar_estado(proveedor_id, True)
    cancelada = http.post(f'/api/v1/compras/propuestas/{bloqueada["id"]}/cancelar', headers=admin,
                          json={"motivo": "Proveedor reactivado"})
    assert cancelada.status_code == 200 and cancelada.json()["datos"]["estado"] == "CANCELADA"
    nuevo = solicitar(entorno, "plan-corregido").json()["datos"]
    corregida = generar(entorno, nuevo["id"])
    # REGISTRO: ambas propuestas quedan en el historial con su estado.
    assert corregida.status_code == 201 and corregida.json()["datos"]["estado"] == "GENERADA"


def test_escenario_b_envio_incierto_y_fallo_definitivo_avisan(compra):
    entorno = compra[0]
    http, sesiones, admin, operador, _, _ = entorno
    plan = solicitar(entorno).json()["datos"]
    pedido = generar(entorno, plan["id"]).json()["datos"]["pedidos"][0]
    assert aprobar(entorno, pedido).status_code == 202
    tareas, _ = publicar(sesiones)
    # ERROR: Telegram no confirma (timeout). DETECCIÓN: el intento estaba ENVIANDO y no hay message_id.
    incierto = TelegramEnvio(sesiones, resultado=canal.ResultadoEnvio("PENDIENTE_VERIFICACION", "TELEGRAM_SIN_CONEXION",
                                                                      "No se pudo confirmar el resultado de Telegram."))
    ejecutar_envio(*tareas[0], sesiones=sesiones, cliente=incierto)
    estado = http.get(f'/api/v1/pedidos/{pedido["id"]}', headers=operador).json()["datos"]["estado"]
    # DECISIÓN: no reenviar a ciegas (podría duplicar el pedido al proveedor).
    assert estado == "PENDIENTE_VERIFICACION" and publicar(sesiones)[0] == [] and len(incierto.llamadas) == 1

    # ERROR: una tarea en segundo plano agota sus reintentos → aviso en la bandeja → reenvío al administrador.
    assert http.put("/api/v1/notificaciones/configuracion", headers=admin, json={
        "telegram_habilitado": True, "telegram_chat_id": "555", "correo_habilitado": False,
        "correo_destino": None, "tipos": ["tarea-fallida:"]}).status_code == 200
    with sesiones.begin() as s:
        ahora = datetime.now(timezone.utc)
        e = EjecucionAutomatizacion(tipo="GENERAR_PROPUESTA", clave_idempotencia="escenario-b-falla", huella_entrada="e" * 64,
                                    datos_entrada_json={}, estado="FALLIDA", mensaje_error="Falta receta vigente.")
        s.add(e); s.flush()
        s.add_all([IntentoAutomatizacion(ejecucion_id=e.id, numero_intento=n, inicio_en=ahora, fin_en=ahora, estado="FALLIDA")
                   for n in (1, 2, 3)])
        aviso_id = avisar_fallo_definitivo(s, e).id
    enviados = []
    resultado = notificaciones.procesar(sesiones, {"TELEGRAM": lambda d, t: enviados.append((d, t)) or
                                                   notificaciones.Resultado("ENVIADA", message_id=1)})
    # REGISTRO/NOTIFICACIÓN: aviso en la bandeja y mensaje al administrador con su estado guardado.
    assert resultado["enviadas"] == 1 and enviados[0][0] == "555" and "Falló la creación del plan" in enviados[0][1]
    with sesiones() as s:
        assert s.get(AvisoOperacion, aviso_id).datos["ejecucion_id"] == e.id
        assert s.scalar(select(NotificacionExterna.estado).where(NotificacionExterna.aviso_id == aviso_id)) == "ENVIADA"
