# Guion de la sustentación final

Demostración en vivo de los dos escenarios obligatorios, con la evidencia que deja cada paso. Duración objetivo: 5 a 6 minutos dentro de los 12–15 de la exposición.

## Antes de empezar (10 minutos antes)

1. Encender FoodSave con `iniciar-foodsave.cmd` y la tienda con su propio Compose.
2. Ejecutar la comprobación previa y resolver todo lo marcado `ERROR`:

   ```bash
   python scripts/verificar-demo.py --api http://localhost:8000
   ```

3. Tener abiertas, con sesión de administrador: Automatización, Pedidos y envíos, Notificaciones, Indicadores y el chat de Telegram del proveedor de pruebas.
4. Plan B: la misma instalación en una segunda PC (mismo `.env`, `docker compose up -d`) o el video de respaldo de ambos escenarios.

## Escenario A · Funcionamiento normal

ENTRADA → PROCESAMIENTO → DECISIÓN → ACCIÓN → SALIDA → VERIFICACIÓN

| Paso | Qué se hace en pantalla | Qué ocurre y dónde se ve | Evidencia a capturar |
| --- | --- | --- | --- |
| Entrada | Automatización → elegir productos, modelo, fecha objetivo y **Ejecutar ahora** (o programar a 1 minuto). | Se crea la programación y la ejecución `GENERAR_PROPUESTA`. | ID de programación y de ejecución. |
| Procesamiento | Esperar el ciclo de Beat (≤ 30 s). | El worker pronostica (CatBoost), calcula `max(0, pronóstico − stock)`, agrega insumos de las recetas y calcula faltantes. | Ejecución COMPLETADA con enlaces a corrida, plan y propuesta. |
| Decisión | Planes y faltantes → abrir el plan. | Regla: hay faltantes y oferta válida → propuesta GENERADA (si no, BLOQUEADA o SIN_FALTANTES). | Captura del plan y la propuesta. |
| Acción | Pedidos y envíos → **Aprobar** el pedido. | Se reserva el envío en la outbox; el worker lo manda por Telegram. | Pedido PENDIENTE_ENVIO → ENVIADO. |
| Salida | Mostrar el chat de Telegram. | Mensaje del pedido en el chat del proveedor de pruebas. | `message_id` en el detalle del pedido. |
| Verificación | Indicadores AS-IS / TO-BE. | Pedidos enviados, tiempo de aprobación a envío, hora programada → resultado, WAPE del modelo frente a la regla manual. | Captura del panel. |

## Escenario B · Excepción o falla

ERROR/EVENTO → DETECCIÓN → DECISIÓN → ACCIÓN CORRECTIVA → REGISTRO/NOTIFICACIÓN

Elegir uno según el tiempo disponible:

**B1 · Proveedor no disponible (1 minuto).**

| Paso | En pantalla | Resultado |
| --- | --- | --- |
| Error | Proveedores → desactivar el proveedor del insumo faltante. | — |
| Detección | Ejecutar la automatización de nuevo. | La validación global de Compras detecta que no hay oferta válida. |
| Decisión | Planes y faltantes. | Propuesta BLOQUEADA con incidencias; el plan se conserva. |
| Acción correctiva | Reactivar el proveedor, cancelar la propuesta con motivo y ejecutar otra vez. | Nueva propuesta GENERADA. |
| Registro | Pedidos y envíos. | Ambas propuestas quedan con su estado y motivo. |

**B2 · Envío sin confirmar (Telegram sin conexión).**

| Paso | En pantalla | Resultado |
| --- | --- | --- |
| Error | Desconectar la red de la PC justo antes de aprobar. | — |
| Detección | El worker no recibe respuesta de Telegram. | Pedido PENDIENTE_VERIFICACION. |
| Decisión | — | No se reenvía solo: podría duplicar el pedido. |
| Acción correctiva | Reconectar, revisar el chat y **Conciliar** (enviado o no enviado → reintento). | Estado final ENVIADO o nuevo intento. |
| Registro | Detalle del pedido. | Intentos, motivo y decisión del administrador. |

**B3 · Desviación del pronóstico o merma (cierre del día).**

| Paso | En pantalla | Resultado |
| --- | --- | --- |
| Evento | Ventas → **Cerrar día** con ventas muy distintas al pronóstico, o Merma → **Dar de baja lotes vencidos ahora**. | — |
| Detección | El cierre evalúa el pronóstico (WAPE) o la regla de vencimiento encuentra lotes con saldo. | WAPE > 35 % o lotes vencidos. |
| Decisión | — | Abrir aviso de desviación o registrar merma. |
| Acción correctiva | Notificaciones → **Entrenar nueva versión del modelo**; o Riesgo de excedentes → promocionar. | La siguiente evaluación dentro del umbral resuelve el aviso. |
| Notificación | Notificaciones y Telegram del administrador. | Aviso en la bandeja y reenvío externo (si está activado). |

## Respuestas rápidas a preguntas frecuentes

- **Evento que inicia la automatización:** el vencimiento de una programación; Beat revisa cada 30 s.
- **Cómo sabe que la acción fue correcta:** la ejecución termina COMPLETADA con enlaces a sus resultados; el pedido guarda el `message_id` de Telegram.
- **Dónde está la retroalimentación:** cierre del día → evaluación pronóstico-real → control de desviación; merma y riesgo de excedente → avisos; indicadores.
- **Qué sigue siendo manual y por qué:** aprobar pedidos, recibir mercadería, registrar tandas y decidir reentrenar: requieren criterio o comprobación física.
- **Indicador de mejora:** WAPE 32,56 % → 24,20 % y faltantes −43 % frente a la regla manual (4 047 pares); ver `docs/indicadores/linea-base.md` y la pantalla Indicadores.
- **Con más volumen:** ver `docs/arquitectura/escalabilidad.md`.

Pruebas automáticas equivalentes: `backend/tests/integration/test_escenarios_demo.py`.
