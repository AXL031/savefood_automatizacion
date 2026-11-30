"""FUN-004: anular una tanda devuelve insumos, retira el lote y libera lo pendiente del plan."""
from datetime import datetime, timezone

from sqlalchemy import func, select

from test_api_inicializacion_ventas import cliente  # noqa: F401
from test_operacion_integrada import configurar
from test_planificacion_m02 import escenario, solicitar  # noqa: F401
from app.modules.inventario.modelos import LoteIngrediente, LoteProducto, MovimientoInventario
from app.modules.operaciones.modelos import RegistroOperacion


def _tanda(c, operador, plan, pid, clave, cantidad):
    r = c.post("/api/v1/operaciones/producciones", headers=operador, json={
        "clave_idempotencia": clave, "plan_id": plan, "fecha": "2022-08-24",
        "lineas": [{"producto_id": pid, "cantidad": cantidad, "fecha_caducidad": "2022-08-24"}]})
    assert r.status_code == 200, r.text
    return r.json()["datos"]


def test_anular_tanda_compensa_y_libera_el_plan(escenario):
    c, sesiones, admin, operador, _, ids = escenario
    pid = ids["baguette"]; configurar(c, admin, pid)
    plan = solicitar(escenario).json()["datos"]["id"]
    with sesiones() as s:
        insumo_inicial = s.scalar(select(LoteIngrediente.saldo_disponible))
    tanda = _tanda(c, operador, plan, pid, "tanda-anulable", 6)
    ruta = f"/api/v1/operaciones/producciones/{tanda['id']}/anular"

    assert c.post(ruta, headers=operador, json={"motivo": "Captura duplicada"}).status_code == 403
    assert c.post(ruta, headers=admin, json={"motivo": "x"}).status_code == 422
    assert c.post("/api/v1/operaciones/producciones/99999/anular", headers=admin, json={"motivo": "No existe"}).status_code == 404

    r = c.post(ruta, headers=admin, json={"motivo": "Captura duplicada"})
    assert r.status_code == 200, r.text
    anulacion = r.json()["datos"]["anulacion"]
    assert anulacion["motivo"] == "Captura duplicada" and len(anulacion["movimientos"]) >= 2
    # Repetir no compensa dos veces.
    assert c.post(ruta, headers=admin, json={"motivo": "Captura duplicada"}).json()["datos"]["anulacion"] == anulacion

    with sesiones() as s:
        assert s.get(LoteProducto, tanda["lineas"][0]["lote_id"]).saldo_disponible == 0
        assert s.scalar(select(LoteIngrediente.saldo_disponible)) == insumo_inicial
        ajustes = s.scalars(select(MovimientoInventario).where(MovimientoInventario.clave_operacion.like(f"anula-op:{tanda['id']}:%"))).all()
        assert ajustes and all(m.tipo == "AJUSTE" and "tanda" in m.motivo for m in ajustes)
        assert s.scalar(select(func.count()).select_from(RegistroOperacion)) == 1  # El registro original se conserva.
    # La cantidad anulada vuelve a estar pendiente: se puede producir otra vez la misma cantidad.
    _tanda(c, operador, plan, pid, "tanda-corregida", 6)


def test_no_anula_una_tanda_con_ventas(escenario, monkeypatch):
    from app.modules.ventas import caja
    c, sesiones, admin, operador, _, ids = escenario
    pid = ids["baguette"]; configurar(c, admin, pid)
    monkeypatch.setattr(caja, "ahora", lambda: datetime(2022, 8, 24, 15, tzinfo=timezone.utc))
    plan = solicitar(escenario).json()["datos"]["id"]
    tanda = _tanda(c, operador, plan, pid, "tanda-vendida", 2)
    assert c.put(f"/api/v1/ventas/precios/{pid}", headers=admin, json={
        "clave_idempotencia": "precio-tanda-001", "precio": "2.00", "version_actual": 0}).status_code == 200
    cot = c.post("/api/v1/ventas/cotizaciones", headers=operador, json={
        "clave_idempotencia": "cotizar-tanda-001", "lineas": [{"producto_id": pid, "cantidad": 1}]}).json()["datos"]
    assert c.post("/api/v1/ventas/tickets", headers=operador, json={
        "clave_idempotencia": "ticket-tanda-001", "cotizacion_id": cot["id"], "total_revisado": cot["total"],
        "cobro_presencial": {"medio": "EFECTIVO", "importe_recibido": cot["total"]}}).status_code == 201
    r = c.post(f"/api/v1/operaciones/producciones/{tanda['id']}/anular", headers=admin, json={"motivo": "Error de captura"})
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "TANDA_CON_MOVIMIENTOS"
    with sesiones() as s:
        assert s.get(LoteProducto, tanda["lineas"][0]["lote_id"]).saldo_disponible == 1
        assert s.scalar(select(func.count()).select_from(MovimientoInventario)
                        .where(MovimientoInventario.clave_operacion.like("anula-op:%"))) == 0


def test_no_anula_tanda_si_dos_ajustes_recuperan_el_saldo(escenario):
    from app.modules.inventario.operacion import movimiento

    c, sesiones, admin, operador, _, ids = escenario
    pid = ids["baguette"]
    configurar(c, admin, pid)
    plan = solicitar(escenario).json()["datos"]["id"]
    tanda = _tanda(c, operador, plan, pid, "tanda-con-ajustes", 6)
    with sesiones.begin() as s:
        lote = s.get(LoteProducto, tanda["lineas"][0]["lote_id"])
        movimiento(s, lote, -1, "AJUSTE", "qa-ajuste-negativo", lote.fecha_ingreso, None, "Corrección")
        movimiento(s, lote, 1, "AJUSTE", "qa-ajuste-positivo", lote.fecha_ingreso, None, "Corrección")
    r = c.post(f"/api/v1/operaciones/producciones/{tanda['id']}/anular", headers=admin,
               json={"motivo": "Revisar tanda"})
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "TANDA_CON_MOVIMIENTOS"
