# Demostración en vivo

Instalación separada (proyecto Compose `foodsave-demo`, base y volúmenes propios) que mantiene la pastelería en operación continua con datos simulados. No toca la instalación habitual.

## Encender y apagar

- Encender: `iniciar-demo.cmd` (crea `.env.demo` desde `.env.demo.example` la primera vez). Web en http://localhost:3200 y API en http://localhost:8100.
- Apagar: `docker compose -p foodsave-demo --env-file .env --env-file .env.demo stop`.
- Cuenta de administrador de demostración: la de `.env.demo` (`SIMULACION_ADMIN_CORREO` / `SIMULACION_ADMIN_CLAVE`). Solo se crea con el simulador activo.

## Qué hace sola

| Momento | Acción |
| --- | --- |
| Primer arranque | Primera carga con los CSV de `datos_carga` y entrenamiento del modelo (unos minutos). |
| Cada pocos minutos | Completa el historial hasta ayer: cierra los días con tickets y simula los días en que el servidor estuvo apagado (mismo día del año anterior o promedio de 4 semanas, ±15 %). |
| 05:00 | Programa el plan del día con el pronóstico (`PRONOSTICO_OPERACION_CONTINUA=1`). |
| 06:00 y 13:00 | Registra tandas del plan y repone los insumos que falten. |
| 07:00–21:00 | Ventas de caja y tienda cada minuto según la curva horaria del pronóstico. |
| Después | Cierre del día, evaluación, desviación, merma, riesgo de excedentes, avisos e indicadores funcionan solos. |

La franja «Demostración en vivo» aparece en todas las pantallas; Configuración permite pausar, cambiar la intensidad o ejecutar un ciclo. La PC debe quedar encendida con Docker; al volver, el historial se completa solo.
