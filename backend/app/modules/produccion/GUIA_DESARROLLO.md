# Guía de desarrollo — Producción frente al plan

**Carpeta:** `backend/app/modules/produccion`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Operación diaria: producción frente al plan.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato](../../../../docs/api/contrato-produccion.md).

## Estado

Implementado como lectura: `GET /api/v1/produccion/cumplimiento`. El registro de tandas sigue en `operaciones` (`POST /api/v1/operaciones/producciones`).

## Trabajo en esta carpeta

1. No duplicar el registro de tandas: leer `producidos()` de Operaciones.
2. No cambiar stock ni planes desde aquí.
3. Pruebas: `backend/tests/integration/test_produccion_cumplimiento.py`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
