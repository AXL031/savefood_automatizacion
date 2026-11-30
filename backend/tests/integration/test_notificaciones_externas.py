"""Avisos externos: configuración, salida durable, reintentos, envío incierto y conciliación."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from test_api_inicializacion_ventas import cliente, cabecera, token  # noqa: F401
from app.core.base_datos import obtener_sesion
from app.modules.notificaciones import servicio
from app.modules.notificaciones.modelos import NotificacionExterna
from app.modules.operaciones.servicio import aviso

RUTA = "/api/v1/notificaciones"
T0 = datetime(2026, 11, 29, 15, tzinfo=timezone.utc)


@pytest.fixture
def entorno(cliente):
    admin = cabecera(token(cliente, "admin@example.com", "clave-segura-admin"))
    operador = cabecera(token(cliente, "operador@example.com", "clave-segura-operador"))
    with contextmanager(cliente.app.dependency_overrides[obtener_sesion])() as s:
        sesiones = sessionmaker(bind=s.get_bind(), expire_on_commit=False)
    return cliente, sesiones, admin, operador


def config(c, admin, **cambios):
    cuerpo = {"telegram_habilitado": True, "telegram_chat_id": "987654321", "correo_habilitado": False,
              "correo_destino": None, "tipos": list(servicio.TIPOS), **cambios}
    return c.put(RUTA + "/configuracion", headers=admin, json=cuerpo)


class Telegram:
    def __init__(self, *resultados):
        self.resultados, self.llamadas = list(resultados), []

    def __call__(self, destino, texto):
        self.llamadas.append((destino, texto))
        return self.resultados.pop(0)


def estados(sesiones):
    with sesiones() as s:
        return {n.aviso_id: (n.estado, n.intentos) for n in s.scalars(select(NotificacionExterna))}


def test_reenvia_solo_avisos_nuevos_configurados_con_reintento(entorno, monkeypatch):
    c, sesiones, admin, operador = entorno
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with sesiones.begin() as s:
        historico = aviso(s, "tarea-fallida:1", "Falló la creación del plan y las compras", {"descripcion": "Antigua"}).id

    assert config(c, operador).status_code == 403
    assert config(c, admin, telegram_chat_id="no-numerico").status_code == 422
    sin_smtp = config(c, admin, correo_habilitado=True, correo_destino="admin@example.com")
    assert sin_smtp.status_code == 409 and sin_smtp.json()["error"]["codigo"] == "SMTP_NO_CONFIGURADO"
    r = config(c, admin)
    assert r.status_code == 200 and r.json()["datos"]["desde_aviso_id"] == historico

    with sesiones.begin() as s:
        fallo = aviso(s, "tarea-fallida:2", "Falló la creación del plan y las compras",
                      {"descripcion": "Tarea #2 · 3 intento(s).", "enlace": {"href": "/automatizaciones", "texto": "Ver tarea"}}).id
        promocion = aviso(s, "promocion:9", "Promoción sugerida pendiente de aprobación", {}).id

    telegram = Telegram(servicio.Resultado("FALLIDA", "TELEGRAM_RECHAZADO", "Rechazado"),
                        servicio.Resultado("ENVIADA", message_id=77))
    primero = servicio.procesar(sesiones, {"TELEGRAM": telegram}, instante=T0)
    assert primero == {"encolados": 1, "enviadas": 0, "fallidas": 0, "reintentos": 1, "inciertas": 0}
    assert estados(sesiones) == {fallo: ("PENDIENTE", 1)}  # Ni el histórico ni la promoción se reenvían.
    destino, texto = telegram.llamadas[0]
    assert destino == "987654321" and texto.startswith("FoodSave · Falló la creación") and "Ver tarea" in texto

    assert servicio.procesar(sesiones, {"TELEGRAM": telegram}, instante=T0 + timedelta(seconds=30))["enviadas"] == 0
    segundo = servicio.procesar(sesiones, {"TELEGRAM": telegram}, instante=T0 + timedelta(seconds=61))
    assert segundo["enviadas"] == 1 and estados(sesiones) == {fallo: ("ENVIADA", 2)}
    assert promocion not in estados(sesiones)

    lista = c.get(RUTA + "/envios", headers=admin).json()["datos"]
    assert lista[0]["estado"] == "ENVIADA" and lista[0]["message_id"] == 77 and lista[0]["intentos"] == 2


def test_envio_incierto_no_se_repite_y_se_concilia(entorno):
    c, sesiones, admin, _ = entorno
    assert config(c, admin).status_code == 200
    with sesiones.begin() as s:
        a = aviso(s, "desviacion-pronostico:corrida:5", "Desviación del pronóstico", {"descripcion": "WAPE 41,8 %"}).id
    incierto = Telegram(servicio.Resultado("INCIERTO", "TELEGRAM_SIN_CONEXION", "Sin confirmar"))
    assert servicio.procesar(sesiones, {"TELEGRAM": incierto}, instante=T0)["inciertas"] == 1
    assert servicio.procesar(sesiones, {"TELEGRAM": incierto}, instante=T0 + timedelta(hours=1))["enviadas"] == 0
    assert len(incierto.llamadas) == 1 and estados(sesiones)[a] == ("PENDIENTE_VERIFICACION", 1)

    envio = c.get(RUTA + "/envios", headers=admin).json()["datos"][0]["id"]
    r = c.post(f"{RUTA}/envios/{envio}/conciliar", headers=admin, json={"entregado": False})
    assert r.status_code == 200 and r.json()["datos"]["estado"] == "PENDIENTE"
    assert c.post(f"{RUTA}/envios/{envio}/conciliar", headers=admin, json={"entregado": False}).status_code == 409
    reenvio = Telegram(servicio.Resultado("ENVIADA", message_id=8))
    assert servicio.procesar(sesiones, {"TELEGRAM": reenvio}, instante=datetime.now(timezone.utc) + timedelta(seconds=1))["enviadas"] == 1


def test_fallo_definitivo_tras_tres_intentos_y_envio_atascado(entorno):
    c, sesiones, admin, _ = entorno
    assert config(c, admin).status_code == 200
    with sesiones.begin() as s:
        a = aviso(s, "merma-vencida:2026-11-29:1", "Merma por vencimiento · 4 unidad(es)", {}).id
    rechazo = servicio.Resultado("FALLIDA", "TELEGRAM_RECHAZADO", "Chat inválido")
    telegram = Telegram(rechazo, rechazo, rechazo)
    for minuto in (0, 2, 5):
        servicio.procesar(sesiones, {"TELEGRAM": telegram}, instante=T0 + timedelta(minutes=minuto))
    assert estados(sesiones)[a] == ("FALLIDA", 3)

    with sesiones.begin() as s:
        b = aviso(s, "excedente:2026-11-29:3", "Riesgo de excedente · Pan", {}).id
        servicio.encolar(s, T0)
        n = s.scalar(select(NotificacionExterna).where(NotificacionExterna.aviso_id == b))
        n.estado, n.proximo_intento = "ENVIANDO", T0
    servicio.procesar(sesiones, {"TELEGRAM": telegram}, instante=T0 + timedelta(minutes=6))
    assert estados(sesiones)[b][0] == "PENDIENTE_VERIFICACION"


def test_prueba_de_canal_y_desactivar(entorno, monkeypatch):
    c, _, admin, _ = entorno
    assert c.post(RUTA + "/prueba", headers=admin, json={"canal": "TELEGRAM"}).status_code == 409
    assert config(c, admin).status_code == 200
    monkeypatch.setattr(servicio, "enviar_telegram", lambda destino, texto: servicio.Resultado("ENVIADA", message_id=5))
    r = c.post(RUTA + "/prueba", headers=admin, json={"canal": "TELEGRAM"}).json()["datos"]
    assert r["estado"] == "ENVIADA" and r["message_id"] == 5
    apagado = config(c, admin, telegram_habilitado=False)
    assert apagado.status_code == 200 and apagado.json()["datos"]["telegram_habilitado"] is False
    assert c.get(RUTA + "/configuracion", headers=admin).json()["datos"]["tipos_disponibles"]["excedente:"]
