"""Reenvío de avisos críticos de la bandeja al administrador por Telegram o correo.

Regla ECA (Beat, cada 30 segundos):
  CUANDO aparece en la bandeja un aviso de un tipo configurado (tarea fallida,
     desviación del pronóstico, merma, riesgo de excedente, proveedor),
  SI el canal está habilitado y el aviso es posterior a la activación,
  ENTONCES se reserva un envío en la salida durable y el worker lo entrega.

Control del efecto externo, igual que los pedidos a proveedores:
- La fila se marca ENVIANDO y se confirma antes de llamar al servicio externo.
- Un rechazo confirmado se reintenta hasta 3 veces con espera creciente; luego FALLIDA.
- Un resultado incierto (timeout) queda PENDIENTE_VERIFICACION: no se reenvía a ciegas.
- Una fila que quedó ENVIANDO más de 5 minutos (caída del worker) pasa a PENDIENTE_VERIFICACION.
"""
from __future__ import annotations

import os
import re
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errores import ErrorAPI
from app.modules.operaciones.modelos import AvisoOperacion

from .modelos import ConfiguracionNotificacion, NotificacionExterna

TIPOS: dict[str, str] = {
    "tarea-fallida:": "Tareas automáticas que fallaron",
    "desviacion-pronostico:": "Desviación del pronóstico",
    "merma-vencida:": "Merma por vencimiento",
    "excedente:": "Riesgo alto de excedente",
    "sin-respuesta:": "Proveedor sin respuesta",
    "entrega-pendiente:": "Entrega pendiente del proveedor",
    "recepcion:": "Recepción con diferencias",
}
MAX_INTENTOS = 3
ESPERA_ENVIANDO = timedelta(minutes=5)
CHAT_ID = re.compile(r"-?[1-9][0-9]{0,19}")
CORREO = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _utc(valor: datetime) -> datetime:
    return valor.replace(tzinfo=timezone.utc) if valor.tzinfo is None else valor.astimezone(timezone.utc)


def configuracion(sesion: Session, crear: bool = True) -> ConfiguracionNotificacion | None:
    c = sesion.get(ConfiguracionNotificacion, 1)
    if c is None and crear:
        c = ConfiguracionNotificacion(id=1, telegram_habilitado=False, correo_habilitado=False,
                                      tipos=list(TIPOS), desde_aviso_id=0)
        sesion.add(c); sesion.flush()
    return c


def configuracion_publica(c: ConfiguracionNotificacion | None) -> dict:
    smtp = bool(os.getenv("SMTP_HOST"))
    if c is None:
        return {"telegram_habilitado": False, "telegram_chat_id": None, "correo_habilitado": False, "correo_destino": None,
                "tipos": list(TIPOS), "tipos_disponibles": TIPOS, "smtp_configurado": smtp, "desde_aviso_id": 0}
    return {"telegram_habilitado": c.telegram_habilitado, "telegram_chat_id": c.telegram_chat_id,
            "correo_habilitado": c.correo_habilitado, "correo_destino": c.correo_destino, "tipos": c.tipos,
            "tipos_disponibles": TIPOS, "smtp_configurado": smtp, "desde_aviso_id": c.desde_aviso_id}


def guardar_configuracion(sesion: Session, entrada: dict) -> ConfiguracionNotificacion:
    if sesion.bind.dialect.name == "postgresql":
        from sqlalchemy import text
        sesion.execute(text("SELECT pg_advisory_xact_lock(2911202601)"))
    c = configuracion(sesion)
    chat = (entrada.get("telegram_chat_id") or "").strip() or None
    correo = (entrada.get("correo_destino") or "").strip() or None
    if entrada["telegram_habilitado"] and (not chat or not CHAT_ID.fullmatch(chat)):
        raise ErrorAPI(422, "CHAT_INVALIDO", "Escribe el identificador numérico del chat del administrador.")
    if entrada["correo_habilitado"]:
        if not correo or not CORREO.fullmatch(correo):
            raise ErrorAPI(422, "CORREO_INVALIDO", "Escribe un correo válido para los avisos.")
        if not os.getenv("SMTP_HOST"):
            raise ErrorAPI(409, "SMTP_NO_CONFIGURADO", "Configura SMTP_HOST y SMTP_REMITENTE en el servidor antes de activar el correo.")
    tipos = [t for t in entrada["tipos"] if t in TIPOS]
    if (entrada["telegram_habilitado"] or entrada["correo_habilitado"]) and not tipos:
        raise ErrorAPI(422, "SIN_TIPOS", "Elige al menos un tipo de aviso para reenviar.")
    activaba = c.telegram_habilitado or c.correo_habilitado
    if not activaba and (entrada["telegram_habilitado"] or entrada["correo_habilitado"]):
        # Activar no reenvía el historial: solo los avisos que lleguen desde ahora.
        c.desde_aviso_id = sesion.scalar(select(func.coalesce(func.max(AvisoOperacion.id), 0))) or 0
    c.telegram_habilitado, c.telegram_chat_id = entrada["telegram_habilitado"], chat
    c.correo_habilitado, c.correo_destino = entrada["correo_habilitado"], correo
    c.tipos, c.actualizado_en = tipos, ahora()
    sesion.flush()
    return c


