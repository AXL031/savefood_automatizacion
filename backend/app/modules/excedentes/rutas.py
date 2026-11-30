"""API del riesgo de excedente por producto."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.identidad import identidad_actual, requiere_administrador

from . import servicio

router = APIRouter(prefix="/excedentes", tags=["excedentes"])


@router.get("/riesgo")
def riesgo(fecha: date | None = Query(None), usuario=Depends(identidad_actual), s: Session = Depends(obtener_sesion)):
    from app.modules.desperdicio.servicio import fecha_operativa

    fecha = fecha or fecha_operativa(s)
    riesgos = servicio.evaluar_riesgo(s, fecha)
    return {"datos": [r.como_dict() for r in riesgos],
            "metadatos": {"fecha": fecha.isoformat(), **servicio.resumen(riesgos),
                          "criterio_alto": {"porcentaje_del_stock": str(servicio.PORCENTAJE_ALTO),
                                            "unidades_minimas": servicio.UNIDADES_MINIMAS}}}


@router.post("/revisar")
def revisar(usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    """Ejecuta ahora la revisión que Beat hace cada diez minutos y deja avisos de riesgo ALTO."""
    resultado = servicio.avisar_riesgo_alto(s)
    s.commit()
    return {"datos": resultado}
