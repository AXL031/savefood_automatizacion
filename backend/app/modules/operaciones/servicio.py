"""Producción por tandas y registro operativo; sin commit ni red."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from sqlalchemy import select
from app.core.errores import ErrorAPI
from app.modules.planificacion.modelos import PlanProduccion, ElementoPlan
from app.modules.inventario.operacion import bloquear_catalogo, consumir_ingredientes, abrir_produccion
from .modelos import RegistroOperacion, AvisoOperacion, ConfiguracionOperacion


def utc(valor):
    return valor.replace(tzinfo=timezone.utc) if valor.tzinfo is None else valor.astimezone(timezone.utc)


def configuracion(s, crear=True):
    if crear and s.bind.dialect.name == 'postgresql':
        from sqlalchemy import text
        s.execute(text('SELECT pg_advisory_xact_lock(2810202601)'))
    c = s.get(ConfiguracionOperacion, 1)
    if c is None:
        c = ConfiguracionOperacion(id=1, datos={'reloj': 'ACTUAL', 'fecha_escenario': None, 'hora_escenario': '17:15', 'producto_ids': [], 'habilitada': False}, proxima_revision=None)
        if crear:
            s.add(c); s.flush()
    return c


def fecha_operativa(s):
    from zoneinfo import ZoneInfo
    from app.modules.negocios.servicio import zona_horaria_negocio
    c = configuracion(s, crear=False).datos
    return date.fromisoformat(c['fecha_escenario']) if c['reloj'] == 'ESCENARIO' and c.get('fecha_escenario') else datetime.now(ZoneInfo(zona_horaria_negocio(s))).date()


def aviso(s, clave, titulo, datos):
    previo = s.scalar(select(AvisoOperacion).where(AvisoOperacion.clave == clave))
    if previo: return previo
    a = AvisoOperacion(clave=clave, titulo=titulo, datos=datos, leido=False)
    s.add(a); s.flush(); return a


def previo(s, clave, tipo, entrada, usuario_id=None):
    if s.bind.dialect.name == 'postgresql':
        import hashlib
        from sqlalchemy import text
        llave = int.from_bytes(hashlib.sha256(('operaciones:' + clave).encode()).digest()[:8], 'big', signed=True)
        s.execute(text('SELECT pg_advisory_xact_lock(:llave)'), {'llave': llave})
    p = s.scalar(select(RegistroOperacion).where(RegistroOperacion.clave == clave))
    if p and (p.tipo, p.solicitud, p.usuario_id) != (tipo, entrada, usuario_id):
        raise ErrorAPI(409, 'CLAVE_REUTILIZADA', 'La clave ya corresponde a otra operación, contenido o persona.')
    return p


def nuevo(s, clave, tipo, entrada, fecha, usuario_id=None, plan_id=None):
    p = RegistroOperacion(clave=clave, tipo=tipo, solicitud=entrada, resultado={}, fecha=fecha,
        usuario_id=usuario_id, plan_id=plan_id)
    s.add(p); s.flush(); return p


def producidos(s, plan_id):
    total = {}
    for r in s.scalars(select(RegistroOperacion).where(RegistroOperacion.plan_id == plan_id, RegistroOperacion.tipo == 'PRODUCCION')):
        if r.resultado.get('anulacion'):  # FUN-004: una tanda anulada devuelve su cantidad a lo pendiente del plan.
            continue
        for l in r.resultado.get('lineas', []): total[l['producto_id']] = total.get(l['producto_id'], 0) + l['cantidad']
    return total


def anular_produccion(s, registro_id, motivo, usuario_id):
    """Anula una tanda (FUN-004): retira el lote fabricado y devuelve los insumos a sus lotes.

    Solo si el lote producido conserva todo su saldo (sin ventas, mermas, ajustes ni reservas);
    si no, la corrección es un ajuste explícito. Compensa con movimientos AJUSTE enlazados al
    registro original, que se conserva marcado. Idempotente: repetir devuelve la anulación previa.
    """
    from app.modules.inventario.modelos import LoteIngrediente, LoteProducto, MovimientoInventario
    from app.modules.inventario.operacion import movimiento
    from app.modules.inventario.reservas import cantidades_reservadas

    r = s.scalar(select(RegistroOperacion).where(RegistroOperacion.id == registro_id).with_for_update()
                 .execution_options(populate_existing=True))
    if not r or r.tipo != 'PRODUCCION':
        raise ErrorAPI(404, 'PRODUCCION_NO_ENCONTRADA', 'La tanda no existe.')
    if r.resultado.get('anulacion'):
        return r
    motivo = (motivo or '').strip()
    if len(motivo) < 5:
        raise ErrorAPI(422, 'MOTIVO_REQUERIDO', 'Indica el motivo de la anulación (al menos 5 caracteres).')
    fecha = fecha_operativa(s)
    lotes = {l['lote_id']: l for l in r.resultado.get('lineas', [])}
    filas = {x.id: x for x in s.scalars(select(LoteProducto).where(LoteProducto.id.in_(sorted(lotes))).order_by(LoteProducto.id)
                                         .with_for_update().execution_options(populate_existing=True))}
    reservadas = cantidades_reservadas(s, list(lotes))
    movimientos_originales = [linea['movimiento_id'] for linea in lotes.values()]
    lotes_modificados = set(s.scalars(select(MovimientoInventario.lote_producto_id).where(
        MovimientoInventario.lote_producto_id.in_(lotes),
        MovimientoInventario.id.not_in(movimientos_originales),
    ).distinct()))
    for lote_id, linea in lotes.items():
        lote = filas.get(lote_id)
        if (not lote or lote.saldo_disponible != linea['cantidad']
                or lote_id in lotes_modificados or reservadas.get(lote_id)):
            raise ErrorAPI(409, 'TANDA_CON_MOVIMIENTOS',
                           'El lote de esta tanda ya tuvo ventas, mermas, ajustes o reservas; corrígelo con un ajuste de inventario.')
    texto = f'Anulación de la tanda #{r.id}: {motivo}'
    movs = []
    for lote_id, linea in sorted(lotes.items()):
        movs.append(movimiento(s, filas[lote_id], -linea['cantidad'], 'AJUSTE', f'anula-op:{r.id}:p:{lote_id}', fecha, usuario_id, texto))
    consumos = list(s.scalars(select(MovimientoInventario).where(
        MovimientoInventario.id.in_(r.resultado.get('movimientos_ingredientes', []))).order_by(MovimientoInventario.id)))
    for m in consumos:
        lote = s.scalar(select(LoteIngrediente).where(LoteIngrediente.id == m.lote_ingrediente_id).with_for_update()
                        .execution_options(populate_existing=True))
        movs.append(movimiento(s, lote, -m.delta, 'AJUSTE', f'anula-op:{r.id}:i:{m.id}', fecha, usuario_id, texto))
    r.resultado = {**r.resultado, 'anulacion': {'motivo': motivo, 'usuario_id': usuario_id, 'fecha': fecha.isoformat(),
                                                'anulada_en': datetime.now(timezone.utc).isoformat(), 'movimientos': movs}}
    s.flush()
    return r


def producir(s, entrada, usuario_id):
    plan = s.scalar(select(PlanProduccion).where(PlanProduccion.id == entrada['plan_id']).with_for_update())
    if not plan: raise ErrorAPI(404, 'PLAN_NO_ENCONTRADO', 'El plan no existe.')
    if p := previo(s, entrada['clave_idempotencia'], 'PRODUCCION', entrada, usuario_id): return p
    fecha = date.fromisoformat(entrada['fecha'])
    if fecha != fecha_operativa(s): raise ErrorAPI(422, 'FECHA_OPERATIVA', 'Registra la producción en la fecha operativa configurada.')
    if plan.fecha_objetivo != fecha: raise ErrorAPI(409, 'FECHA_PLAN_DISTINTA', 'Selecciona un plan de la fecha operativa; no fabriques con un plan histórico de otra fecha.')
    elementos = {e.producto_id: e for e in s.scalars(select(ElementoPlan).where(ElementoPlan.plan_id == plan.id))}
    hechos, requeridos = producidos(s, plan.id), {}
    for linea in entrada['lineas']:
        e = elementos.get(linea['producto_id'])
        if not e or e.cantidad_producir is None or not e.receta_json:
            raise ErrorAPI(409, 'PRODUCTO_NO_PRODUCIBLE', 'El producto no tiene cálculo y receta conservados en el plan.')
        if linea['cantidad'] > e.cantidad_producir - hechos.get(e.producto_id, 0):
            raise ErrorAPI(409, 'EXCEDE_PLAN', 'La tanda supera la cantidad pendiente del plan.')
        if not fecha <= date.fromisoformat(linea['fecha_caducidad']) <= fecha + timedelta(days=4):
            raise ErrorAPI(422, 'CADUCIDAD_INVALIDA', 'La caducidad debe estar entre la fecha de producción y cuatro días después.')
        for i in e.receta_json['lineas']:
            requeridos[i['ingrediente_id']] = requeridos.get(i['ingrediente_id'], Decimal(0)) + Decimal(i['cantidad_por_unidad']) * linea['cantidad']
    requeridos = {i: n.quantize(Decimal('.001'), rounding=ROUND_CEILING) for i, n in requeridos.items()}
    bloquear_catalogo(s, [l['producto_id'] for l in entrada['lineas']], requeridos)
    r = nuevo(s, entrada['clave_idempotencia'], 'PRODUCCION', entrada, fecha, usuario_id, plan_id=plan.id)
    movimientos = consumir_ingredientes(s, requeridos, fecha, f'op:{r.id}', usuario_id)
    lineas = []
    for l in entrada['lineas']:
        lote, mid = abrir_produccion(s, l['producto_id'], l['cantidad'], fecha, date.fromisoformat(l['fecha_caducidad']), f'PROD-{r.id}-{l["producto_id"]}', usuario_id)
        lineas.append({**l, 'lote_id': lote, 'movimiento_id': mid})
    r.resultado = {'lineas': lineas, 'consumos': {str(i): str(n) for i,n in requeridos.items()}, 'movimientos_ingredientes': movimientos}
    s.flush(); return r