def texto_aviso(aviso: AvisoOperacion) -> str:
    descripcion = str(aviso.datos.get("descripcion") or "").strip()
    partes = [f"FoodSave · {aviso.titulo}"]
    if descripcion:
        partes.append(descripcion)
    enlace = aviso.datos.get("enlace") or {}
    if isinstance(enlace, dict) and enlace.get("texto"):
        partes.append(f"Revisa: {enlace['texto']} en FoodSave.")
    partes.append(f"Aviso #{aviso.id}")
    return "\n\n".join(partes)[:3900]


def encolar(sesion: Session, instante: datetime | None = None) -> list[int]:
    """Reserva un envío por aviso y canal habilitado; repetir no duplica (restricción única)."""
    c = configuracion(sesion, crear=False)
    if c is None or not (c.telegram_habilitado or c.correo_habilitado):
        return []
    canales = []
    if c.telegram_habilitado and c.telegram_chat_id:
        canales.append(("TELEGRAM", c.telegram_chat_id))
    if c.correo_habilitado and c.correo_destino:
        canales.append(("CORREO", c.correo_destino))
    avisos = list(sesion.scalars(select(AvisoOperacion).where(AvisoOperacion.id > c.desde_aviso_id).order_by(AvisoOperacion.id)))
    existentes = set(sesion.execute(select(NotificacionExterna.aviso_id, NotificacionExterna.canal).where(
        NotificacionExterna.aviso_id.in_([a.id for a in avisos]))).all()) if avisos else set()
    nuevos = []
    for aviso in avisos:
        if not any(aviso.clave.startswith(t) for t in c.tipos):
            continue
        for canal, destino in canales:
            if (aviso.id, canal) in existentes:
                continue
            n = NotificacionExterna(aviso_id=aviso.id, canal=canal, destino=destino, texto=texto_aviso(aviso),
                                    estado="PENDIENTE", intentos=0, proximo_intento=instante or ahora(),
                                    detalle={"clave_aviso": aviso.clave})
            sesion.add(n); sesion.flush()
            nuevos.append(n.id)
    return nuevos


@dataclass(frozen=True)
class Resultado:
    estado: str  # ENVIADA, FALLIDA (confirmado) o INCIERTO
    codigo: str | None = None
    detalle: str | None = None
    message_id: int | None = None


def enviar_telegram(destino: str, texto: str) -> Resultado:
    from app.integrations.proveedores.telegram import ClienteTelegram, ErrorTelegram

    try:
        r = ClienteTelegram.desde_configuracion().enviar_mensaje(destino, texto)
    except ErrorTelegram as error:
        return Resultado("FALLIDA", error.codigo, str(error))
    if r.estado == "ENVIADO":
        return Resultado("ENVIADA", message_id=r.message_id)
    if r.estado == "PENDIENTE_VERIFICACION":
        return Resultado("INCIERTO", r.codigo, r.detalle)
    return Resultado("FALLIDA", r.codigo, r.detalle)


def enviar_correo(destino: str, texto: str) -> Resultado:
    """SMTP configurado por variables de entorno; la clave nunca se guarda en la base."""
    host = os.getenv("SMTP_HOST")
    remitente = os.getenv("SMTP_REMITENTE") or os.getenv("SMTP_USUARIO")
    if not host or not remitente:
        return Resultado("FALLIDA", "SMTP_NO_CONFIGURADO", "Falta SMTP_HOST o SMTP_REMITENTE en el servidor.")
    mensaje = EmailMessage()
    mensaje["Subject"] = texto.split("\n", 1)[0][:180]
    mensaje["From"], mensaje["To"] = remitente, destino
    mensaje.set_content(texto)
    try:
        puerto = int(os.getenv("SMTP_PUERTO", "587"))
        with smtplib.SMTP(host, puerto, timeout=10) as smtp:
            if os.getenv("SMTP_TLS", "1") == "1":
                smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USUARIO"):
                smtp.login(os.environ["SMTP_USUARIO"], os.getenv("SMTP_CLAVE", ""))
            smtp.send_message(mensaje)
        return Resultado("ENVIADA")
    except smtplib.SMTPResponseException as error:
        return Resultado("FALLIDA", "SMTP_RECHAZADO", f"El servidor de correo rechazó el envío ({error.smtp_code}).")
    except (smtplib.SMTPException, OSError):
        return Resultado("INCIERTO", "SMTP_SIN_CONFIRMAR", "No se pudo confirmar la entrega del correo.")


