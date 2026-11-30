"""API del catálogo local."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import identidad_actual, requiere_administrador
from app.modules.autenticacion.modelos import Usuario
from app.modules.productos.modelos import Producto, SkuProducto
from app.modules.productos.servicio import ORIGEN_BAKERY, actualizar_producto, crear_producto, listar_skus_bakery

router = APIRouter(prefix="/productos", tags=["productos"])

LIMITE = 500


class CrearProducto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: str = Field(min_length=1, max_length=160)
    nombre: str = Field(min_length=1, max_length=160)


class CambiarProducto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str | None = Field(default=None, min_length=1, max_length=160)
    activo: bool | None = None


@router.post("", status_code=201)
def crear(cuerpo: CrearProducto, _admin: Usuario = Depends(requiere_administrador),
          sesion: Session = Depends(obtener_sesion)):
    """Alta manual (T01, FUN-003): producto comercial sin mapeo de ventas para pronóstico."""
    try:
        datos = crear_producto(sesion, cuerpo.codigo, cuerpo.nombre)
        sesion.commit()
    except IntegrityError:
        sesion.rollback()
        raise ErrorAPI(409, "CODIGO_DUPLICADO", "Ya existe un producto con ese código.") from None
    return {"datos": datos}


@router.patch("/{producto_id}")
def cambiar(producto_id: int, cuerpo: CambiarProducto, _admin: Usuario = Depends(requiere_administrador),
            sesion: Session = Depends(obtener_sesion)):
    if cuerpo.nombre is None and cuerpo.activo is None:
        raise ErrorAPI(422, "SIN_CAMBIOS", "Indica el nombre o el estado a cambiar.")
    datos = actualizar_producto(sesion, producto_id, nombre=cuerpo.nombre, activo=cuerpo.activo)
    sesion.commit()
    return {"datos": datos}


@router.get("")
def listar_productos(
    solo_demo: bool = Query(False, description="Solo los productos incluidos en la planificación."),
    solo_pronosticables: bool = Query(False, description="Productos activos con mapeo de ventas compatible."),
    _usuario: Usuario = Depends(identidad_actual),
    sesion: Session = Depends(obtener_sesion),
):
    consulta = (
        select(
            Producto.id,
            Producto.codigo,
            Producto.nombre,
            Producto.demostrar,
            Producto.activo,
            SkuProducto.origen,
            SkuProducto.sku_externo,
        )
        .join(SkuProducto, SkuProducto.producto_id == Producto.id, isouter=True)
        .order_by(Producto.nombre)
        .limit(LIMITE)
    )
    if solo_demo:
        consulta = consulta.where(Producto.demostrar.is_(True))
    if solo_pronosticables:
        consulta = consulta.where(Producto.id.in_(listar_skus_bakery(sesion)),
                                  SkuProducto.origen == ORIGEN_BAKERY, SkuProducto.activo.is_(True))
    filas = sesion.execute(consulta).all()
    return {
        "datos": [
            {
                "id": fila.id,
                "codigo": fila.codigo,
                "nombre": fila.nombre,
                "demostrar": fila.demostrar,
                "activo": fila.activo,
                "origen": fila.origen,
                "sku_externo": fila.sku_externo,
            }
            for fila in filas
        ],
        "metadatos": {"limite": LIMITE, "total_devuelto": len(filas)},
    }
