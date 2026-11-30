"""Indicadores del proceso automatizado (TO-BE) frente a su referencia manual (AS-IS).

Todas las cifras se calculan en vivo desde PostgreSQL para el período pedido;
no se escriben datos. La referencia AS-IS del pronóstico se mide sobre los mismos
pares producto-día evaluados: la regla manual «vender lo mismo que el mismo día
de la semana anterior» (con respaldo en el promedio de los 7 días previos).
"""
from __future__ import annotations

import statistics
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.automatizaciones.modelos import EjecucionAutomatizacion, IntentoAutomatizacion, ProgramacionDemo


def _pct(parte: float, total: float) -> float | None:
    return round(100 * parte / total, 2) if total else None


def _segundos(inicio: datetime | None, fin: datetime | None) -> float | None:
    if inicio is None or fin is None:
        return None
    a = inicio if inicio.tzinfo else inicio.replace(tzinfo=timezone.utc)
    b = fin if fin.tzinfo else fin.replace(tzinfo=timezone.utc)
    return max(0.0, (b - a).total_seconds())


def _percentil(valores: list[float], p: float) -> float | None:
    if not valores:
        return None
    orden = sorted(valores)
    k = (len(orden) - 1) * p
    i = int(k)
    j = min(i + 1, len(orden) - 1)
    return round(orden[i] + (orden[j] - orden[i]) * (k - i), 2)


def _limites(desde: date, hasta: date) -> tuple[datetime, datetime]:
    return (datetime.combine(desde, time.min, tzinfo=timezone.utc),
            datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=timezone.utc))


def automatizacion(sesion: Session, desde: date, hasta: date) -> dict:
    inicio, fin = _limites(desde, hasta)
    # La ejecución no guarda creación: se fecha por su primer instante conocido (inicio, despacho o fin).
    instante = func.coalesce(EjecucionAutomatizacion.inicio_en, EjecucionAutomatizacion.despachada_en,
                             EjecucionAutomatizacion.fin_en)
    ejecuciones = list(sesion.scalars(select(EjecucionAutomatizacion).where(instante >= inicio, instante < fin)))
    ids = [e.id for e in ejecuciones]
    intentos = dict(sesion.execute(select(IntentoAutomatizacion.ejecucion_id, func.count())
                                   .where(IntentoAutomatizacion.ejecucion_id.in_(ids))
                                   .group_by(IntentoAutomatizacion.ejecucion_id)).all()) if ids else {}
    programaciones = {p.id: p for p in sesion.scalars(select(ProgramacionDemo).where(
        ProgramacionDemo.id.in_([e.programacion_id for e in ejecuciones if e.programacion_id])))} if ids else {}
    por_tipo: dict[str, dict] = {}
    duraciones, latencias = [], []
    for e in ejecuciones:
        t = por_tipo.setdefault(e.tipo, {"tipo": e.tipo, "total": 0, "completadas": 0, "fallidas": 0, "con_reintento": 0})
        t["total"] += 1
        t["completadas"] += e.estado == "COMPLETADA"
        t["fallidas"] += e.estado == "FALLIDA"
        t["con_reintento"] += intentos.get(e.id, 0) > 1
        if e.estado == "COMPLETADA":
            d = _segundos(e.inicio_en, e.fin_en)
            if d is not None:
                duraciones.append(d)
            p = programaciones.get(e.programacion_id)
            if p is not None:
                lat = _segundos(p.ejecutar_desde_utc, e.fin_en)
                if lat is not None:
                    latencias.append(lat)
    terminadas = sum(t["completadas"] + t["fallidas"] for t in por_tipo.values())
    completadas = sum(t["completadas"] for t in por_tipo.values())
    return {
        "ejecuciones": len(ejecuciones), "completadas": completadas,
        "fallidas": sum(t["fallidas"] for t in por_tipo.values()),
        "tasa_exito_pct": _pct(completadas, terminadas),
        "con_reintento": sum(t["con_reintento"] for t in por_tipo.values()),
        "duracion_mediana_s": round(statistics.median(duraciones), 2) if duraciones else None,
        "duracion_p95_s": _percentil(duraciones, 0.95),
        "hora_programada_a_resultado_mediana_s": round(statistics.median(latencias), 2) if latencias else None,
        "programadas_completadas": len(latencias),
        "por_tipo": sorted(por_tipo.values(), key=lambda x: x["tipo"]),
    }


