"""Merma real: baja automática por vencimiento, baja manual y resumen del período."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from test_entradas_productos import HOY, cuerpo, inv, cliente  # noqa: F401  (fixtures reutilizadas)
from app.modules.desperdicio import servicio
from app.modules.desperdicio.modelos import RegistroMerma
from app.modules.ingredientes.modelos import Ingrediente
from app.modules.inventario.modelos import LoteIngrediente, LoteProducto, MovimientoInventario
from app.modules.operaciones.modelos import AvisoOperacion

RUTA = "/api/v1/desperdicio"


@pytest.fixture
def merma(inv, monkeypatch):
    monkeypatch.setattr(servicio, "ahora", lambda: HOY)
    return inv


def contar(sesiones, modelo, *filtros):
    with sesiones() as s:
        return s.scalar(select(func.count()).select_from(modelo).where(*filtros))


def test_baja_automatica_de_lotes_vencidos_es_idempotente_y_avisa(merma):
    c, sesiones, admin, op, ids = merma
    with sesiones.begin() as s:
        harina = Ingrediente(codigo="HARINA-QA", nombre="Harina QA", unidad_base="g", activo=True)
        s.add(harina); s.flush()
        s.add_all([
            LoteIngrediente(ingrediente_id=harina.id, codigo_lote="H-VENCIDA", lote_informado=True,
                            fecha_caducidad=date(2026, 10, 20), saldo_disponible=Decimal("750.500")),
            LoteIngrediente(ingrediente_id=harina.id, codigo_lote="H-VIGENTE", lote_informado=True,
                            fecha_caducidad=date(2026, 11, 20), saldo_disponible=Decimal("1000")),
        ])
    # Un lote vigente del mismo producto no se toca.
    assert c.post("/api/v1/inventario/entradas-productos", headers=admin, json=cuerpo(merma)).status_code == 201

    assert c.post(RUTA + "/revisar-vencidos", headers=op).status_code == 403
    r = c.post(RUTA + "/revisar-vencidos", headers=admin)
    assert r.status_code == 200, r.text
    datos = r.json()["datos"]
    assert datos["fecha"] == "2026-10-28" and datos["lotes_dados_de_baja"] == 2
    assert datos["unidades_producto"] == 4 and datos["valor_estimado"] == "10.00"
    assert Decimal(datos["cantidad_ingredientes"]) == Decimal("750.5")

    with sesiones() as s:
        historico = s.scalar(select(LoteProducto).where(LoteProducto.codigo_lote == "HISTORICO"))
        assert historico.saldo_disponible == 0
        assert s.scalar(select(LoteIngrediente.saldo_disponible).where(LoteIngrediente.codigo_lote == "H-VENCIDA")) == 0
        assert s.scalar(select(LoteIngrediente.saldo_disponible).where(LoteIngrediente.codigo_lote == "H-VIGENTE")) == 1000
        assert s.scalar(select(func.sum(LoteProducto.saldo_disponible)).where(LoteProducto.producto_id == ids[0])) == 35
        movimientos = list(s.scalars(select(MovimientoInventario).where(MovimientoInventario.tipo == "MERMA")))
        assert sorted(m.delta for m in movimientos) == [Decimal("-750.5"), Decimal("-4")]
        aviso = s.scalar(select(AvisoOperacion).where(AvisoOperacion.id == datos["aviso_id"]))
        assert aviso.titulo.startswith("Merma por vencimiento") and aviso.datos["enlace"]["href"] == "/desperdicio"

    repetido = c.post(RUTA + "/revisar-vencidos", headers=admin).json()["datos"]
    assert repetido["lotes_dados_de_baja"] == 0 and repetido["aviso_id"] is None
    assert contar(sesiones, RegistroMerma) == 2

    lista = c.get(RUTA + "/registros", headers=op).json()
    assert lista["metadatos"]["total"] == 2
    producto = next(x for x in lista["datos"] if x["tipo_item"] == "PRODUCTO")
    assert producto["origen"] == "AUTOMATICA" and producto["causa"] == "VENCIMIENTO" and producto["cantidad"] == 4
    assert producto["item"] == "Pan de prueba"


def test_lote_con_reserva_activa_no_se_da_de_baja(merma, monkeypatch):
    c, sesiones, admin, _, _ = merma
    with sesiones() as s:
        lote_id = s.scalar(select(LoteProducto.id).where(LoteProducto.codigo_lote == "HISTORICO"))
    monkeypatch.setattr(servicio, "cantidades_reservadas", lambda _s, ids: {lote_id: 1})
    datos = c.post(RUTA + "/revisar-vencidos", headers=admin).json()["datos"]
    assert datos["lotes_dados_de_baja"] == 0 and datos["lotes_omitidos_por_reserva"] == [lote_id]
    assert contar(sesiones, MovimientoInventario, MovimientoInventario.tipo == "MERMA") == 0


def test_baja_manual_idempotente_validada_y_resumen(merma):
    c, sesiones, admin, op, ids = merma
    entrada = c.post("/api/v1/inventario/entradas-productos", headers=admin, json=cuerpo(merma)).json()["datos"]
    lote_id = entrada["lineas"][0]["lote_id"]  # PAN-A, 30 unidades
    cuerpo_merma = {"clave_idempotencia": "merma-manual-001", "tipo_item": "PRODUCTO", "lote_id": lote_id,
                    "cantidad": "3", "causa": "DANO", "motivo": "Bandeja caída al piso"}

    assert c.post(RUTA + "/mermas", headers=op, json=cuerpo_merma).status_code == 403
    r = c.post(RUTA + "/mermas", headers=admin, json=cuerpo_merma)
    assert r.status_code == 201, r.text
    registro = r.json()["datos"]
    assert registro["cantidad"] == 3 and registro["valor_estimado"] == "7.50" and registro["origen"] == "MANUAL"

    repetida = c.post(RUTA + "/mermas", headers=admin, json={**cuerpo_merma, "cantidad": "3.0"})
    assert repetida.status_code == 200 and repetida.json()["datos"]["id"] == registro["id"]
    otra = c.post(RUTA + "/mermas", headers=admin, json={**cuerpo_merma, "cantidad": "4"})
    assert otra.status_code == 409 and otra.json()["error"]["codigo"] == "CLAVE_REUTILIZADA"

    excede = c.post(RUTA + "/mermas", headers=admin, json={**cuerpo_merma, "clave_idempotencia": "merma-manual-002", "cantidad": "28"})
    assert excede.status_code == 409 and excede.json()["error"]["codigo"] == "STOCK_INSUFICIENTE"
    fraccion = c.post(RUTA + "/mermas", headers=admin, json={**cuerpo_merma, "clave_idempotencia": "merma-manual-003", "cantidad": "1.5"})
    assert fraccion.status_code == 422
    with sesiones() as s:
        assert s.get(LoteProducto, lote_id).saldo_disponible == 27

    # Venta de 2 unidades para la tasa: 3 de merma sobre 5 que salieron del stock.
    cot = c.post("/api/v1/ventas/cotizaciones", headers=op, json={"clave_idempotencia": "cotizar-merma-001",
                                                                  "lineas": [{"producto_id": ids[0], "cantidad": 2}]}).json()["datos"]
    assert c.post("/api/v1/ventas/tickets", headers=op, json={"clave_idempotencia": "venta-merma-001", "cotizacion_id": cot["id"],
                  "total_revisado": cot["total"], "cobro_presencial": {"medio": "EFECTIVO", "importe_recibido": cot["total"]}}).status_code == 201

    resumen = c.get(RUTA + "/resumen", headers=op).json()
    datos = resumen["datos"]
    assert resumen["metadatos"]["fecha_operativa"] == "2026-10-28"
    assert datos["unidades_producto"] == 3 and datos["valor_estimado"] == "7.50" and datos["unidades_vendidas"] == 2
    assert datos["tasa_merma_pct"] == 60.0
    assert datos["por_causa"] == [{"causa": "DANO", "unidades": 3}]
    assert datos["por_producto"][0]["producto"] == "Pan de prueba"
    assert c.get(RUTA + "/resumen?desde=2026-10-29&hasta=2026-10-28", headers=op).status_code == 422


def test_tarea_beat_respeta_la_configuracion(monkeypatch):
    from app.workers import celery_app
    monkeypatch.setenv("MERMA_AUTOMATICA", "0")
    assert celery_app.registrar_merma_vencida.run() is None
