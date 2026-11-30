"""API de merma real: registros, resumen y bajas manuales o por vencimiento."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import identidad_actual, requiere_administrador

from . import servicio
from .esquemas import RegistrarMerma

router = APIRouter(prefix="/desperdicio", tags=["desperdicio"])
MAXIMO_DIAS = 366


def _periodo(s: Session, desde: date | None, hasta: date | None) -> tuple[date, date]:
    hasta = hasta or servicio.fecha_operativa(s)
    desde = desde or hasta - timedelta(days=29)
    if desde > hasta or (hasta - desde).days + 1 > MAXIMO_DIAS:
        raise ErrorAPI(422, "PERIODO_INVALIDO", "Elige un período ordenado de hasta 366 días.")
    return desde, hasta


def _confirmar(s: Session):
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise ErrorAPI(409, "OPERACION_EN_CONFLICTO", "Otra operación modificó los lotes. Consulta el resultado antes de repetir.") from None


@router.get("/resumen")
def resumen(desde: date | None = Query(None), hasta: date | None = Query(None),
            usuario=Depends(identidad_actual), s: Session = Depends(obtener_sesion)):
    d, h = _periodo(s, desde, hasta)
    return {"datos": servicio.resumen(s, d, h), "metadatos": {"fecha_operativa": servicio.fecha_operativa(s).isoformat()}}


@router.get("/registros")
def registros(desde: date | None = Query(None), hasta: date | None = Query(None),
              limite: int = Query(100, ge=1, le=500), desplazamiento: int = Query(0, ge=0),
              usuario=Depends(identidad_actual), s: Session = Depends(obtener_sesion)):
    d, h = _periodo(s, desde, hasta)
    filas, total = servicio.listar(s, d, h, limite, desplazamiento)
    return {"datos": filas, "metadatos": {"total": total, "limite": limite, "desplazamiento": desplazamiento}}


@router.post("/mermas", status_code=201)
def registrar(entrada: RegistrarMerma, respuesta: Response, usuario=Depends(requiere_administrador),
              s: Session = Depends(obtener_sesion)):
    registro, repetido = servicio.registrar_merma_manual(s, entrada.model_dump(), usuario.id)
    datos = servicio.como_dict(registro, *servicio._nombres(s, [registro]))
    _confirmar(s)
    if repetido:
        respuesta.status_code = 200
    return {"datos": datos}


@router.post("/revisar-vencidos")
def revisar_vencidos(usuario=Depends(requiere_administrador), s: Session = Depends(obtener_sesion)):
    """Ejecuta ahora la baja automática que Beat hace cada diez minutos."""
    resultado = servicio.registrar_merma_vencida(s, usuario_id=usuario.id)
    _confirmar(s)
    return {"datos": resultado.como_dict()}
