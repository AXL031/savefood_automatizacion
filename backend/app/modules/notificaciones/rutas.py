"""API de avisos externos al administrador: configuración, envíos, prueba y conciliación."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import requiere_administrador

from . import servicio
from .esquemas import ConciliarEnvio, ConfigurarNotificaciones, ProbarCanal

router = APIRouter(prefix="/notificaciones", tags=["notificaciones"])


@router.get("/configuracion")
def ver(usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    return {"datos": servicio.configuracion_publica(servicio.configuracion(s, crear=False))}


@router.put("/configuracion")
def guardar(entrada: ConfigurarNotificaciones, usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    c = servicio.guardar_configuracion(s, entrada.model_dump())
    datos = servicio.configuracion_publica(c)
    s.commit()
    return {"datos": datos}


@router.get("/envios")
def envios(usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    return {"datos": servicio.listar_envios(s)}


@router.post("/envios/{envio_id}/conciliar")
def conciliar(envio_id: int, entrada: ConciliarEnvio, usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    n = servicio.confirmar_verificacion(s, envio_id, entrada.entregado)
    s.commit()
    return {"datos": {"id": n.id, "estado": n.estado}}


@router.post("/prueba")
def prueba(entrada: ProbarCanal, usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    """Envía un mensaje de prueba al destino guardado; acción explícita del administrador."""
    c = servicio.configuracion(s, crear=False)
    destino = (c.telegram_chat_id if entrada.canal == "TELEGRAM" else c.correo_destino) if c else None
    if not destino:
        raise ErrorAPI(409, "DESTINO_NO_CONFIGURADO", "Guarda primero el destino de este canal.")
    s.rollback()  # El efecto externo nunca ocurre dentro de una transacción abierta.
    enviar = servicio.enviar_telegram if entrada.canal == "TELEGRAM" else servicio.enviar_correo
    r = enviar(destino, "FoodSave · Mensaje de prueba\n\nLos avisos críticos de la bandeja llegarán a este destino.")
    return {"datos": {"canal": entrada.canal, "estado": r.estado, "codigo": r.codigo, "detalle": r.detalle, "message_id": r.message_id}}
