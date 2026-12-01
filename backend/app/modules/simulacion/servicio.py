"""Simulador de operación continua para la instalación de demostración.

Orquesta carga inicial, precios/fichas, relleno histórico hasta ayer,
planificación diaria, producción por tandas y ventas en vivo por caja y tienda,
siempre usando las fronteras públicas de cada módulo.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errores import ErrorAPI
from app.modules.autenticacion.modelos import Usuario
from app.modules.automatizaciones.modelos import ProgramacionDemo
from app.modules.automatizaciones.servicio import programar_propuesta
from app.modules.comercio.catalogo import (
    configuracion as configuracion_comercio,
    cotizar as cotizar_comercio,
    guardar_ficha,
)
from app.modules.comercio.esquemas import (
    ConfirmarVenta as ConfirmarVentaTienda,
    Consulta as ConsultaTienda,
    CrearReserva as CrearReservaTienda,
    Ficha as FichaTienda,
    Linea as LineaTienda,
    PagoVerificado,
)
from app.modules.comercio.modelos import PublicacionProducto
from app.modules.comercio.reservas import crear as crear_reserva_tienda
from app.modules.ingredientes.servicio import obtener_ingredientes
from app.modules.inicializacion.servicio import (
    ESTADO_DATOS_CARGADOS,
    ESTADO_ENTRENANDO,
    ESTADO_MODELO_LISTO,
    ESTADO_PENDIENTE,
    confirmar_carga,
    leer_estado as leer_estado_carga,
    skus_curados,
    solicitar_preparacion,
)
from app.modules.inventario.servicio import (
    ServicioInventarioV01,
    consultar_disponibilidad,
    registrar_recepcion_ingrediente,
)
from app.modules.inventario.ventas import disponibilidad_para_venta
from app.modules.negocios.servicio import zona_horaria_negocio
from app.modules.operaciones.esquemas import LineaProduccion, Produccion
from app.modules.operaciones.servicio import fecha_operativa, producidos, producir
from app.modules.planificacion.modelos import ElementoPlan, PlanProduccion
from app.modules.productos.modelos import Producto
from app.modules.productos.servicio import listar_skus_bakery
from app.modules.pronosticos.modelos import Pronostico
from app.modules.pronosticos.servicio import modelo_listo
from app.modules.recetas.servicio import ServicioRecetasM01
from app.modules.ventas.caja import (
    catalogo_caja,
    cotizar as cotizar_caja,
    guardar_precio,
    registrar_ticket,
)
from app.modules.ventas.cierre import cerrar_dia, fecha_local_negocio
from app.modules.ventas.esquemas_caja import (
    CobroPresencial,
    CotizarVenta,
    LineaCotizar,
    PrecioCrear,
    RegistrarVenta,
)
from app.modules.ventas.modelos import ImportacionVenta, VentaDiaria
from app.modules.ventas.modelos_caja import LineaTicketVenta, TicketVenta
from app.modules.ventas.servicio import registrar_ventas_diarias
from app.modules.ventas.tienda import registrar as registrar_venta_tienda

from .modelos import EstadoSimulacion

logger = logging.getLogger(__name__)

HORA_PLAN = time(6, 30)
HORA_APERTURA = time(7, 0)
HORA_CIERRE = time(21, 0)
PROPORCION_TIENDA = 0.25
TICKETS_POR_MINUTO = 4
ORIGEN_RELLENO = "SIMULACION"


def habilitada() -> bool:
    return os.getenv("SIMULACION_HABILITADA", "0") == "1"


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _datos_dir() -> Path:
    configurado = os.getenv("SIMULACION_DATOS_DIR")
    if configurado:
        return Path(configurado)
    for padre in Path(__file__).resolve().parents:
        candidato = padre / "datos_carga"
        if candidato.is_dir():
            return candidato
    return Path("/code/datos_carga")


def estado(s: Session) -> EstadoSimulacion:
    est = s.get(EstadoSimulacion, 1)
    if est is None:
        est = EstadoSimulacion(id=1, pausada=False, intensidad=Decimal("1.00"), datos={})
        s.add(est)
        s.flush()
    return est


ADMIN_CORREO_DEFECTO = "admin@foodsave.pe"
ADMIN_CLAVE_DEFECTO = "FoodSaveDemo2026!"
HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1"}


def _web_local() -> bool:
    """La clave pública solo se admite si la web se publica en el propio equipo (ARQ-008)."""
    from urllib.parse import urlparse

    base = os.getenv("PUBLIC_BASE_URL") or os.getenv("FRONTEND_ORIGIN") or "http://localhost"
    return (urlparse(base).hostname or "").lower() in HOSTS_LOCALES


def administrador_demo(s: Session) -> bool:
    """Crea el administrador fijo de demostración si aún no existe.

    Solo en la instalación de demostración (SIMULACION_HABILITADA=1): la clave por defecto es
    pública en el repositorio, así que nunca se crea en la instalación habitual ni en un despliegue.
    """
    from pwdlib import PasswordHash

    if not habilitada():
        return False

    correo = (os.getenv("SIMULACION_ADMIN_CORREO") or ADMIN_CORREO_DEFECTO).strip().lower()
    clave = os.getenv("SIMULACION_ADMIN_CLAVE") or ADMIN_CLAVE_DEFECTO
    if not correo or len(clave) < 12:
        return False
    if clave == ADMIN_CLAVE_DEFECTO and not _web_local():
        logging.getLogger("foodsave.simulacion").warning(
            "Cuenta demo no creada: la clave por defecto es pública y la web no es local. Define SIMULACION_ADMIN_CLAVE.")
        return False
    if s.scalar(select(Usuario.id).where(func.lower(Usuario.correo) == correo)):
        return False
    s.add(
        Usuario(
            correo=correo,
            nombre="Administrador demo",
            rol="ADMINISTRADOR",
            activo=True,
            hash_contrasena=PasswordHash.recommended().hash(clave),
        )
    )
    s.flush()
    return True


def usuario_caja(s: Session) -> Usuario:
    admin = s.scalar(
        select(Usuario)
        .where(Usuario.activo.is_(True), Usuario.rol == "ADMINISTRADOR")
        .order_by(Usuario.id)
    )
    if admin is not None:
        return admin
    cualquiera = s.scalar(select(Usuario).where(Usuario.activo.is_(True)).order_by(Usuario.id))
    if cualquiera is not None:
        return cualquiera
    administrador_demo(s)
    admin = s.scalar(select(Usuario).where(Usuario.activo.is_(True)).order_by(Usuario.id))
    if admin is not None:
        return admin
    from pwdlib import PasswordHash

    u = Usuario(
        correo="simulacion@foodsave.local",
        nombre="Simulador FoodSave",
        rol="ADMINISTRADOR",
        activo=True,
        hash_contrasena=PasswordHash.recommended().hash(uuid4().hex + uuid4().hex),
    )
    s.add(u)
    s.flush()
    return u


def asegurar_carga(s: Session) -> dict:
    est = leer_estado_carga(s)
    if est.estado == ESTADO_PENDIENTE:
        raiz = _datos_dir()
        nombres = ("productos.csv", "ingredientes.csv", "recetas.csv", "stock_inicial.csv", "ventas.csv")
        faltantes = [n for n in nombres if not (raiz / n).is_file()]
        if faltantes:
            return {"estado": est.estado, "cargada": False, "faltantes": faltantes}
        archivos = {n: (raiz / n).read_bytes() for n in nombres}
        fecha_obj = date.fromisoformat(os.getenv("SIMULACION_FECHA_OBJETIVO_CARGA", "2026-09-30"))
        fecha_stock = date.fromisoformat(os.getenv("SIMULACION_FECHA_STOCK_CARGA", "2026-09-29"))
        informe = confirmar_carga(
            s,
            archivos,
            fecha_obj,
            fecha_stock,
            "sim-carga-inicial",
            skus_curados(),
            puerto_recetas=ServicioRecetasM01(),
            puerto_inventario=ServicioInventarioV01(),
        )
        est = leer_estado_carga(s)
        return {"estado": est.estado, "cargada": True, "productos": informe.productos, "ventas": informe.ventas_diarias}

    if est.estado == ESTADO_DATOS_CARGADOS and not est.preparacion_ejecucion_id:
        solicitar_preparacion(s)
        est = leer_estado_carga(s)

    return {"estado": est.estado, "cargada": False}


def _cargar_mapa_precios() -> dict[str, str]:
    ruta = _datos_dir() / "referencias" / "precios_estimados_ventas_pen.csv"
    if not ruta.is_file():
        return {}
    precios: dict[str, str] = {}
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f):
            cod = (fila.get("codigo") or "").strip()
            p = (fila.get("precio_pen") or "").strip()
            if cod and p:
                try:
                    val = Decimal(p)
                    if val > 0:
                        precios[cod] = f"{val:.2f}"
                except Exception:
                    continue
    return precios


def asegurar_base(s: Session) -> dict:
    administrador_demo(s)
    caja = usuario_caja(s)
    configuracion_comercio(s, crear=True)
    productos = list(s.scalars(select(Producto).where(Producto.activo.is_(True)).order_by(Producto.id)))
    if not productos:
        return {"precios": 0, "fichas": 0}

    cat = catalogo_caja(s)["productos"]
    con_precio = {p["id"] for p in cat if p["precio"] is not None}
    mapa_precios = _cargar_mapa_precios()
    nuevos_precios = 0
    for prod in productos:
        if prod.id not in con_precio:
            precio = mapa_precios.get(prod.codigo, "12.00")
            guardar_precio(
                s,
                prod.id,
                PrecioCrear(clave_idempotencia=f"sim-precio-{prod.id}", precio=precio, version_actual=0),
                caja,
            )
            nuevos_precios += 1

    fichas_existentes = {
        f.producto_id: f
        for f in s.scalars(select(PublicacionProducto).where(PublicacionProducto.producto_id.in_([p.id for p in productos])))
    }
    nuevas_fichas = 0
    for prod in productos:
        f = fichas_existentes.get(prod.id)
        if f is None or not f.publicado:
            version = f.version if f else 0
            guardar_ficha(
                s,
                prod.id,
                FichaTienda(
                    version_actual=version,
                    publicado=True,
                    categoria="otros",
                    descripcion=f"Producto artesanal {prod.nombre}.",
                    presentacion="Unidad",
                    imagen="",
                ),
                caja,
            )
            nuevas_fichas += 1

    return {"precios": nuevos_precios, "fichas": nuevas_fichas}


def _dias_con_tickets_abiertos(s: Session, antes_de: date) -> list[date]:
    filas = s.scalars(
        select(TicketVenta.fecha_local)
        .where(TicketVenta.fecha_local < antes_de, TicketVenta.estado == "CONFIRMADA")
        .distinct()
        .order_by(TicketVenta.fecha_local)
    ).all()
    return list(filas)


def asegurar_historial(s: Session, instante: datetime) -> dict:
    hoy = fecha_local_negocio(s, instante)
    ayer = hoy - timedelta(days=1)

    cerrados: list[str] = []
    for dia in _dias_con_tickets_abiertos(s, hoy):
        try:
            res = cerrar_dia(s, dia, instante=instante)
            if not res.repetido and (res.creadas or res.actualizadas):
                cerrados.append(dia.isoformat())
        except ErrorAPI as exc:
            logger.info("No se pudo cerrar %s durante relleno: %s", dia, exc.codigo)

    ultimo = s.scalar(select(func.max(VentaDiaria.fecha_local)).where(VentaDiaria.unidades_vendidas.is_not(None)))
    if ultimo is None:
        return {"ultimo_dia_previo": None, "cerrados_con_tickets": cerrados, "simulados": [], "hasta": None}

    if ultimo >= ayer:
        return {
            "ultimo_dia_previo": ultimo.isoformat(),
            "cerrados_con_tickets": cerrados,
            "simulados": [],
            "hasta": ultimo.isoformat(),
        }

    productos = list(listar_skus_bakery(s).keys())
    if not productos:
        return {
            "ultimo_dia_previo": ultimo.isoformat(),
            "cerrados_con_tickets": cerrados,
            "simulados": [],
            "hasta": ultimo.isoformat(),
        }

    inicio_ref = ultimo - timedelta(days=27)
    base_filas = s.execute(
        select(VentaDiaria.producto_id, VentaDiaria.fecha_local, VentaDiaria.unidades_vendidas).where(
            VentaDiaria.producto_id.in_(productos),
            VentaDiaria.fecha_local.between(inicio_ref, ultimo), VentaDiaria.unidades_vendidas.is_not(None),
        )
    ).all()

    por_prod_dia_sem: dict[tuple[int, int], list[int]] = defaultdict(list)
    por_prod: dict[int, list[int]] = defaultdict(list)
    for pid, f_loc, u in base_filas:
        por_prod_dia_sem[(pid, f_loc.weekday())].append(u)
        por_prod[pid].append(u)

    # Si tampoco hay en las últimas 4 semanas para algún producto, usar promedio general o 0
    diarios: dict[tuple[int, date], int] = {}
    dias_simulados: list[str] = []
    d = ultimo + timedelta(days=1)
    while d <= ayer:
        dias_simulados.append(d.isoformat())
        w = d.weekday()
        for pid in productos:
            muestras = por_prod_dia_sem.get((pid, w)) or por_prod.get(pid)
            if not muestras:
                val = 0
            else:
                base = sum(muestras) / len(muestras)
                if base <= 0:
                    val = 0
                else:
                    seed = int.from_bytes(hashlib.sha256(f"{d.isoformat()}:{pid}".encode()).digest()[:4], "big")
                    factor = 0.85 + (seed % 31) / 100.0  # 0.85 a 1.15
                    val = max(0, int(round(base * factor)))
            diarios[(pid, d)] = val
        d += timedelta(days=1)

    if diarios:
        clave = f"sim-relleno-{(ultimo + timedelta(days=1)).isoformat()}-{ayer.isoformat()}"
        huella = hashlib.sha256(
            json.dumps(sorted((f"{p}:{f.isoformat()}", u) for (p, f), u in diarios.items())).encode()
        ).hexdigest()
        registrar_ventas_diarias(
            s,
            diarios,
            clave_importacion=clave,
            huella_contenido=huella,
            filas_aceptadas=len(diarios),
            motivo=f"Relleno continuo de demostración ({dias_simulados[0]} a {ayer.isoformat()})",
            origen=ORIGEN_RELLENO,
            reutilizar_identicas=True,
        )

    return {
        "ultimo_dia_previo": ultimo.isoformat(),
        "cerrados_con_tickets": cerrados,
        "simulados": dias_simulados,
        "hasta": ayer.isoformat(),
    }


def _productos_planificables(s: Session) -> list[int]:
    return sorted(listar_skus_bakery(s).keys())


def asegurar_plan(s: Session, instante: datetime) -> dict:
    hoy = fecha_local_negocio(s, instante)
    plan = s.scalar(
        select(PlanProduccion).where(PlanProduccion.fecha_objetivo == hoy).order_by(PlanProduccion.id.desc()).limit(1)
    )
    if plan is not None:
        return {"plan": "EXISTENTE", "plan_id": plan.id}

    try:
        modelo = modelo_listo(s)
    except ErrorAPI:
        return {"plan": "SIN_MODELO"}

    clave = f"sim-plan-{hoy.isoformat()}"
    existente = s.scalar(select(ProgramacionDemo).where(ProgramacionDemo.clave_idempotencia == clave))
    if existente is not None:
        return {"plan": "PROGRAMADO", "clave": clave}

    productos = _productos_planificables(s)
    if not productos:
        return {"plan": "SIN_PRODUCTOS"}

    p = programar_propuesta(
        s,
        ejecutar_desde_utc=max(instante, ahora()) + timedelta(seconds=15),
        fecha_hora_simulada_local=datetime.combine(hoy, HORA_PLAN),
        fecha_objetivo_demo=hoy.isoformat(),
        producto_ids=productos,
        clave_idempotencia=clave,
        creado_por=usuario_caja(s).id,
        modelo_id=modelo.id,
        modo_envio_pedidos="REQUIERE_APROBACION",
        prueba_repetible=True,
    )
    return {"plan": "PROGRAMADO_AHORA", "programacion_id": p.id, "productos": len(productos)}


def asegurar_produccion(s: Session, instante: datetime) -> dict:
    hoy = fecha_local_negocio(s, instante)
    plan = s.scalar(
        select(PlanProduccion).where(PlanProduccion.fecha_objetivo == hoy).order_by(PlanProduccion.id.desc()).limit(1)
    )
    if plan is None:
        return {"produccion": "SIN_PLAN"}
    if fecha_operativa(s) != hoy:
        return {"produccion": "RELOJ_DISTINTO", "fecha_operativa": fecha_operativa(s).isoformat()}

    hechos = producidos(s, plan.id)
    elementos = list(
        s.scalars(select(ElementoPlan).where(ElementoPlan.plan_id == plan.id).order_by(ElementoPlan.producto_id))
    )
    pendientes: list[tuple[ElementoPlan, int]] = []
    for e in elementos:
        if e.estado == "CALCULADO" and e.cantidad_producir and e.receta_json:
            falta = e.cantidad_producir - hechos.get(e.producto_id, 0)
            if falta > 0:
                pendientes.append((e, falta))

    if not pendientes:
        return {"produccion": [], "plan_id": plan.id}

    caja = usuario_caja(s)
    caducidad = hoy + timedelta(days=2)
    tandas_res: list[dict] = []

    for idx in range(0, len(pendientes), 60):
        bloque = pendientes[idx : idx + 60]
        requeridos: dict[int, Decimal] = defaultdict(Decimal)
        lineas: list[LineaProduccion] = []
        for e, cant in bloque:
            lineas.append(LineaProduccion(producto_id=e.producto_id, cantidad=cant, fecha_caducidad=caducidad))
            for ing in e.receta_json["lineas"]:
                requeridos[ing["ingrediente_id"]] += Decimal(ing["cantidad_por_unidad"]) * cant

        ing_ids = sorted(requeridos)
        disp = consultar_disponibilidad(s, hoy, tipo="ingrediente", ingrediente_ids=ing_ids)
        repuestos = 0
        for ing_id in ing_ids:
            item = disp.de("ingrediente", ing_id)
            actual = item.cantidad_disponible if item and item.cantidad_disponible is not None else Decimal(0)
            necesario = requeridos[ing_id]
            if actual < necesario:
                falta_ing = (necesario - actual).quantize(Decimal("0.001")) + Decimal("10.000")
                ing_obj = obtener_ingredientes(s, [ing_id]).get(ing_id)
                if ing_obj and ing_obj.unidad_base == "unidad":
                    falta_ing = falta_ing.to_integral_value()
                registrar_recepcion_ingrediente(
                    s,
                    ingrediente_id=ing_id,
                    cantidad_base=falta_ing,
                    codigo_lote=f"SIM-ING-{hoy.strftime('%Y%m%d')}-{ing_id}-{idx}",
                    lote_informado=False,
                    fecha_ingreso=hoy,
                    fecha_caducidad=hoy + timedelta(days=30),
                    clave=f"sim-rep-{hoy.isoformat()}-{ing_id}-{idx}",
                    motivo="Reposición automática de demostración",
                    usuario_id=caja.id,
                )
                repuestos += 1

        tanda_num = idx // 60 + 1
        clave_op = f"sim-prod-{plan.id}-t{tanda_num}"
        entrada = Produccion(
            clave_idempotencia=clave_op,
            plan_id=plan.id,
            fecha=hoy,
            lineas=lineas,
        ).model_dump(mode="json")
        producir(s, entrada, caja.id)
        tandas_res.append(
            {
                "tanda": tanda_num,
                "productos": len(lineas),
                "unidades": sum(l.cantidad for l in lineas),
                "insumos_repuestos": repuestos,
            }
        )

    return {"produccion": tandas_res, "plan_id": plan.id}


def preparar(SessionLocal: sessionmaker[Session], instante: datetime | None = None) -> dict:
    """Ejecuta todas las etapas idempotentes de preparación para tener el día listo."""
    if not habilitada():
        return {"habilitada": False}
    instante = instante or ahora()
    salida: dict = {"en": instante.isoformat()}
    for etapa, funcion in (
        ("carga", asegurar_carga),
        ("base", asegurar_base),
        ("historial", lambda s: asegurar_historial(s, instante)),
        ("plan", lambda s: asegurar_plan(s, instante)),
        ("produccion", lambda s: asegurar_produccion(s, instante)),
    ):
        try:
            with SessionLocal.begin() as s:
                salida[etapa] = funcion(s)
        except Exception as exc:
            logger.exception("Etapa %s del simulador falló", etapa)
            salida[etapa] = {"error": type(exc).__name__, "detalle": str(exc)[:300]}
    with SessionLocal.begin() as s:
        est = estado(s)
        datos = dict(est.datos or {})
        datos["preparacion"] = salida
        est.datos = datos
        est.ultima_actividad = instante
        est.actualizado_en = instante
    return salida


def fraccion_del_dia(hora_local: time) -> float:
    """Curva acumulada entre HORA_APERTURA y HORA_CIERRE (0.0 a 1.0)."""
    minutos_ini = HORA_APERTURA.hour * 60 + HORA_APERTURA.minute
    minutos_fin = HORA_CIERRE.hour * 60 + HORA_CIERRE.minute
    minutos_act = hora_local.hour * 60 + hora_local.minute
    if minutos_act <= minutos_ini:
        return 0.0
    if minutos_act >= minutos_fin:
        return 1.0
    x = (minutos_act - minutos_ini) / (minutos_fin - minutos_ini)
    # Suave forma S para simular picos en media mañana y tarde.
    return round(3 * x * x - 2 * x * x * x, 4)


def _unidades_vendidas_hoy(s: Session, hoy: date) -> dict[int, int]:
    filas = s.execute(
        select(LineaTicketVenta.producto_id, func.sum(LineaTicketVenta.cantidad))
        .join(TicketVenta, TicketVenta.id == LineaTicketVenta.ticket_id)
        .where(TicketVenta.fecha_local == hoy, TicketVenta.estado == "CONFIRMADA")
        .group_by(LineaTicketVenta.producto_id)
    ).all()
    return {int(pid): int(u) for pid, u in filas}


def _meta_hoy(s: Session, hoy: date, intensidad: Decimal) -> dict[int, int]:
    plan = s.scalar(
        select(PlanProduccion).where(PlanProduccion.fecha_objetivo == hoy).order_by(PlanProduccion.id.desc()).limit(1)
    )
    metas: dict[int, int] = {}
    if plan is not None:
        for p in s.scalars(select(Pronostico).where(Pronostico.corrida_id == plan.corrida_id)):
            if p.estado == "DISPONIBLE" and p.cantidad_pronosticada is not None:
                metas[p.producto_id] = max(1, int(round(p.cantidad_pronosticada * float(intensidad))))
    return metas


def vender(SessionLocal: sessionmaker[Session], instante: datetime | None = None, rng: random.Random | None = None) -> dict:
    """Genera ventas en vivo (presenciales y tienda) según la hora del día y el stock disponible."""
    if not habilitada():
        return {"habilitada": False}
    instante = instante or ahora()
    rng = rng or random.Random()

    with SessionLocal() as s:
        est = estado(s)
        if est.pausada:
            return {"pausada": True, "tickets": 0, "unidades": 0}
        intensidad = est.intensidad
        zona = ZoneInfo(zona_horaria_negocio(s))
        local = instante.astimezone(zona)
        hoy = local.date()
        hora_loc = local.time()
        if hora_loc < HORA_APERTURA or hora_loc > HORA_CIERRE:
            return {"tickets": 0, "unidades": 0, "fuera_de_horario": True, "hora_local": hora_loc.strftime("%H:%M")}

        fraccion = fraccion_del_dia(hora_loc)
        metas = _meta_hoy(s, hoy, intensidad)
        vendidos = _unidades_vendidas_hoy(s, hoy)
        cat = catalogo_caja(s)["productos"]
        vendibles = [
            p
            for p in cat
            if p["precio"] is not None and p["disponible"] is not None and p["disponible"] > 0
        ]
        if not vendibles:
            sin_stock = sum(1 for p in cat if p["precio"] is not None and (p["disponible"] or 0) <= 0)
            res = {"tickets": 0, "unidades": 0, "tienda": 0, "errores": 0, "sin_stock": sin_stock, "hora_local": hora_loc.strftime("%H:%M"), "fraccion_dia": fraccion}
            with SessionLocal.begin() as sb:
                est_b = estado(sb)
                datos = dict(est_b.datos or {})
                datos["ventas"] = res
                est_b.datos = datos
                est_b.ultima_actividad = instante
                est_b.actualizado_en = instante
            return res

        cfg_comercio = configuracion_comercio(s)
        origen_tienda = cfg_comercio.origen if cfg_comercio else None

    # Calcular candidatos con demanda pendiente hasta este momento del día
    candidatos: list[tuple[dict, int]] = []
    for p in vendibles:
        pid = p["id"]
        meta_dia = metas.get(pid, max(2, int(round(5 * float(intensidad)))))
        objetivo_ahora = int(round(meta_dia * fraccion))
        pendiente = max(0, objetivo_ahora - vendidos.get(pid, 0))
        if pendiente > 0:
            candidatos.append((p, min(pendiente, p["disponible"])))

    if not candidatos:
        # Al menos un poco de actividad aleatoria si hay stock
        elegido = rng.choice(vendibles)
        candidatos.append((elegido, min(2, elegido["disponible"])))

    rng.shuffle(candidatos)
    tickets_creados = 0
    unidades_totales = 0
    tienda_tickets = 0
    errores = 0
    ultimo_error = None
    max_tickets = max(1, int(round(TICKETS_POR_MINUTO * float(intensidad))))

    for idx in range(min(max_tickets, len(candidatos))):
        seleccion = candidatos[idx : idx + rng.randint(1, 2)]
        lineas_dict: dict[int, int] = {}
        for p, max_c in seleccion:
            lineas_dict[p["id"]] = rng.randint(1, min(3, max_c))

        usar_tienda = origen_tienda is not None and rng.random() < PROPORCION_TIENDA
        try:
            with SessionLocal.begin() as s:
                if usar_tienda:
                    integracion_id = os.getenv("TIENDA_INTEGRACION_ID", "tienda-local")
                    consulta = ConsultaTienda(
                        origen=origen_tienda,
                        lineas=[LineaTienda(producto_id=pid, cantidad=cant) for pid, cant in sorted(lineas_dict.items())],
                    )
                    pub, _ = cotizar_comercio(s, consulta, bloquear=False)
                    pedido = uuid4()
                    res, _ = crear_reserva_tienda(
                        s,
                        CrearReservaTienda(
                            origen=origen_tienda,
                            lineas=consulta.lineas,
                            clave_idempotencia=str(pedido),
                            cotizacion_hash=pub["huella"],
                        ),
                        integracion_id,
                    )
                    pago = PagoVerificado(
                        proveedor="PAYME",
                        ambiente="PRUEBAS",
                        verificado=True,
                        operacion=f"{rng.randint(100000000000, 999999999999)}",
                        transaccion=f"SIM-{uuid4().hex[:16]}",
                        metodo=rng.choice(["CARD", "YAPE", "QR"]),
                        monto=Decimal(pub["total"]),
                        moneda="PEN",
                    )
                    registrar_venta_tienda(
                        s,
                        ConfirmarVentaTienda(
                            origen=origen_tienda,
                            reserva_id=res.id,
                            evento_id=uuid4(),
                            pedido_externo=pedido,
                            pago=pago,
                        ),
                        integracion_id,
                    )
                    tienda_tickets += 1
                else:
                    caja = usuario_caja(s)
                    clave_cot = f"sim-cot-{uuid4().hex[:16]}"
                    cot, _ = cotizar_caja(
                        s,
                        CotizarVenta(
                            clave_idempotencia=clave_cot,
                            lineas=[
                                LineaCotizar(producto_id=pid, cantidad=cant)
                                for pid, cant in sorted(lineas_dict.items())
                            ],
                        ),
                        caja,
                    )
                    total_str = f"{cot.total:.2f}"
                    medio = rng.choice(["EFECTIVO", "TARJETA", "YAPE", "QR"])
                    registrar_ticket(
                        s,
                        RegistrarVenta(
                            clave_idempotencia=f"sim-tkt-{uuid4().hex[:16]}",
                            cotizacion_id=cot.id,
                            total_revisado=total_str,
                            cobro_presencial=CobroPresencial(medio=medio, importe_recibido=total_str),
                        ),
                        caja,
                    )
                tickets_creados += 1
                unidades_totales += sum(lineas_dict.values())
        except ErrorAPI as exc:
            errores += 1
            ultimo_error = exc.codigo
        except Exception as exc:
            errores += 1
            ultimo_error = type(exc).__name__

    res_ventas: dict = {
        "tickets": tickets_creados,
        "unidades": unidades_totales,
        "tienda": tienda_tickets,
        "errores": errores,
        "sin_stock": 0,
        "hora_local": hora_loc.strftime("%H:%M"),
        "fraccion_dia": fraccion,
    }
    if ultimo_error:
        res_ventas["ultimo_error"] = ultimo_error

    with SessionLocal.begin() as s:
        est_b = estado(s)
        datos = dict(est_b.datos or {})
        datos["ventas"] = res_ventas
        est_b.datos = datos
        est_b.ultima_actividad = instante
        est_b.actualizado_en = instante
    return res_ventas


def resumen(s: Session, instante: datetime | None = None) -> dict:
    instante = instante or ahora()
    est = estado(s)
    zona = ZoneInfo(zona_horaria_negocio(s))
    local = instante.astimezone(zona)
    hoy = local.date()

    por_canal = dict(
        s.execute(
            select(TicketVenta.canal, func.count(TicketVenta.id))
            .where(TicketVenta.fecha_local == hoy, TicketVenta.estado == "CONFIRMADA")
            .group_by(TicketVenta.canal)
        ).all()
    )
    ingresos = s.scalar(
        select(func.sum(TicketVenta.total)).where(
            TicketVenta.fecha_local == hoy, TicketVenta.estado == "CONFIRMADA"
        )
    ) or Decimal("0.00")
    plan_hoy_id = s.scalar(
        select(PlanProduccion.id).where(PlanProduccion.fecha_objetivo == hoy).order_by(PlanProduccion.id.desc()).limit(1)
    )
    historial_hasta = s.scalar(select(func.max(VentaDiaria.fecha_local)).where(VentaDiaria.unidades_vendidas.is_not(None)))

    datos = est.datos or {}
    return {
        "habilitada": habilitada(),
        "pausada": est.pausada,
        "intensidad": f"{est.intensidad:.2f}",
        "ultima_actividad": est.ultima_actividad.astimezone(zona).isoformat() if est.ultima_actividad else None,
        "hoy": hoy.isoformat(),
        "hora_local": local.strftime("%H:%M"),
        "horario": f"{HORA_APERTURA.strftime('%H:%M')}\u2013{HORA_CIERRE.strftime('%H:%M')}",
        "tickets_hoy": por_canal,
        "ingresos_hoy": f"{Decimal(ingresos):.2f}",
        "plan_hoy_id": plan_hoy_id,
        "historial_hasta": historial_hasta.isoformat() if historial_hasta else None,
        "ventas": datos.get("ventas"),
        "preparacion": datos.get("preparacion"),
    }
