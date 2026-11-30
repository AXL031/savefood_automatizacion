"""Producción real frente al plan: cumplimiento, venta y merma de lo producido.

Cierra el recorrido del día con cifras verificables: cuánto propuso el plan
(`elemento_plan.cantidad_producir`), cuánto se registró en tandas
(`registro_operacion` de tipo PRODUCCION), cuánto se vendió ese día en caja y
tienda y cuánto de lo producido ese día terminó como merma. Solo lee: no crea
movimientos ni cambia planes.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.planificacion.modelos import ElementoPlan, PlanProduccion
from app.modules.productos.modelos import Producto


def _porcentaje(parte: int, total: int) -> float | None:
    return round(100 * parte / total, 2) if total else None


def _vendidos(sesion: Session, fecha: date) -> dict[int, int]:
    from app.modules.ventas.modelos_caja import LineaTicketVenta, TicketVenta

    filas = sesion.execute(select(LineaTicketVenta.producto_id, func.sum(LineaTicketVenta.cantidad))
                           .join(TicketVenta, TicketVenta.id == LineaTicketVenta.ticket_id)
                           .where(TicketVenta.fecha_local == fecha, TicketVenta.estado == "CONFIRMADA")
                           .group_by(LineaTicketVenta.producto_id))
    return {int(p): int(n) for p, n in filas}


def _merma_de_lo_producido(sesion: Session, fecha: date) -> dict[int, int]:
    """Merma de los lotes que ingresaron ese día (producción y entradas), aunque se diera de baja después."""
    from app.modules.desperdicio.modelos import RegistroMerma
    from app.modules.inventario.modelos import LoteProducto

    filas = sesion.execute(select(RegistroMerma.producto_id, func.sum(RegistroMerma.cantidad))
                           .join(LoteProducto, LoteProducto.id == RegistroMerma.lote_producto_id)
                           .where(LoteProducto.fecha_ingreso == fecha, RegistroMerma.tipo_item == "PRODUCTO")
                           .group_by(RegistroMerma.producto_id))
    return {int(p): int(Decimal(n)) for p, n in filas}


def cumplimiento(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.operaciones.servicio import producidos

    planes = list(sesion.scalars(select(PlanProduccion).where(
        PlanProduccion.fecha_objetivo >= desde, PlanProduccion.fecha_objetivo <= hasta)
        .order_by(PlanProduccion.fecha_objetivo, PlanProduccion.id)))
    elementos = {}
    if planes:
        for e in sesion.scalars(select(ElementoPlan).where(ElementoPlan.plan_id.in_([p.id for p in planes]))):
            elementos.setdefault(e.plan_id, []).append(e)
    ids = {e.producto_id for lista in elementos.values() for e in lista}
    nombres = dict(sesion.execute(select(Producto.id, Producto.nombre).where(Producto.id.in_(ids))).all()) if ids else {}

    dias: dict[date, dict] = {}
    salida_planes = []
    for plan in planes:
        hechos = producidos(sesion, plan.id)
        lineas = []
        for e in sorted(elementos.get(plan.id, []), key=lambda x: x.producto_id):
            if e.cantidad_producir is None:
                lineas.append({"producto_id": e.producto_id, "producto": nombres.get(e.producto_id), "planificado": None,
                               "producido": hechos.get(e.producto_id, 0), "pendiente": None, "cumplimiento_pct": None,
                               "estado": e.estado})
                continue
            producido = int(hechos.get(e.producto_id, 0))
            lineas.append({"producto_id": e.producto_id, "producto": nombres.get(e.producto_id),
                           "planificado": e.cantidad_producir, "producido": producido,
                           "pendiente": max(0, e.cantidad_producir - producido),
                           "cumplimiento_pct": _porcentaje(producido, e.cantidad_producir), "estado": e.estado})
        planificado = sum(l["planificado"] or 0 for l in lineas)
        producido_total = sum(l["producido"] for l in lineas)
        salida_planes.append({"plan_id": plan.id, "fecha": plan.fecha_objetivo.isoformat(), "estado": plan.estado,
                              "planificado": planificado, "producido": producido_total,
                              "cumplimiento_pct": _porcentaje(producido_total, planificado), "lineas": lineas})
        d = dias.setdefault(plan.fecha_objetivo, {"planificado": 0, "producido": 0, "productos": set()})
        d["planificado"] += planificado
        d["producido"] += producido_total
        d["productos"].update(l["producto_id"] for l in lineas)

    serie = []
    for fecha, d in sorted(dias.items()):
        vendidos = _vendidos(sesion, fecha)
        merma = _merma_de_lo_producido(sesion, fecha)
        vendido = sum(n for p, n in vendidos.items() if p in d["productos"])
        mermado = sum(n for p, n in merma.items() if p in d["productos"])
        serie.append({"fecha": fecha.isoformat(), "planificado": d["planificado"], "producido": d["producido"],
                      "vendido": vendido, "merma_de_lo_ingresado": mermado,
                      "cumplimiento_pct": _porcentaje(d["producido"], d["planificado"]),
                      "venta_sobre_producido_pct": _porcentaje(vendido, d["producido"])})

    planificado = sum(x["planificado"] for x in serie)
    producido = sum(x["producido"] for x in serie)
    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "planes": len(salida_planes),
        "planificado": planificado, "producido": producido,
        "vendido": sum(x["vendido"] for x in serie),
        "merma_de_lo_ingresado": sum(x["merma_de_lo_ingresado"] for x in serie),
        "cumplimiento_pct": _porcentaje(producido, planificado),
        "serie_diaria": serie, "detalle_planes": salida_planes,
    }
