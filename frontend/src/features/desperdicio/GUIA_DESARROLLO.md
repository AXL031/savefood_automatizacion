# Guía de desarrollo — Registro de merma (interfaz)

**Carpeta:** `frontend/src/features/desperdicio`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Inventario por lotes, promociones y merma.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato de merma](../../../../docs/api/contrato-desperdicio.md).

## Estado

Implementado. `PanelMerma.tsx` muestra indicadores del período, gráficos por producto y causa, registros, la baja manual y la revisión inmediata de vencidos (solo administrador).

## Trabajo en esta carpeta

Usar `services/desperdicio.ts` y los tipos de `types/desperdicio.ts`. No calcular merma en el navegador: las cifras vienen del backend.

## Contrato

`GET /api/v1/desperdicio/resumen`, `GET /api/v1/desperdicio/registros`, `POST /api/v1/desperdicio/mermas` y `POST /api/v1/desperdicio/revisar-vencidos`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
