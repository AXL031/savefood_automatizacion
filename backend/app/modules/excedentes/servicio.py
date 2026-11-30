"""Riesgo de excedente por producto: stock vendible frente a la demanda esperada hasta su límite de venta.

Para la fecha operativa, cada lote vendible (vigente, con saldo libre de reservas)
solo puede venderse hasta su `fecha_limite_venta`. La demanda diaria esperada se
toma, en este orden, del pronóstico de la corrida más reciente para esa fecha, del
promedio de ventas conocidas del historial en los 7 días previos o del promedio de
tickets confirmados de esos días. Se simula la venta FEFO día por día: lo que
queda en un lote al pasar su límite es el excedente esperado.

Regla ECA (Beat, cada 10 minutos):
  CUANDO el monitor revisa el inventario de la fecha operativa,
  SI el excedente esperado de un producto es ALTO,
  ENTONCES deja un aviso con la acción sugerida (promocionar el lote que vence o
  reducir la próxima producción). Un aviso por producto y fecha.

No cambia stock ni planes: es una alerta preventiva antes de que haya merma.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.inventario.modelos import LoteProducto
from app.modules.inventario.reservas import cantidades_reservadas
from app.modules.inventario.vigencia import vigencia_producto
from app.modules.productos.modelos import Producto

DIAS_PROMEDIO = 7
# ALTO si el excedente esperado alcanza este porcentaje del stock vendible y al menos UNIDADES_MINIMAS.
PORCENTAJE_ALTO = Decimal(30)
UNIDADES_MINIMAS = 3

FUENTE_PRONOSTICO = "PRONOSTICO"
FUENTE_HISTORIAL = "PROMEDIO_HISTORIAL_7_DIAS"
FUENTE_TICKETS = "PROMEDIO_TICKETS_7_DIAS"


@dataclass
class LoteRiesgo:
    lote_id: int
    codigo_lote: str
    saldo_libre: int
    fecha_limite_venta: date
    dias_para_vender: int
    excedente_esperado: int = 0

    def como_dict(self) -> dict:
        return {"lote_id": self.lote_id, "codigo_lote": self.codigo_lote, "saldo_libre": self.saldo_libre,
                "fecha_limite_venta": self.fecha_limite_venta.isoformat(), "dias_para_vender": self.dias_para_vender,
                "excedente_esperado": self.excedente_esperado}


@dataclass
class RiesgoProducto:
    producto_id: int
    producto: str
    stock_vendible: int
    demanda_diaria: Decimal | None
    fuente_demanda: str | None
    lotes: list[LoteRiesgo] = field(default_factory=list)

    @property
    def excedente_esperado(self) -> int | None:
        if self.demanda_diaria is None:
            return None
        return sum(l.excedente_esperado for l in self.lotes)

    @property
    def nivel(self) -> str:
        exc = self.excedente_esperado
        if exc is None:
            return "DESCONOCIDO"
        if exc == 0:
            return "BAJO"
        if exc >= UNIDADES_MINIMAS and Decimal(exc) * 100 >= PORCENTAJE_ALTO * self.stock_vendible:
            return "ALTO"
        return "MEDIO"

    @property
    def accion_sugerida(self) -> str:
        nivel = self.nivel
        if nivel == "DESCONOCIDO":
            return "Sin ventas ni pronóstico recientes: registra ventas o genera un pronóstico para estimar el riesgo."
        if nivel == "BAJO":
            return "Sin acción: la demanda esperada cubre el stock antes de su límite de venta."
        vence_hoy = any(l.dias_para_vender == 0 and l.excedente_esperado for l in self.lotes)
        if vence_hoy:
            return "Promocionar hoy el lote que vence y no producir más de este producto en la próxima tanda."
        if nivel == "ALTO":
            return "Reducir la producción del próximo plan y vigilar la promoción cuando el lote se acerque a su límite."
        return "Vigilar: podría quedar un remanente pequeño al límite de venta."

    def como_dict(self) -> dict:
        return {
            "producto_id": self.producto_id, "producto": self.producto, "stock_vendible": self.stock_vendible,
            "demanda_diaria": str(self.demanda_diaria.quantize(Decimal("0.01"))) if self.demanda_diaria is not None else None,
            "fuente_demanda": self.fuente_demanda, "excedente_esperado": self.excedente_esperado,
            "nivel": self.nivel, "accion_sugerida": self.accion_sugerida, "lotes": [l.como_dict() for l in self.lotes],
        }


def simular_fefo(lotes: list[LoteRiesgo], demanda_diaria: Decimal) -> None:
    """Asigna la demanda de cada día al lote vigente que vence primero; anota el remanente por lote."""
    restantes = {l.lote_id: Decimal(l.saldo_libre) for l in lotes}
    orden = sorted(lotes, key=lambda l: (l.fecha_limite_venta, l.lote_id))
    ultimo_dia = max((l.dias_para_vender for l in lotes), default=-1)
    for dia in range(ultimo_dia + 1):
        demanda = demanda_diaria
        for lote in orden:
            if demanda <= 0:
                break
            if lote.dias_para_vender < dia or restantes[lote.lote_id] <= 0:
                continue
            vendido = min(demanda, restantes[lote.lote_id])
            restantes[lote.lote_id] -= vendido
            demanda -= vendido
    for lote in lotes:
        # Redondeo hacia abajo: medio pan sobrante no es una unidad completa de excedente.
        lote.excedente_esperado = int(restantes[lote.lote_id])


def _demanda_pronostico(sesion: Session, fecha: date, ids: list[int]) -> dict[int, Decimal]:
    from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, Pronostico

    corrida_id = sesion.scalar(select(CorridaPronostico.id)
        .join(ArtefactoModelo, ArtefactoModelo.id == CorridaPronostico.modelo_id)
        .where(CorridaPronostico.fecha_objetivo == fecha, CorridaPronostico.estado == "COMPLETADA",
               ArtefactoModelo.estado == "LISTO_DEMO")
        .order_by(CorridaPronostico.creado_en.desc(), CorridaPronostico.id.desc()).limit(1))
    if corrida_id is None:
        return {}
    filas = sesion.execute(select(Pronostico.producto_id, Pronostico.cantidad_pronosticada).where(
        Pronostico.corrida_id == corrida_id, Pronostico.estado == "DISPONIBLE", Pronostico.producto_id.in_(ids)))
    return {int(p): Decimal(c) for p, c in filas}


def _demanda_historial(sesion: Session, fecha: date, ids: list[int]) -> dict[int, Decimal]:
    from app.modules.ventas.modelos import VentaDiaria

    filas = sesion.execute(select(VentaDiaria.producto_id, func.avg(VentaDiaria.unidades_vendidas)).where(
        VentaDiaria.producto_id.in_(ids), VentaDiaria.fecha_local >= fecha - timedelta(days=DIAS_PROMEDIO),
        VentaDiaria.fecha_local < fecha, VentaDiaria.unidades_vendidas.is_not(None)).group_by(VentaDiaria.producto_id))
    return {int(p): Decimal(str(v)) for p, v in filas if v is not None}


def _demanda_tickets(sesion: Session, fecha: date, ids: list[int]) -> dict[int, Decimal]:
    from app.modules.ventas.modelos_caja import LineaTicketVenta, TicketVenta

    por_dia = (select(LineaTicketVenta.producto_id.label("p"), TicketVenta.fecha_local.label("f"),
                      func.sum(LineaTicketVenta.cantidad).label("u"))
               .join(TicketVenta, TicketVenta.id == LineaTicketVenta.ticket_id)
               .where(LineaTicketVenta.producto_id.in_(ids), TicketVenta.estado == "CONFIRMADA",
                      TicketVenta.fecha_local >= fecha - timedelta(days=DIAS_PROMEDIO), TicketVenta.fecha_local < fecha)
               .group_by(LineaTicketVenta.producto_id, TicketVenta.fecha_local).subquery())
    filas = sesion.execute(select(por_dia.c.p, func.avg(por_dia.c.u)).group_by(por_dia.c.p))
    return {int(p): Decimal(str(v)) for p, v in filas if v is not None}


def evaluar_riesgo(sesion: Session, fecha: date | None = None) -> list[RiesgoProducto]:
    from app.modules.desperdicio.servicio import fecha_operativa

    fecha = fecha or fecha_operativa(sesion)
    lotes = list(sesion.scalars(select(LoteProducto).where(LoteProducto.saldo_disponible > 0).order_by(LoteProducto.id)))
    reservados = cantidades_reservadas(sesion, [l.id for l in lotes])
    por_producto: dict[int, list[LoteRiesgo]] = {}
    for lote in lotes:
        if lote.fecha_ingreso and lote.fecha_ingreso > fecha:
            continue
        vigencia = vigencia_producto(fecha, lote.fecha_caducidad, lote.fecha_limite_venta)
        if not vigencia.cuenta:
            continue
        libre = int(lote.saldo_disponible) - int(reservados.get(lote.id) or 0)
        if libre <= 0:
            continue
        limite = lote.fecha_limite_venta or lote.fecha_caducidad
        if limite is None:
            continue  # Sin fechas no hay horizonte de venta: no se estima excedente.
        por_producto.setdefault(lote.producto_id, []).append(
            LoteRiesgo(lote.id, lote.codigo_lote, libre, limite, (limite - fecha).days))
    ids = sorted(por_producto)
    if not ids:
        return []
    nombres = dict(sesion.execute(select(Producto.id, Producto.nombre).where(Producto.id.in_(ids))).all())
    fuentes = [(FUENTE_PRONOSTICO, _demanda_pronostico(sesion, fecha, ids)),
               (FUENTE_HISTORIAL, _demanda_historial(sesion, fecha, ids)),
               (FUENTE_TICKETS, _demanda_tickets(sesion, fecha, ids))]
    resultado = []
    for producto_id in ids:
        lotes_p = por_producto[producto_id]
        fuente, demanda = next(((n, d[producto_id]) for n, d in fuentes if producto_id in d), (None, None))
        riesgo = RiesgoProducto(producto_id, nombres.get(producto_id, f"#{producto_id}"),
                                sum(l.saldo_libre for l in lotes_p), demanda, fuente, lotes_p)
        if demanda is not None:
            simular_fefo(lotes_p, demanda)
        resultado.append(riesgo)
    orden = {"ALTO": 0, "MEDIO": 1, "DESCONOCIDO": 2, "BAJO": 3}
    return sorted(resultado, key=lambda r: (orden[r.nivel], -(r.excedente_esperado or 0), r.producto))


def resumen(riesgos: list[RiesgoProducto]) -> dict:
    niveles = {n: 0 for n in ("ALTO", "MEDIO", "BAJO", "DESCONOCIDO")}
    for r in riesgos:
        niveles[r.nivel] += 1
    return {"productos": len(riesgos), "por_nivel": niveles,
            "excedente_esperado_total": sum(r.excedente_esperado or 0 for r in riesgos),
            "stock_vendible_total": sum(r.stock_vendible for r in riesgos)}


def avisar_riesgo_alto(sesion: Session, fecha: date | None = None) -> dict:
    """Deja un aviso por cada producto con riesgo ALTO; no repite el aviso del mismo día."""
    from app.modules.desperdicio.servicio import fecha_operativa
    from app.modules.operaciones.modelos import AvisoOperacion
    from app.modules.operaciones.servicio import aviso

    fecha = fecha or fecha_operativa(sesion)
    riesgos = evaluar_riesgo(sesion, fecha)
    nuevos = []
    for r in riesgos:
        if r.nivel != "ALTO":
            continue
        clave = f"excedente:{fecha.isoformat()}:{r.producto_id}"
        if sesion.scalar(select(AvisoOperacion.id).where(AvisoOperacion.clave == clave)):
            continue
        a = aviso(sesion, clave, f"Riesgo de excedente · {r.producto}", {
            "descripcion": (f"Stock vendible {r.stock_vendible} u.; demanda esperada {r.demanda_diaria:.1f} u./día "
                            f"({r.fuente_demanda}). Excedente esperado: {r.excedente_esperado} u. {r.accion_sugerida}"),
            "producto_id": r.producto_id,
            "enlace": {"href": "/excedentes", "texto": "Ver riesgo de excedentes"},
        })
        nuevos.append(a.id)
    return {"fecha": fecha.isoformat(), "avisos": nuevos, **resumen(riesgos)}
