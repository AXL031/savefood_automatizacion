# Guía de desarrollo — Riesgo de excedentes (interfaz)

**Carpeta:** `frontend/src/features/excedentes`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Inventario por lotes, promociones, merma y excedentes.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato](../../../../docs/api/contrato-excedentes.md).

## Estado

Implementado. `PanelRiesgo.tsx` lista productos con stock, nivel de riesgo, excedente esperado, acción sugerida y detalle por lote.

## Trabajo en esta carpeta

Usar `services/excedentes.ts`. El navegador no recalcula el riesgo.

## Contrato

`GET /api/v1/excedentes/riesgo?fecha` y `POST /api/v1/excedentes/revisar`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
