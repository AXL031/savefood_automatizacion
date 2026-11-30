# Guía de desarrollo — Riesgo de excedentes

**Carpeta:** `backend/app/modules/excedentes`.

**Responsable:** Leonardo Vera. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Inventario por lotes, promociones, merma y excedentes.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato](../../../../docs/api/contrato-excedentes.md).

## Estado

Implementado sin tablas propias: el riesgo se calcula al consultar desde lotes, reservas, pronósticos y ventas. Beat ejecuta `foodsave.revisar_riesgo_excedente` cada 10 minutos y deja un aviso por producto y día con riesgo ALTO.

## Trabajo en esta carpeta

1. No cambiar stock ni planes desde este módulo: solo lee y avisa.
2. Mantener la simulación FEFO en `simular_fefo`; probarla con casos pequeños.
3. El orden de fuentes de demanda es contractual: pronóstico, historial de 7 días, tickets de 7 días.
4. Pruebas: `backend/tests/integration/test_excedentes_riesgo.py`.

## Contrato

`GET /api/v1/excedentes/riesgo?fecha` y `POST /api/v1/excedentes/revisar`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
