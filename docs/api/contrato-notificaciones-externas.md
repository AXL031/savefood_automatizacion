# Contrato de avisos externos al administrador

Base: `/api/v1/notificaciones`. Todas las rutas requieren rol Administrador.

## Regla ECA

CUANDO Beat ejecuta `foodsave.notificar_avisos_externos` (cada 30 s), SI hay avisos en `aviso_operacion` posteriores a la activación (`desde_aviso_id`) cuya clave empieza por un tipo elegido y el canal está habilitado, ENTONCES reserva un envío por aviso y canal en `notificacion_externa` (único por `aviso_id` + `canal`) y lo entrega.

Tipos: `tarea-fallida:`, `desviacion-pronostico:`, `merma-vencida:`, `excedente:`, `sin-respuesta:`, `entrega-pendiente:`, `recepcion:`.

## Estados del envío

| Estado | Significado | Siguiente paso |
| --- | --- | --- |
| `PENDIENTE` | Reservado; se entrega cuando vence `proximo_intento`. | Automático. |
| `ENVIANDO` | Confirmado antes de llamar al servicio externo. | Si queda así más de 5 min (caída del worker), pasa a `PENDIENTE_VERIFICACION`. |
| `ENVIADA` | Telegram devolvió `message_id` o el servidor SMTP aceptó el correo. | Fin. |
| `FALLIDA` | Rechazo confirmado en 3 intentos (esperas de 60 y 120 s). | Revisar destino o credenciales. |
| `PENDIENTE_VERIFICACION` | Resultado incierto (timeout). No se reenvía solo. | El administrador concilia: «Llegó» → `ENVIADA`; «No llegó» → `PENDIENTE`. |

## Rutas

| Método y ruta | Uso |
| --- | --- |
| `GET /configuracion` | Canales, destinos, tipos elegidos, tipos disponibles y si hay SMTP configurado. |
| `PUT /configuracion` | `telegram_habilitado`, `telegram_chat_id` (numérico), `correo_habilitado`, `correo_destino`, `tipos`. 422 `CHAT_INVALIDO`, `CORREO_INVALIDO`, `SIN_TIPOS`; 409 `SMTP_NO_CONFIGURADO`. Al activar el primer canal fija `desde_aviso_id`. |
| `GET /envios` | Últimos 100 envíos con aviso, canal, destino, estado, intentos, `message_id` y último error. |
| `POST /envios/{id}/conciliar` | `{"entregado": bool}`; solo para `PENDIENTE_VERIFICACION` (409 en otro estado). |
| `POST /prueba` | `{"canal": "TELEGRAM" | "CORREO"}`; envía un mensaje de prueba al destino guardado y devuelve el resultado. 409 `DESTINO_NO_CONFIGURADO`. |

## Configuración del servidor

Telegram reutiliza el bot guardado en Proveedores. El correo usa `SMTP_HOST`, `SMTP_PUERTO` (587), `SMTP_USUARIO`, `SMTP_CLAVE`, `SMTP_REMITENTE` y `SMTP_TLS` (1) del `.env`; la clave nunca se guarda en la base.

Pruebas: `backend/tests/integration/test_notificaciones_externas.py`.
