"""API del simulador de operación continua: estado visible, pausa, intensidad y ejecución inmediata."""
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import identidad_actual, requiere_administrador

from . import servicio

router = APIRouter(prefix="/simulacion", tags=["simulacion"])


class AjustarSimulacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pausada: bool | None = None
    intensidad: Decimal | None = Field(None, gt=0, le=5, max_digits=3, decimal_places=2)


@router.get("/estado")
def ver(usuario=Depends(identidad_actual), s: Session = Depends(obtener_sesion)):
    return {"datos": servicio.resumen(s)}


@router.patch("")
def ajustar(
    entrada: AjustarSimulacion,
    usuario=Depends(requiere_administrador),
    s: Session = Depends(obtener_sesion),
):
    if not servicio.habilitada():
        raise ErrorAPI(409, "SIMULACION_DESHABILITADA", "Esta instalación no tiene la simulación de demostración activa.")
    est = servicio.estado(s)
    if entrada.pausada is not None:
        est.pausada = entrada.pausada
    if entrada.intensidad is not None:
        est.intensidad = entrada.intensidad
    est.actualizado_en = servicio.ahora()
    s.commit()
    return {"datos": servicio.resumen(s)}


@router.post("/ejecutar")
def ejecutar(
    usuario=Depends(requiere_administrador),
    s: Session = Depends(obtener_sesion),
):
    if not servicio.habilitada():
        raise ErrorAPI(409, "SIMULACION_DESHABILITADA", "Esta instalación no tiene la simulación de demostración activa.")
    fabrica = sessionmaker(bind=s.get_bind(), expire_on_commit=False)
    prep = servicio.preparar(fabrica)
    ventas = servicio.vender(fabrica)
    return {"datos": {"preparacion": prep, "ventas": ventas, "estado": servicio.resumen(s)}}
