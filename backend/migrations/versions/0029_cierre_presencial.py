"""Concilia cierres mixtos y distingue ausencia de cero observado.

Revision ID: 0029_cierre_presencial
Revises: 0028_sesiones_revocables
"""

import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0029_cierre_presencial"
down_revision = "0028_sesiones_revocables"
branch_labels = None
depends_on = None

ESTADO_RETIRADO = "HISTORIAL_CAMBIO"
MOTIVO = "Conciliación de cierre: solo caja presencial (ADR-009)"


def _tablas(conexion, *nombres):
    metadata = sa.MetaData()
    return [sa.Table(nombre, metadata, autoload_with=conexion, resolve_fks=False) for nombre in nombres]


def _sha(datos, *, compacto=False):
    separadores = (",", ":") if compacto else None
    return hashlib.sha256(json.dumps(datos, sort_keys=True, separators=separadores).encode()).hexdigest()


def _filas_afectadas(conexion, venta, revision_venta):
    ticket, linea, sku = _tablas(conexion, "ticket_venta", "linea_ticket_venta", "sku_producto")
    caja = sa.select(
        ticket.c.fecha_local, linea.c.producto_id,
        sa.func.sum(sa.case((ticket.c.estado == "CONFIRMADA", linea.c.cantidad), else_=0)).label("unidades"),
    ).select_from(linea.join(ticket, ticket.c.id == linea.c.ticket_id)).where(
        ticket.c.canal == "PRESENCIAL",
    ).group_by(ticket.c.fecha_local, linea.c.producto_id).subquery()
    enlace_ticket = (ticket.c.fecha_local == venta.c.fecha_local) & (linea.c.producto_id == venta.c.producto_id)
    hubo_tienda = sa.exists(sa.select(1).select_from(linea.join(ticket, ticket.c.id == linea.c.ticket_id))
                          .where(enlace_ticket, ticket.c.canal == "TIENDA"))
    tiene_sku = sa.exists(sa.select(1).where(sku.c.producto_id == venta.c.producto_id, sku.c.origen == "bakery"))
    primer_cierre = revision_venta.alias()
    primer_registro = sa.select(sa.func.min(primer_cierre.c.creado_en)).where(
        primer_cierre.c.venta_id == venta.c.id, primer_cierre.c.origen_cambio == "CIERRE",
    ).scalar_subquery()
    return conexion.execute(sa.select(
        venta.c.id, venta.c.producto_id, venta.c.fecha_local, venta.c.revision_actual,
        caja.c.unidades, primer_registro.label("desde"), tiene_sku.label("tiene_sku"),
    ).select_from(venta.join(revision_venta, (revision_venta.c.venta_id == venta.c.id) &
                             (revision_venta.c.numero_revision == venta.c.revision_actual))
                 .outerjoin(caja, (caja.c.fecha_local == venta.c.fecha_local) &
                            (caja.c.producto_id == venta.c.producto_id)))
      .where(revision_venta.c.origen_cambio == "CIERRE", hubo_tienda,
             venta.c.unidades_vendidas.is_distinct_from(caja.c.unidades))
      .order_by(venta.c.fecha_local, venta.c.producto_id)).all()


def _corregir(conexion, venta, revision_venta, filas):
    importacion, = _tablas(conexion, "importacion_venta")
    por_fecha = defaultdict(list)
    for fila in filas:
        por_fecha[fila.fecha_local].append(fila)
    ahora = datetime.now(timezone.utc)
    for fecha, grupo in por_fecha.items():
        huella = _sha([(fila.producto_id, fila.unidades) for fila in grupo], compacto=True)
        cierre_id = conexion.execute(importacion.insert().values(
            origen="CIERRE_OPERATIVO", clave_importacion=f"{fecha.isoformat()}:reconciliacion-0029",
            huella_contenido=huella, filas_aceptadas=len(grupo), estado="COMPLETADA",
        ).returning(importacion.c.id)).scalar_one()
        for fila in grupo:
            numero = fila.revision_actual + 1
            conexion.execute(revision_venta.insert().values(
                venta_id=fila.id, numero_revision=numero, unidades_vendidas=fila.unidades,
                origen_cambio="CIERRE", motivo=MOTIVO, importacion_id=cierre_id,
            ))
            conexion.execute(venta.update().where(venta.c.id == fila.id).values(
                revision_actual=numero, unidades_vendidas=fila.unidades, actualizado_en=ahora,
            ))


def _utc(instante):
    return instante if instante.tzinfo else instante.replace(tzinfo=timezone.utc)


def _revisar_modelos(conexion, filas):
    modelo, corrida = _tablas(conexion, "artefacto_modelo", "corrida_pronostico")
    invalidados = []
    for artefacto in conexion.execute(sa.select(modelo).where(modelo.c.estado == "LISTO_DEMO")):
        inicio = (artefacto.particion_json or {}).get("inicio_entrenamiento")
        inicio = date.fromisoformat(inicio) if inicio else date.min
        if any(inicio <= fila.fecha_local <= artefacto.fecha_corte_entrenamiento
               and _utc(artefacto.entrenado_en) >= _utc(fila.desde) for fila in filas):
            invalidados.append(artefacto.id)
    if invalidados:
        conexion.execute(modelo.update().where(modelo.c.id.in_(invalidados)).values(estado=ESTADO_RETIRADO))
    fechas = {fila.fecha_local for fila in filas}
    con_metricas_obsoletas = sa.select(corrida.c.modelo_id).where(corrida.c.fecha_objetivo.in_(fechas))
    conexion.execute(modelo.update().where(sa.or_(modelo.c.id.in_(con_metricas_obsoletas),
                                                   modelo.c.id.in_(invalidados))).values(metricas_json=None))


