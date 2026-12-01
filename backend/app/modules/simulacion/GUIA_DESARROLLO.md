# Guía de desarrollo — Simulador de operación continua

**Carpeta:** `backend/app/modules/simulacion`.

**Responsable:** Kevin Bohorquez.

**Bloque:** Instalación de demostración en vivo.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Demostración en vivo](../../../../docs/equipo/demo-en-vivo.md).

## Estado

Implementado. Solo actúa con `SIMULACION_HABILITADA=1`, que se define en `.env.demo` (proyecto Compose `foodsave-demo`). En la instalación habitual las tareas de Beat terminan sin hacer nada, la API responde 409 a los cambios y no se crea la cuenta de demostración.

## Trabajo en esta carpeta

1. Usar los servicios públicos de cada módulo (caja, tienda, operaciones, inventario, automatizaciones); nunca escribir saldos o tickets directamente.
2. Todo lo simulado debe poder distinguirse: claves `sim-` y origen `SIMULACION` en el historial.
3. La cuenta fija de demostración tiene clave pública en el repositorio: no habilitar el simulador en un servidor expuesto sin cambiar `SIMULACION_ADMIN_CLAVE`. Desde el 30-11-2026 (ARQ-008), el código lo exige: con la clave por defecto, la cuenta solo se crea si `PUBLIC_BASE_URL` (o `FRONTEND_ORIGIN`) apunta a `localhost`, `127.0.0.1` o `::1`. Si no, se registra una advertencia y no se crea.
4. Pruebas: `backend/tests/integration/test_simulacion_demo.py`.