Enviador = Callable[[str, str], Resultado]


def procesar(fabrica, enviadores: dict[str, Enviador] | None = None, instante: datetime | None = None) -> dict:
    """Encola avisos nuevos y entrega los envíos vencidos. Cada efecto externo va fuera de la transacción."""
    enviadores = enviadores or {"TELEGRAM": enviar_telegram, "CORREO": enviar_correo}
    momento = instante or ahora()
    with fabrica.begin() as s:
        encolados = encolar(s, momento)
        for atascada in s.scalars(select(NotificacionExterna).where(NotificacionExterna.estado == "ENVIANDO").with_for_update()):
            if momento - _utc(atascada.proximo_intento) > ESPERA_ENVIANDO:
                atascada.estado = "PENDIENTE_VERIFICACION"
                atascada.ultimo_error = "El envío quedó sin confirmar. Revisa el chat o el correo antes de reenviar."
    resumen = {"encolados": len(encolados), "enviadas": 0, "fallidas": 0, "reintentos": 0, "inciertas": 0}
    while True:
        with fabrica.begin() as s:
            fila = s.scalar(select(NotificacionExterna).where(NotificacionExterna.estado == "PENDIENTE",
                                                              NotificacionExterna.proximo_intento <= momento)
                            .order_by(NotificacionExterna.id).limit(1).with_for_update(skip_locked=True))
            if fila is None:
                break
            fila.estado, fila.intentos, fila.proximo_intento = "ENVIANDO", fila.intentos + 1, momento
            envio_id, canal, destino, texto, intentos = fila.id, fila.canal, fila.destino, fila.texto, fila.intentos
        resultado = enviadores[canal](destino, texto)
        with fabrica.begin() as s:
            fila = s.get(NotificacionExterna, envio_id, with_for_update=True)
            if resultado.estado == "ENVIADA":
                fila.estado, fila.message_id, fila.enviado_en, fila.ultimo_error = "ENVIADA", resultado.message_id, momento, None
                resumen["enviadas"] += 1
            elif resultado.estado == "INCIERTO":
                fila.estado, fila.ultimo_error = "PENDIENTE_VERIFICACION", (resultado.detalle or "")[:300]
                resumen["inciertas"] += 1
            elif intentos < MAX_INTENTOS:
                fila.estado, fila.proximo_intento = "PENDIENTE", momento + timedelta(seconds=60 * intentos)
                fila.ultimo_error = (resultado.detalle or resultado.codigo or "")[:300]
                resumen["reintentos"] += 1
            else:
                fila.estado, fila.ultimo_error = "FALLIDA", (resultado.detalle or resultado.codigo or "")[:300]
                resumen["fallidas"] += 1
    return resumen


def listar_envios(sesion: Session, limite: int = 100) -> list[dict]:
    filas = sesion.execute(select(NotificacionExterna, AvisoOperacion.titulo)
                           .join(AvisoOperacion, AvisoOperacion.id == NotificacionExterna.aviso_id)
                           .order_by(NotificacionExterna.id.desc()).limit(limite)).all()
    return [{"id": n.id, "aviso_id": n.aviso_id, "titulo": titulo, "canal": n.canal, "destino": n.destino,
             "estado": n.estado, "intentos": n.intentos, "message_id": n.message_id, "ultimo_error": n.ultimo_error,
             "creado_en": n.creado_en.isoformat() if n.creado_en else None,
             "enviado_en": n.enviado_en.isoformat() if n.enviado_en else None} for n, titulo in filas]


def confirmar_verificacion(sesion: Session, envio_id: int, entregado: bool) -> NotificacionExterna:
    """El administrador revisa el chat o el correo y concilia un envío incierto, sin reenviar a ciegas."""
    n = sesion.get(NotificacionExterna, envio_id, with_for_update=True)
    if n is None:
        raise ErrorAPI(404, "ENVIO_NO_ENCONTRADO", "El envío no existe.")
    if n.estado != "PENDIENTE_VERIFICACION":
        raise ErrorAPI(409, "ENVIO_NO_VERIFICABLE", "Solo se concilia un envío pendiente de verificación.")
    if entregado:
        n.estado, n.enviado_en, n.ultimo_error = "ENVIADA", ahora(), None
    else:
        n.estado, n.proximo_intento, n.ultimo_error = "PENDIENTE", ahora(), "Reenvío autorizado por el administrador."
    sesion.flush()
    return n