def _reservar_evaluaciones(conexion, venta, revision_venta, filas):
    modelo, corrida, pronostico, tarea, sku = _tablas(
        conexion, "artefacto_modelo", "corrida_pronostico", "pronostico", "ejecucion_automatizacion", "sku_producto",
    )
    for fecha in sorted({fila.fecha_local for fila in filas}):
        afectados = {fila.producto_id for fila in filas if fila.fecha_local == fecha}
        corridas = conexion.scalars(sa.select(corrida.c.id).select_from(
            corrida.join(modelo, modelo.c.id == corrida.c.modelo_id)
            .join(pronostico, pronostico.c.corrida_id == corrida.c.id)
        ).where(corrida.c.fecha_objetivo == fecha, modelo.c.estado == "LISTO_DEMO",
                pronostico.c.producto_id.in_(afectados), pronostico.c.estado == "DISPONIBLE").distinct()).all()
        for corrida_id in corridas:
            # Contrato EVALUAR_PRONOSTICO: snapshot completo de revisiones observadas por corrida.
            revisiones = conexion.execute(sa.select(pronostico.c.producto_id, revision_venta.c.id).select_from(
                pronostico.join(venta, (venta.c.producto_id == pronostico.c.producto_id) & (venta.c.fecha_local == fecha))
                .join(revision_venta, (revision_venta.c.venta_id == venta.c.id) &
                      (revision_venta.c.numero_revision == venta.c.revision_actual))
                .join(sku, (sku.c.producto_id == venta.c.producto_id) & (sku.c.origen == "bakery"))
            ).where(pronostico.c.corrida_id == corrida_id, venta.c.unidades_vendidas.is_not(None))
             .distinct().order_by(pronostico.c.producto_id)).all()
            pares = [list(par) for par in revisiones]
            entrada = {"corrida_id": corrida_id, "revisiones": pares}
            tipo = "EVALUAR_PRONOSTICO"
            clave = f"evaluar-corrida-{corrida_id}-{_sha(pares)[:12]}"
            if not conexion.scalar(sa.select(tarea.c.id).where(tarea.c.clave_idempotencia == clave)):
                conexion.execute(tarea.insert().values(
                    tipo=tipo, clave_idempotencia=clave,
                    huella_entrada=_sha({"tipo": tipo, "entrada": entrada}, compacto=True),
                    datos_entrada_json=entrada, estado="PENDIENTE",
                ))


def upgrade():
    for nombre in ("venta_diaria", "revision_venta"):
        with op.batch_alter_table(nombre) as tabla:
            tabla.alter_column("unidades_vendidas", existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table("artefacto_modelo") as tabla:
        tabla.drop_constraint("ck_artefacto_modelo_estado", type_="check")
        tabla.create_check_constraint("ck_artefacto_modelo_estado", "estado IN ('LISTO_DEMO', 'HISTORIAL_CAMBIO')")

    conexion = op.get_bind()
    venta, revision_venta = _tablas(conexion, "venta_diaria", "revision_venta")
    filas = _filas_afectadas(conexion, venta, revision_venta)
    if filas:
        _corregir(conexion, venta, revision_venta, filas)
        para_ml = [fila for fila in filas if fila.tiene_sku]
        if para_ml:
            _revisar_modelos(conexion, para_ml)
            _reservar_evaluaciones(conexion, venta, revision_venta, para_ml)


def downgrade():
    conexion = op.get_bind()
    venta, revision_venta, importacion = _tablas(conexion, "venta_diaria", "revision_venta", "importacion_venta")
    # Una versión anterior no puede representar una revisión sin observación ni el retiro del modelo.
    if (conexion.scalar(sa.select(importacion.c.id).where(
            importacion.c.clave_importacion.endswith(":reconciliacion-0029")).limit(1))
            or conexion.scalar(sa.select(revision_venta.c.id).where(revision_venta.c.unidades_vendidas.is_(None)).limit(1))
            or conexion.scalar(sa.select(venta.c.id).where(venta.c.unidades_vendidas.is_(None)).limit(1))):
        raise RuntimeError("Hay cierres conciliados. Para volver a 0028, restaura el respaldo previo.")
    with op.batch_alter_table("artefacto_modelo") as tabla:
        tabla.drop_constraint("ck_artefacto_modelo_estado", type_="check")
        tabla.create_check_constraint("ck_artefacto_modelo_estado", "estado = 'LISTO_DEMO'")
    for nombre in ("revision_venta", "venta_diaria"):
        with op.batch_alter_table(nombre) as tabla:
            tabla.alter_column("unidades_vendidas", existing_type=sa.Integer(), nullable=False)
