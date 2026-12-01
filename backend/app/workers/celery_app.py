import os

from celery import Celery

redis_url = os.environ["REDIS_URL"]
celery_app = Celery("foodsave", broker=redis_url, backend=redis_url)
celery_app.conf.update(
    task_track_started=True,
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=5,
    broker_transport_options={"socket_connect_timeout": 5, "socket_timeout": 5},
    task_publish_retry=False,  # El lease durable gobierna las publicaciones inciertas.
    beat_schedule={
        "control-operativo": {
            "task": "foodsave.control_operativo",
            "schedule": 30.0,
            "options": {"expires": 30},
        },
        "despachar-pedidos-aprobados": {
            "task": "foodsave.despachar_envios_pedidos",
            "schedule": 30.0,
            "options": {"expires": 30},
        },
        "cerrar-jornada-anterior": {
            "task": "foodsave.cerrar_jornada_anterior",
            "schedule": 600.0,
            "options": {"expires": 600},
        },
        "registrar-merma-vencida": {
            "task": "foodsave.registrar_merma_vencida",
            "schedule": 600.0,
            "options": {"expires": 600},
        },
        "revisar-riesgo-excedente": {
            "task": "foodsave.revisar_riesgo_excedente",
            "schedule": 600.0,
            "options": {"expires": 600},
        },
        "notificar-avisos-externos": {
            "task": "foodsave.notificar_avisos_externos",
            "schedule": 30.0,
            "options": {"expires": 30},
        },
        "despachar-programaciones-demo": {
            "task": "foodsave.despachar_pendientes",
            "schedule": 30.0,
            "options": {"expires": 30},
        },
        "simulacion-preparar": {
            "task": "foodsave.simulacion_preparar",
            "schedule": 120.0,
            "options": {"expires": 120},
        },
        "simulacion-vender": {
            "task": "foodsave.simulacion_vender",
            "schedule": 60.0,
            "options": {"expires": 60},
        },
    },
)


@celery_app.task(name="foodsave.despachar_pendientes", ignore_result=True)
def despachar_programaciones_demo():
    from app.workers.motor import despachar_pendientes

    return despachar_pendientes(lambda ejecucion_id, token: ejecutar_automatizacion.delay(ejecucion_id, token))


@celery_app.task(name="foodsave.ejecutar_automatizacion", ignore_result=True)
def ejecutar_automatizacion(ejecucion_id: int, token: str):
    from app.workers.motor import ejecutar

    return ejecutar(ejecucion_id, token)


@celery_app.task(name="foodsave.prueba")
def tarea_prueba(valor: str) -> dict[str, str]:
    return {"resultado": valor}


@celery_app.task(name="foodsave.control_operativo", ignore_result=True)
def control_operativo():
    from app.core.base_datos import SessionLocal
    from app.modules.operaciones.monitoreo import revisar
    with SessionLocal.begin() as sesion:
        return revisar(sesion)


@celery_app.task(name="foodsave.despachar_envios_pedidos", ignore_result=True)
def despachar_envios_pedidos():
    from app.modules.compras.envios import despachar_envios
    return despachar_envios(lambda id_, token: enviar_pedido.delay(id_, token))


@celery_app.task(name="foodsave.enviar_pedido", ignore_result=True)
def enviar_pedido(envio_id: int, token: str):
    from app.modules.compras.envios import ejecutar_envio
    return ejecutar_envio(envio_id, token)


@celery_app.task(name="foodsave.cerrar_jornada_anterior", ignore_result=True)
def cerrar_jornada_anterior():
    """Consolida las ventas de caja del día anterior en el historial del modelo (TIENDA queda fuera, ADR-009)."""
    from app.core.base_datos import SessionLocal
    from app.modules.ventas.cierre import cerrar_dia_anterior
    with SessionLocal.begin() as sesion:
        resultado = cerrar_dia_anterior(sesion)
        return resultado.como_dict() if resultado else None


@celery_app.task(name="foodsave.registrar_merma_vencida", ignore_result=True)
def registrar_merma_vencida():
    """Da de baja como merma el saldo de los lotes vencidos en la fecha operativa."""
    if os.getenv("MERMA_AUTOMATICA", "1") != "1":
        return None
    from app.core.base_datos import SessionLocal
    from app.modules.desperdicio.servicio import registrar_merma_vencida as registrar
    with SessionLocal.begin() as sesion:
        return registrar(sesion).como_dict()


@celery_app.task(name="foodsave.revisar_riesgo_excedente", ignore_result=True)
def revisar_riesgo_excedente():
    """Avisa los productos cuyo stock no alcanzará a venderse antes de su límite."""
    from app.core.base_datos import SessionLocal
    from app.modules.excedentes.servicio import avisar_riesgo_alto
    with SessionLocal.begin() as sesion:
        return avisar_riesgo_alto(sesion)


@celery_app.task(name="foodsave.notificar_avisos_externos", ignore_result=True)
def notificar_avisos_externos():
    """Reenvía al administrador los avisos críticos configurados (Telegram o correo)."""
    from app.core.base_datos import SessionLocal
    from app.modules.notificaciones.servicio import procesar
    return procesar(SessionLocal)


@celery_app.task(name="foodsave.simulacion_preparar", ignore_result=True)
def simulacion_preparar():
    """Prepara carga, precios, historial hasta ayer, plan y producción en la instalación demo."""
    from app.core.base_datos import SessionLocal
    from app.modules.simulacion.servicio import habilitada, preparar
    if not habilitada():
        return None
    return preparar(SessionLocal)


@celery_app.task(name="foodsave.simulacion_vender", ignore_result=True)
def simulacion_vender():
    """Genera ventas en vivo (caja y tienda) en la instalación demo."""
    from app.core.base_datos import SessionLocal
    from app.modules.simulacion.servicio import habilitada, vender
    if not habilitada():
        return None
    return vender(SessionLocal)
