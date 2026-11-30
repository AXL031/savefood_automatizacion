# Reglas Evento-Condición-Acción implementadas

Catálogo único de las reglas que ejecuta FoodSave. Formato de la pauta: **CUANDO** ocurre un evento → **SI** se cumple una condición → **ENTONCES** se ejecuta una acción. Cada regla indica dónde está el código y qué prueba la verifica.

| ID | CUANDO (evento) | SI (condición) | ENTONCES (acción) | Código | Prueba |
| --- | --- | --- | --- | --- | --- |
| ECA01 | Se confirma la primera carga | Datos válidos y preparación no reservada | Reservar `PREPARAR_MODELO` en la misma transacción | `inicializacion/` | `test_inicializacion_ml.py` |
| ECA02 | Termina la preparación del modelo | Versión y huella compatibles; evaluación pendiente | Reservar `EVALUAR_MODELO` sobre el tramo de prueba | `pronosticos/entrenamiento.py` | `test_preparacion_e03.py` |
| ECA03 | Vence la hora de una programación | Estado PROGRAMADA y reclamo válido del lease | Despachar `GENERAR_PROPUESTA` y registrar el intento | `workers/motor.py` | `test_motor_a03.py` |
| ECA04 | Se ejecuta la propuesta | Modelo, fecha, recetas y stock cumplen el contrato | Persistir corrida, plan, necesidades y propuesta | `planificacion/manejadores.py` | `test_planificacion_conciliada.py` |
| ECA05 | Se obtienen faltantes | Ofertas, conversión y destino válidos; sin recompra en la fecha | Agrupar pedidos; en modo AUTOMATICO, reservar envío | `compras/servicio.py` | `test_compras_l02.py` |
| ECA06 | El administrador aprueba un pedido | Estado aprobable y destino verificado | Guardar decisión y reservar el envío en la outbox | `compras/servicio.py` | `test_aprobacion_envio_l03.py` |
| ECA07 | Finaliza un intento de envío | Respuesta válida, error o incertidumbre | ENVIADO con `message_id`, FALLIDO o PENDIENTE_VERIFICACION | `compras/envios.py` | `test_aprobacion_envio_l03.py` |
| ECA08 | Se persiste una propuesta o se corrige una venta | Hay pronósticos y ventas conocidas aplicables | Reservar `EVALUAR_PRONOSTICO` con las revisiones | `pronosticos/evaluacion.py` | `test_evaluacion_revisiones.py` |
| ECA09 | Ajuste o entrada de lote; ciclo del monitor | Regla habilitada, límite de venta hoy y stock ≥ umbral | Guardar sugerencia de promoción o rechazo con motivo | `operaciones/monitoreo.py` | `test_flujo_promociones.py` |
| ECA10 | Se aprueba una promoción o cambia el catálogo | Producto publicado, activo y con precio | Publicar snapshot versionado en la tienda (cada 10 s) | `comercio/` | `test_comercio_tienda.py` |
| ECA11 | La tienda verifica un pago aprobado | Reserva vigente e importe igual al cotizado | Ticket TIENDA y salida de lotes; si no, REVISION_REQUERIDA | `comercio/reservas.py` | `test_comercio_tienda.py` |
| ECA12 | Una tarea interna falla | Error transitorio y quedan intentos | REINTENTANDO con espera creciente; si no, FALLIDA | `workers/motor.py` | `test_motor_a03.py` |
| ECA13 | Beat detecta el día anterior sin cerrar o el administrador cierra | Sin compras de tienda en curso y día no importado | Consolidar tickets en una revisión CIERRE | `ventas/cierre.py` | `test_cierre_dia.py` |
| ECA14 | El cierre crea o actualiza la venta de un producto | Existe una corrida con pronóstico para esa fecha | Reservar `EVALUAR_PRONOSTICO` | `ventas/cierre.py` | `test_cierre_dia.py` |
| ECA15 | Termina una evaluación pronóstico-real | ≥ 5 productos y WAPE > 35 % | Abrir (o actualizar) el aviso de desviación con acción REENTRENAR | `pronosticos/control_desviacion.py` | `test_control_desviacion.py` |
| ECA16 | Termina una evaluación posterior | WAPE ≤ 35 % y hay aviso abierto | Resolver el aviso con la medición | `pronosticos/control_desviacion.py` | `test_control_desviacion.py` |
| ECA17 | Una tarea queda FALLIDA | Agotó reintentos o error definitivo | Aviso en la bandeja con intentos, motivo y enlace | `automatizaciones/avisos.py` | `test_aviso_tarea_fallida.py` |
| ECA18 | Beat revisa lotes (cada 10 min) | Lote con saldo vencido y sin reserva activa | Movimiento MERMA, registro con valor y aviso | `desperdicio/servicio.py` | `test_desperdicio_merma.py` |
| ECA19 | Beat revisa el inventario (cada 10 min) | Excedente esperado ≥ 3 u. y ≥ 30 % del stock | Aviso de riesgo con la acción sugerida (una vez por producto y día) | `excedentes/servicio.py` | `test_excedentes_riesgo.py` |
| ECA20 | Aparece un aviso crítico en la bandeja | Canal habilitado, tipo elegido y aviso posterior a la activación | Reservar envío externo por Telegram o correo | `notificaciones/servicio.py` | `test_notificaciones_externas.py` |
| ECA21 | Finaliza un envío externo | Confirmado, rechazado o incierto | ENVIADA; reintento hasta 3 veces y FALLIDA; o PENDIENTE_VERIFICACION sin reenvío | `notificaciones/servicio.py` | `test_notificaciones_externas.py` |

Las rutas de código son relativas a `backend/app/modules/` (salvo `workers/`) y las pruebas a `backend/tests/integration/`. Los recorridos completos de los escenarios A y B están en `test_escenarios_demo.py`.
