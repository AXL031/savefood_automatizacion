# Guía de desarrollo — Avisos externos

**Carpeta:** `backend/app/modules/notificaciones`.

**Responsable:** Axel Cueva. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Acceso, configuración, motor de automatización y avisos.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato](../../../../docs/api/contrato-notificaciones-externas.md).

## Estado

Implementado. `configuracion_notificacion` y `notificacion_externa` (migración `0026_notificaciones_externas`). Beat ejecuta `foodsave.notificar_avisos_externos` cada 30 s: encola los avisos nuevos de los tipos elegidos y los entrega por Telegram (bot de Proveedores) o correo SMTP.

## Trabajo en esta carpeta

1. El efecto externo siempre va fuera de una transacción abierta: marcar ENVIANDO, confirmar, enviar y registrar el resultado en otra transacción.
2. Un resultado incierto queda PENDIENTE_VERIFICACION y solo el administrador lo concilia; no reintentar a ciegas.
3. Activar el reenvío fija `desde_aviso_id`: nunca reenviar el historial.
4. Las credenciales SMTP viven en variables de entorno; nunca en la base ni en respuestas.
5. Pruebas: `backend/tests/integration/test_notificaciones_externas.py`.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
