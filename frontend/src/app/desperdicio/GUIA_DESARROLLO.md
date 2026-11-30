# Guía de desarrollo — Pantalla de merma

**Carpeta:** `frontend/src/app/desperdicio`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Inventario por lotes, promociones y merma.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato de merma](../../../../docs/api/contrato-desperdicio.md).

## Estado

Implementado. La ruta `/desperdicio` monta `PanelMerma` dentro de `ProtectedShell`; figura en la etapa Evaluar de la navegación.

## Trabajo en esta carpeta

Mantener la página delgada: la lógica vive en `features/desperdicio`.

## Contrato

`GET /api/v1/desperdicio/resumen`, `GET /api/v1/desperdicio/registros`, `POST /api/v1/desperdicio/mermas` y `POST /api/v1/desperdicio/revisar-vencidos`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