def pronostico(sesion: Session, desde: date, hasta: date) -> dict:
    """Error del modelo (TO-BE) y de la regla manual (AS-IS) sobre los mismos pares evaluados."""
    from app.modules.pronosticos.modelos import ArtefactoModelo, CorridaPronostico, EvaluacionPronostico
    from app.modules.ventas.modelos import RevisionVenta, VentaDiaria

    filas = sesion.execute(
        select(EvaluacionPronostico.producto_id, CorridaPronostico.fecha_objetivo,
               EvaluacionPronostico.cantidad_pronosticada, EvaluacionPronostico.unidades_reales, EvaluacionPronostico.id)
        .join(CorridaPronostico, CorridaPronostico.id == EvaluacionPronostico.corrida_id)
        .join(ArtefactoModelo, ArtefactoModelo.id == CorridaPronostico.modelo_id)
        .join(RevisionVenta, RevisionVenta.id == EvaluacionPronostico.revision_venta_id)
        .join(VentaDiaria, (VentaDiaria.id == RevisionVenta.venta_id) &
              (VentaDiaria.revision_actual == RevisionVenta.numero_revision))
        .where(CorridaPronostico.fecha_objetivo >= desde, CorridaPronostico.fecha_objetivo <= hasta,
               VentaDiaria.unidades_vendidas.is_not(None), ArtefactoModelo.estado == "LISTO_DEMO")
        .order_by(EvaluacionPronostico.id)).all()
    # Una evaluación por producto-fecha: la más reciente (revisión vigente evaluada al final).
    pares: dict[tuple[int, date], tuple[int, int]] = {}
    for producto_id, fecha, previsto, real, _ in filas:
        pares[(producto_id, fecha)] = (int(previsto), int(real))
    if not pares:
        return {"pares": 0, "modelo": None, "linea_base": None, "pares_con_linea_base": 0}

    productos = sorted({p for p, _ in pares})
    fechas = [f for _, f in pares]
    historial = {(p, f): int(u) for p, f, u in sesion.execute(
        select(VentaDiaria.producto_id, VentaDiaria.fecha_local, VentaDiaria.unidades_vendidas).where(
            VentaDiaria.producto_id.in_(productos), VentaDiaria.fecha_local >= min(fechas) - timedelta(days=7),
            VentaDiaria.fecha_local < max(fechas), VentaDiaria.unidades_vendidas.is_not(None)))}

    def regla_manual(producto_id: int, fecha: date) -> float | None:
        semana = historial.get((producto_id, fecha - timedelta(days=7)))
        if semana is not None:
            return float(semana)
        previos = [historial[(producto_id, fecha - timedelta(days=d))] for d in range(1, 8)
                   if (producto_id, fecha - timedelta(days=d)) in historial]
        return float(round(sum(previos) / len(previos))) if previos else None

    def metricas(lista: list[tuple[float, float]]) -> dict | None:
        if not lista:
            return None
        real = sum(r for _, r in lista)
        error = sum(abs(r - p) for p, r in lista)
        return {"mae": round(error / len(lista), 4), "wape_pct": _pct(error, real),
                "unidades_faltantes": int(sum(max(0, r - p) for p, r in lista)),
                "unidades_sobrantes": int(sum(max(0, p - r) for p, r in lista))}

    comunes_modelo, comunes_base = [], []
    for (producto_id, fecha), (previsto, real) in pares.items():
        base = regla_manual(producto_id, fecha)
        if base is None:
            continue
        comunes_modelo.append((float(previsto), float(real)))
        comunes_base.append((base, float(real)))
    todos = [(float(p), float(r)) for p, r in pares.values()]
    modelo_comun, base_comun = metricas(comunes_modelo), metricas(comunes_base)
    return {
        "pares": len(pares), "modelo": metricas(todos),
        "pares_con_linea_base": len(comunes_modelo), "modelo_en_pares_comunes": modelo_comun, "linea_base": base_comun,
        "mejora_wape_puntos": (round(base_comun["wape_pct"] - modelo_comun["wape_pct"], 2)
                               if base_comun and modelo_comun and base_comun["wape_pct"] is not None
                               and modelo_comun["wape_pct"] is not None else None),
        "regla_linea_base": "Mismo día de la semana anterior; si no hubo registro, promedio de los 7 días previos.",
    }


