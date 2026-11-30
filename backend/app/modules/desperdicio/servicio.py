"""Merma real: baja automática por vencimiento y baja manual por daño o calidad.

Regla ECA de la baja automática (Beat, cada 10 minutos):

  CUANDO el monitor revisa los lotes de la fecha operativa,
  SI un lote de producto pasó su fecha límite de venta (o su día 5 de vida) o un
     lote de ingrediente pasó su caducidad, y conserva saldo sin reservas activas,
  ENTONCES descuenta ese saldo con un movimiento MERMA, guarda el registro con su
     valor estimado y deja un aviso en la bandeja.

Los servicios hacen `flush` y nunca `commit`; el llamador confirma una sola vez.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errores import ErrorAPI
from app.modules.ingredientes.modelos import Ingrediente
from app.modules.inventario.modelos import LoteIngrediente, LoteProducto, TIPO_MERMA
from app.modules.inventario.operacion import movimiento
from app.modules.inventario.reservas import cantidades_reservadas
from app.modules.inventario.vigencia import MERMA, VENCIDO, vigencia_ingrediente, vigencia_producto
from app.modules.productos.modelos import Producto

from .modelos import RegistroMerma

CENTIMO = Decimal("0.01")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def fecha_operativa(sesion: Session) -> date:
    """Fecha del escenario si la operación usa reloj simulado; si no, la fecha local del negocio."""
    from app.modules.negocios.servicio import zona_horaria_negocio
    from app.modules.operaciones.modelos import ConfiguracionOperacion

    config = sesion.get(ConfiguracionOperacion, 1)
    if config and config.datos.get("reloj") == "ESCENARIO" and config.datos.get("fecha_escenario"):
        return date.fromisoformat(config.datos["fecha_escenario"])
    return ahora().astimezone(ZoneInfo(zona_horaria_negocio(sesion))).date()


def _huella(datos: dict) -> str:
    return hashlib.sha256(json.dumps(datos, sort_keys=True, default=str).encode()).hexdigest()


def precios_vigentes(sesion: Session, producto_ids) -> dict[int, Decimal]:
    from app.modules.ventas.modelos_caja import PrecioVenta

    ids = sorted(set(producto_ids))
    if not ids:
        return {}
    maximos = (select(PrecioVenta.producto_id, func.max(PrecioVenta.version).label("v"))
               .where(PrecioVenta.producto_id.in_(ids)).group_by(PrecioVenta.producto_id).subquery())
    filas = sesion.execute(select(PrecioVenta.producto_id, PrecioVenta.precio).join(
        maximos, (PrecioVenta.producto_id == maximos.c.producto_id) & (PrecioVenta.version == maximos.c.v)))
    return {int(p): Decimal(precio) for p, precio in filas}


def _valor(cantidad, precio: Decimal | None) -> Decimal | None:
    if precio is None:
        return None
    return (Decimal(cantidad) * precio).quantize(CENTIMO)


@dataclass
class ResultadoBaja:
    fecha: date
    registros: list[int] = field(default_factory=list)
    unidades_producto: int = 0
    cantidad_ingredientes: Decimal = Decimal(0)
    valor_estimado: Decimal = Decimal(0)
    lotes_reservados: list[int] = field(default_factory=list)
    aviso_id: int | None = None

    def como_dict(self) -> dict:
        return {
            "fecha": self.fecha.isoformat(), "registros": self.registros,
            "lotes_dados_de_baja": len(self.registros),
            "unidades_producto": self.unidades_producto,
            "cantidad_ingredientes": str(self.cantidad_ingredientes),
            "valor_estimado": str(self.valor_estimado.quantize(CENTIMO)),
            "lotes_omitidos_por_reserva": self.lotes_reservados, "aviso_id": self.aviso_id,
        }


def registrar_merma_vencida(sesion: Session, fecha: date | None = None, usuario_id: int | None = None) -> ResultadoBaja:
    """Da de baja el saldo de los lotes vencidos en `fecha` (por defecto, la fecha operativa)."""
    fecha = fecha or fecha_operativa(sesion)
    resultado = ResultadoBaja(fecha=fecha)

    lotes_producto = list(sesion.scalars(
        select(LoteProducto).where(
            LoteProducto.saldo_disponible > 0,
            or_(LoteProducto.fecha_limite_venta < fecha, LoteProducto.fecha_caducidad < fecha))
        .order_by(LoteProducto.id).with_for_update().execution_options(populate_existing=True)))
    reservados = cantidades_reservadas(sesion, [l.id for l in lotes_producto])
    precios = precios_vigentes(sesion, [l.producto_id for l in lotes_producto])
    for lote in lotes_producto:
        if reservados.get(lote.id):
            resultado.lotes_reservados.append(lote.id)
            continue
        vigencia = vigencia_producto(fecha, lote.fecha_caducidad, lote.fecha_limite_venta)
        if vigencia.estado != MERMA:
            continue
        clave = f"vencimiento:producto:{lote.id}:{fecha.isoformat()}"
        if sesion.scalar(select(RegistroMerma.id).where(RegistroMerma.clave == clave)):
            continue
        cantidad = int(lote.saldo_disponible)
        motivo = f"Baja automática por vencimiento del lote {lote.codigo_lote}. {vigencia.motivo}"
        mid = movimiento(sesion, lote, -cantidad, TIPO_MERMA, f"merma:{clave}", fecha, usuario_id, motivo)
        valor = _valor(cantidad, precios.get(lote.producto_id))
        registro = RegistroMerma(
            clave=clave, huella=_huella({"lote": lote.id, "cantidad": cantidad, "fecha": fecha}),
            origen="AUTOMATICA", causa="VENCIMIENTO", tipo_item="PRODUCTO", producto_id=lote.producto_id,
            lote_producto_id=lote.id, cantidad=Decimal(cantidad), valor_estimado=valor, fecha=fecha,
            movimiento_id=mid, usuario_id=usuario_id, motivo=motivo[:300])
        sesion.add(registro); sesion.flush()
        resultado.registros.append(registro.id)
        resultado.unidades_producto += cantidad
        resultado.valor_estimado += valor or Decimal(0)

    lotes_ingrediente = list(sesion.scalars(
        select(LoteIngrediente).where(LoteIngrediente.saldo_disponible > 0, LoteIngrediente.fecha_caducidad < fecha)
        .order_by(LoteIngrediente.id).with_for_update().execution_options(populate_existing=True)))
    for lote in lotes_ingrediente:
        vigencia = vigencia_ingrediente(fecha, lote.fecha_caducidad)
        if vigencia.estado != VENCIDO:
            continue
        clave = f"vencimiento:ingrediente:{lote.id}:{fecha.isoformat()}"
        if sesion.scalar(select(RegistroMerma.id).where(RegistroMerma.clave == clave)):
            continue
        cantidad = Decimal(lote.saldo_disponible)
        motivo = f"Baja automática del insumo vencido, lote {lote.codigo_lote}. {vigencia.motivo}"
        mid = movimiento(sesion, lote, -cantidad, TIPO_MERMA, f"merma:{clave}", fecha, usuario_id, motivo)
        registro = RegistroMerma(
            clave=clave, huella=_huella({"lote_ingrediente": lote.id, "cantidad": str(cantidad), "fecha": fecha}),
            origen="AUTOMATICA", causa="VENCIMIENTO", tipo_item="INGREDIENTE", ingrediente_id=lote.ingrediente_id,
            lote_ingrediente_id=lote.id, cantidad=cantidad, valor_estimado=None, fecha=fecha,
            movimiento_id=mid, usuario_id=usuario_id, motivo=motivo[:300])
        sesion.add(registro); sesion.flush()
        resultado.registros.append(registro.id)
        resultado.cantidad_ingredientes += cantidad

    if resultado.registros:
        from app.modules.operaciones.servicio import aviso

        partes = []
        if resultado.unidades_producto:
            partes.append(f"{resultado.unidades_producto} unidad(es) de producto")
        if resultado.cantidad_ingredientes:
            partes.append(f"{resultado.cantidad_ingredientes.normalize()} de insumos")
        a = aviso(sesion, f"merma-vencida:{fecha.isoformat()}:{resultado.registros[0]}",
                  f"Merma por vencimiento · {' y '.join(partes)}", {
                      "descripcion": (f"Se dieron de baja {len(resultado.registros)} lote(s) vencidos el {fecha.isoformat()}. "
                                      f"Valor estimado a precio de venta: S/ {resultado.valor_estimado.quantize(CENTIMO)}."),
                      "registros": resultado.registros,
                      "enlace": {"href": "/desperdicio", "texto": "Ver merma registrada"},
                  })
        resultado.aviso_id = a.id
    return resultado


def registrar_merma_manual(sesion: Session, entrada: dict, usuario_id: int) -> tuple[RegistroMerma, bool]:
    """Baja manual de un lote por daño, calidad u otra causa; idempotente por clave."""
    clave = f"manual:{entrada['clave_idempotencia']}"
    contenido = {k: v for k, v in entrada.items() if k != "clave_idempotencia"}
    contenido["cantidad"] = str(Decimal(str(entrada["cantidad"])).normalize())
    huella = _huella(contenido | {"usuario": usuario_id})
    previo = sesion.scalar(select(RegistroMerma).where(RegistroMerma.clave == clave))
    if previo:
        if previo.huella != huella:
            raise ErrorAPI(409, "CLAVE_REUTILIZADA", "La clave ya corresponde a otra baja con contenido distinto.")
        return previo, True

    fecha = fecha_operativa(sesion)
    cantidad = Decimal(str(entrada["cantidad"]))
    if entrada["tipo_item"] == "PRODUCTO":
        lote = sesion.scalar(select(LoteProducto).where(LoteProducto.id == entrada["lote_id"])
                             .with_for_update().execution_options(populate_existing=True))
        if not lote:
            raise ErrorAPI(404, "LOTE_NO_ENCONTRADO", "El lote de producto no existe.")
        if cantidad != cantidad.to_integral_value():
            raise ErrorAPI(422, "CANTIDAD_INVALIDA", "La merma de un producto se registra en unidades enteras.")
        libre = lote.saldo_disponible - int(cantidades_reservadas(sesion, [lote.id]).get(lote.id) or 0)
        if cantidad > libre:
            raise ErrorAPI(409, "STOCK_INSUFICIENTE", "La cantidad supera el saldo libre del lote (descontando reservas de la tienda).")
        precio = precios_vigentes(sesion, [lote.producto_id]).get(lote.producto_id)
        datos = {"tipo_item": "PRODUCTO", "producto_id": lote.producto_id, "lote_producto_id": lote.id,
                 "valor_estimado": _valor(cantidad, precio)}
        delta = -int(cantidad)
    else:
        lote = sesion.scalar(select(LoteIngrediente).where(LoteIngrediente.id == entrada["lote_id"])
                             .with_for_update().execution_options(populate_existing=True))
        if not lote:
            raise ErrorAPI(404, "LOTE_NO_ENCONTRADO", "El lote de ingrediente no existe.")
        if cantidad > lote.saldo_disponible:
            raise ErrorAPI(409, "STOCK_INSUFICIENTE", "La cantidad supera el saldo del lote.")
        datos = {"tipo_item": "INGREDIENTE", "ingrediente_id": lote.ingrediente_id, "lote_ingrediente_id": lote.id,
                 "valor_estimado": None}
        delta = -cantidad

    motivo = entrada["motivo"].strip()
    mid = movimiento(sesion, lote, delta, TIPO_MERMA, f"merma:{clave}", fecha, usuario_id,
                     f"Merma manual ({entrada['causa'].lower()}): {motivo}")
    registro = RegistroMerma(clave=clave, huella=huella, origen="MANUAL", causa=entrada["causa"],
                             cantidad=cantidad, fecha=fecha, movimiento_id=mid, usuario_id=usuario_id,
                             motivo=motivo[:300], **datos)
    sesion.add(registro); sesion.flush()
    return registro, False


def _nombres(sesion: Session, registros) -> tuple[dict[int, str], dict[int, str]]:
    productos = {r.producto_id for r in registros if r.producto_id}
    insumos = {r.ingrediente_id for r in registros if r.ingrediente_id}
    p = dict(sesion.execute(select(Producto.id, Producto.nombre).where(Producto.id.in_(productos))).all()) if productos else {}
    i = dict(sesion.execute(select(Ingrediente.id, Ingrediente.nombre).where(Ingrediente.id.in_(insumos))).all()) if insumos else {}
    return p, i


def como_dict(registro: RegistroMerma, productos: dict[int, str], insumos: dict[int, str]) -> dict:
    return {
        "id": registro.id, "fecha": registro.fecha.isoformat(), "origen": registro.origen, "causa": registro.causa,
        "tipo_item": registro.tipo_item,
        "item_id": registro.producto_id or registro.ingrediente_id,
        "item": productos.get(registro.producto_id) if registro.producto_id else insumos.get(registro.ingrediente_id),
        "lote_id": registro.lote_producto_id or registro.lote_ingrediente_id,
        "cantidad": str(registro.cantidad.normalize()) if registro.tipo_item == "INGREDIENTE" else int(registro.cantidad),
        "valor_estimado": str(registro.valor_estimado) if registro.valor_estimado is not None else None,
        "movimiento_id": registro.movimiento_id, "motivo": registro.motivo,
        "creado_en": registro.creado_en.isoformat() if registro.creado_en else None,
    }


def listar(sesion: Session, desde: date, hasta: date, limite: int = 100, desplazamiento: int = 0) -> tuple[list[dict], int]:
    filtro = (RegistroMerma.fecha >= desde, RegistroMerma.fecha <= hasta)
    total = sesion.scalar(select(func.count()).select_from(RegistroMerma).where(*filtro)) or 0
    registros = list(sesion.scalars(select(RegistroMerma).where(*filtro)
                                    .order_by(RegistroMerma.fecha.desc(), RegistroMerma.id.desc())
                                    .limit(limite).offset(desplazamiento)))
    productos, insumos = _nombres(sesion, registros)
    return [como_dict(r, productos, insumos) for r in registros], total


def resumen(sesion: Session, desde: date, hasta: date) -> dict:
    """Totales de merma del período: por causa, por día y por producto, con su valor estimado."""
    from app.modules.ventas.modelos_caja import LineaTicketVenta, TicketVenta

    registros = list(sesion.scalars(select(RegistroMerma).where(RegistroMerma.fecha >= desde, RegistroMerma.fecha <= hasta)))
    productos, insumos = _nombres(sesion, registros)
    unidades = sum(int(r.cantidad) for r in registros if r.tipo_item == "PRODUCTO")
    valor = sum((r.valor_estimado or Decimal(0) for r in registros), Decimal(0))
    por_causa: dict[str, int] = {}
    por_dia: dict[str, dict] = {}
    por_producto: dict[int, dict] = {}
    for r in registros:
        if r.tipo_item != "PRODUCTO":
            continue
        n = int(r.cantidad)
        por_causa[r.causa] = por_causa.get(r.causa, 0) + n
        d = por_dia.setdefault(r.fecha.isoformat(), {"fecha": r.fecha.isoformat(), "unidades": 0, "valor_estimado": Decimal(0)})
        d["unidades"] += n; d["valor_estimado"] += r.valor_estimado or Decimal(0)
        p = por_producto.setdefault(r.producto_id, {"producto_id": r.producto_id, "producto": productos.get(r.producto_id),
                                                     "unidades": 0, "valor_estimado": Decimal(0)})
        p["unidades"] += n; p["valor_estimado"] += r.valor_estimado or Decimal(0)

    vendidas = sesion.scalar(
        select(func.coalesce(func.sum(LineaTicketVenta.cantidad), 0))
        .join(TicketVenta, TicketVenta.id == LineaTicketVenta.ticket_id)
        .where(TicketVenta.estado == "CONFIRMADA", TicketVenta.fecha_local >= desde, TicketVenta.fecha_local <= hasta)) or 0
    base = unidades + int(vendidas)
    insumos_por_item: dict[int, dict] = {}
    for r in registros:
        if r.tipo_item == "INGREDIENTE":
            i = insumos_por_item.setdefault(r.ingrediente_id, {"ingrediente_id": r.ingrediente_id,
                                                               "ingrediente": insumos.get(r.ingrediente_id), "cantidad": Decimal(0)})
            i["cantidad"] += r.cantidad

    def texto(v: Decimal) -> str:
        return str(v.quantize(CENTIMO))

    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "unidades_producto": unidades,
        "valor_estimado": texto(valor),
        "registros": len(registros),
        "unidades_vendidas": int(vendidas),
        # Merma sobre lo que salió del stock por venta o baja; no requiere conteos físicos.
        "tasa_merma_pct": round(100 * unidades / base, 2) if base else None,
        "por_causa": [{"causa": c, "unidades": n} for c, n in sorted(por_causa.items())],
        "por_dia": [{**d, "valor_estimado": texto(d["valor_estimado"])} for d in sorted(por_dia.values(), key=lambda x: x["fecha"])],
        "por_producto": sorted(({**p, "valor_estimado": texto(p["valor_estimado"])} for p in por_producto.values()),
                               key=lambda x: -x["unidades"]),
        "insumos": [{**i, "cantidad": str(i["cantidad"].normalize())} for i in insumos_por_item.values()],
    }
