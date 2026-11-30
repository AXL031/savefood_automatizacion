# Guía de desarrollo — Indicadores AS-IS / TO-BE (interfaz)

**Carpeta:** `frontend/src/features/indicadores`.

**Responsable:** Kevin Bohorquez.

**Bloque:** Pronósticos, analítica e indicadores.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Contrato de indicadores](../../../../docs/api/contrato-indicadores.md).
- [Resultados reproducibles](../../../../docs/indicadores/README.md).

## Estado

Implementado. `PanelIndicadores.tsx` muestra la referencia histórica (`constants/lineaBase.ts`) y los indicadores del período de `GET /api/v1/informes/indicadores`.

## Trabajo en esta carpeta

No calcular métricas en el navegador. Si cambia `docs/indicadores/linea-base.json`, regenerar `constants/lineaBase.ts` con las mismas cifras.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