def control(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.operaciones.modelos import AvisoOperacion

    inicio, fin = _limites(desde, hasta)
    avisos = list(sesion.scalars(select(AvisoOperacion).where(AvisoOperacion.creado_en >= inicio, AvisoOperacion.creado_en < fin)))
    def contar(prefijo):
        grupo = [a for a in avisos if a.clave.startswith(prefijo)]
        return {"total": len(grupo), "resueltos": sum(1 for a in grupo if a.resolucion)}
    return {"avisos": len(avisos), "fallos_definitivos": contar("tarea-fallida:"),
            "desviaciones": contar("desviacion-pronostico:"), "merma": contar("merma-vencida:"),
            "riesgo_excedente": contar("excedente:"),
            "proveedor": {"total": sum(1 for a in avisos if a.clave.startswith(("sin-respuesta:", "entrega-pendiente:", "recepcion:"))),
                          "resueltos": sum(1 for a in avisos if a.resolucion and a.clave.startswith(("sin-respuesta:", "entrega-pendiente:", "recepcion:")))}}


def compras(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.compras.modelos import EnvioPedido, PedidoCompra

    inicio, fin = _limites(desde, hasta)
    pedidos = list(sesion.scalars(select(PedidoCompra).where(PedidoCompra.creado_en >= inicio, PedidoCompra.creado_en < fin)))
    ids = [p.id for p in pedidos]
    envios = list(sesion.scalars(select(EnvioPedido).where(EnvioPedido.pedido_id.in_(ids)))) if ids else []
    por_estado: dict[str, int] = {}
    for p in pedidos:
        por_estado[p.estado] = por_estado.get(p.estado, 0) + 1
    tiempos = [s for s in (_segundos(e.creado_en, e.fin_en) for e in envios if e.estado == "ENVIADO") if s is not None]
    return {"pedidos": len(pedidos), "por_estado": por_estado,
            "enviados": por_estado.get("ENVIADO", 0),
            "aprobacion_a_envio_mediana_s": round(statistics.median(tiempos), 2) if tiempos else None,
            "envios_inciertos": sum(1 for e in envios if e.estado == "PENDIENTE_VERIFICACION")}


def historial_operativo(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.ventas.cierre import CANALES
    from app.modules.ventas.modelos_caja import LineaTicketVenta, TicketVenta
    from app.modules.ventas.modelos import RevisionVenta, VentaDiaria

    por_producto_fecha = (
        select(TicketVenta.fecha_local, LineaTicketVenta.producto_id,
               func.sum(LineaTicketVenta.cantidad).label("unidades"))
        .join(TicketVenta, TicketVenta.id == LineaTicketVenta.ticket_id)
        .where(TicketVenta.estado == "CONFIRMADA", TicketVenta.canal.in_(CANALES),
               TicketVenta.fecha_local.between(desde, hasta))
        .group_by(TicketVenta.fecha_local, LineaTicketVenta.producto_id)
        .subquery()
    )
    # Mide solo las unidades observadas que corresponden a caja vigente en el mismo producto y día.
    p = por_producto_fecha.c
    unidades_del_cierre = case(
        (RevisionVenta.origen_cambio == "CIERRE",
         case((VentaDiaria.unidades_vendidas > p.unidades, p.unidades), else_=VentaDiaria.unidades_vendidas)),
        else_=0,
    )
    tickets, cerradas = sesion.execute(
        select(func.coalesce(func.sum(p.unidades), 0), func.coalesce(func.sum(unidades_del_cierre), 0))
        .select_from(por_producto_fecha)
        .outerjoin(VentaDiaria, (VentaDiaria.fecha_local == p.fecha_local) &
                   (VentaDiaria.producto_id == p.producto_id))
        .outerjoin(RevisionVenta, (RevisionVenta.venta_id == VentaDiaria.id) &
                   (RevisionVenta.numero_revision == VentaDiaria.revision_actual))
    ).one()
    return {"unidades_en_tickets": int(tickets), "unidades_cerradas_al_historial": int(cerradas),
            "cobertura_cierre_pct": _pct(int(cerradas), int(tickets))}


def notificaciones(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.notificaciones.modelos import NotificacionExterna

    inicio, fin = _limites(desde, hasta)
    filas = dict(sesion.execute(select(NotificacionExterna.estado, func.count()).where(
        NotificacionExterna.creado_en >= inicio, NotificacionExterna.creado_en < fin).group_by(NotificacionExterna.estado)).all())
    return {"por_estado": {k: int(v) for k, v in filas.items()}, "enviadas": int(filas.get("ENVIADA", 0))}


def indicadores(sesion: Session, desde: date, hasta: date) -> dict:
    from app.modules.desperdicio.servicio import resumen as resumen_merma
    from app.modules.excedentes.servicio import evaluar_riesgo, resumen as resumen_riesgo
    from app.modules.produccion.servicio import cumplimiento

    merma = resumen_merma(sesion, desde, hasta)
    produccion = cumplimiento(sesion, desde, hasta)
    riesgo = resumen_riesgo(evaluar_riesgo(sesion))
    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "automatizacion": automatizacion(sesion, desde, hasta),
        "pronostico": pronostico(sesion, desde, hasta),
        "control": control(sesion, desde, hasta),
        "compras": compras(sesion, desde, hasta),
        "historial_operativo": historial_operativo(sesion, desde, hasta),
        "merma": {k: merma[k] for k in ("unidades_producto", "valor_estimado", "tasa_merma_pct", "unidades_vendidas", "registros")},
        "produccion": {k: produccion[k] for k in ("planes", "planificado", "producido", "cumplimiento_pct", "vendido")},
        "riesgo_excedente_actual": riesgo,
        "notificaciones": notificaciones(sesion, desde, hasta),
        "referencia_as_is": {
            "actividades_automatizadas": {"as_is": "0 de 10", "to_be": "Plan, necesidades, pedidos, envío, cierre, evaluación, "
                                          "control de desviación, merma, riesgo de excedente y avisos"},
            "linea_base_historica": "docs/indicadores/linea-base.md (4 047 pares, jul–sep 2022)",
        },
    }
