# Guía de desarrollo — Integraciones de avisos

**Carpeta:** `backend/app/integrations/notificaciones`.

**Responsable:** Axel Cueva. Implementado en el cierre final por coordinación de Kevin Bohorquez.

**Bloque:** Acceso, configuración, motor de automatización y avisos.

## Leer antes de trabajar

- [Instrucciones para IA](../../../../AGENTS.md).
- [Reparto vigente y criterios de entrega](../../../../docs/equipo/responsabilidades.md).
- [Contrato](../../../../docs/api/contrato-notificaciones-externas.md).

## Estado

Los adaptadores de entrega viven en `backend/app/modules/notificaciones/servicio.py` (`enviar_telegram`, que reutiliza `integrations/proveedores/telegram.py`, y `enviar_correo` con `smtplib`). Esta carpeta queda como punto de extensión para otros canales (por ejemplo WhatsApp).

## Trabajo en esta carpeta

Un canal nuevo debe devolver `Resultado` con ENVIADA, FALLIDA (rechazo confirmado) o INCIERTO, sin exponer tokens ni respuestas crudas del proveedor.

## Documentar el avance y entregar al siguiente

Al cambiar este bloque, actualizar [el registro de avance](../../../../docs/equipo/avances/bohorquez.md), el contrato y esta guía. No dejar el único resumen en el chat.
