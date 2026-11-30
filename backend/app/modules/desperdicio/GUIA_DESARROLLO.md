# Guía de desarrollo — Registro de merma

**Carpeta:** `backend/app/modules/desperdicio`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Inventario por lotes, promociones y merma.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato de merma](../../../../docs/api/contrato-desperdicio.md).

## Estado

Implementado. `registro_merma` guarda cada baja con su movimiento `MERMA` en `movimiento_inventario` (migración `0025_desperdicio_merma`). La baja automática por vencimiento la ejecuta Beat cada 10 minutos (`foodsave.registrar_merma_vencida`, desactivable con `MERMA_AUTOMATICA=0`); la manual la registra el administrador.

## Trabajo en esta carpeta

1. Los servicios hacen `flush`; la ruta o la tarea Beat confirma una sola vez.
2. Solo `movimiento()` de Inventario cambia saldos; nunca editar `saldo_disponible` directamente.
3. Un lote con reserva activa de la tienda no se da de baja hasta que la reserva termine.
4. El valor estimado usa el precio de venta vigente; los insumos no tienen costo registrado y quedan sin valor.
5. Pruebas: `backend/tests/integration/test_desperdicio_merma.py`.

## Contrato

`GET /api/v1/desperdicio/resumen`, `GET /api/v1/desperdicio/registros`, `POST /api/v1/desperdicio/mermas` y `POST /api/v1/desperdicio/revisar-vencidos`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
