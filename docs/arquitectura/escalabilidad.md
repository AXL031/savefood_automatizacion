# Operación con mayor volumen o en otras condiciones

Respuesta preparada para la pregunta «¿Qué cambiarían si el sistema tuviera que operar con mayor volumen o bajo condiciones diferentes?». Parte del diseño actual (monolito modular, PostgreSQL, Celery Beat/worker y Redis; ver ADR-001 a ADR-010).

| Condición | Límite actual | Cambio propuesto | Por qué el diseño lo permite |
| --- | --- | --- | --- |
| Varias sucursales | Una instalación, un comercio y una sucursal. | Agregar `sucursal_id` a lotes, planes, pedidos y tickets; un modelo por sucursal (el contrato de datos ya lo prevé). | Los módulos se comunican por servicios públicos; el cambio es de esquema y filtros, no de arquitectura. |
| Más productos o días | Inferencia y plan en una transacción por programación. | Separar la inferencia por lotes de productos; índices por fecha y producto; particionar `venta_diaria` por año. | La ejecución durable ya guarda intentos y resultados por tarea. |
| Más tareas simultáneas | Un worker con concurrencia 2 y un Beat. | Colas separadas (planificación, envíos, monitoreo) y varios workers; Beat único con bloqueo. | El lease con token impide que dos workers apliquen el mismo efecto. |
| Disponibilidad | Depende de una PC encendida. | Servidor o nube con PostgreSQL administrado, copias automáticas y monitoreo con alertas. | Docker Compose ya define todos los servicios; las variables de entorno separan la configuración. |
| Más canales de aviso | Telegram y correo. | WhatsApp o SMS como nuevo adaptador con el mismo contrato `Resultado`. | La salida durable de `notificacion_externa` es independiente del canal. |
| Pagos reales | Payme en preproducción. | Credenciales de producción, conciliación contable y reembolsos. | La tienda ya verifica el pago en su backend y el ticket es idempotente. |
| Reentrenamiento | Decisión humana ante una desviación. | Esquema campeón-retador: entrenar, comparar con la versión vigente sobre los mismos días y proponer el cambio. | El control por desviación y las versiones de modelo ya existen. |
| Calibración | Umbral de WAPE 35 % y criterio de excedente fijados por criterio. | Calibrarlos con un mes de cierres reales y el costo real de faltantes y merma. | Son variables de entorno y constantes documentadas. |
