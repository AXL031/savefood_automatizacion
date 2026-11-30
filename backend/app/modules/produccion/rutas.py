"""API de producción real frente al plan."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import identidad_actual

from . import servicio

router = APIRouter(prefix="/produccion", tags=["produccion"])


@router.get("/cumplimiento")
def cumplimiento(desde: date | None = Query(None), hasta: date | None = Query(None),
                 usuario=Depends(identidad_actual), s: Session = Depends(obtener_sesion)):
    from app.modules.desperdicio.servicio import fecha_operativa

    hasta = hasta or fecha_operativa(s)
    desde = desde or hasta - timedelta(days=29)
    if desde > hasta or (hasta - desde).days + 1 > 366:
        raise ErrorAPI(422, "PERIODO_INVALIDO", "Elige un período ordenado de hasta 366 días.")
    return {"datos": servicio.cumplimiento(s, desde, hasta)}
