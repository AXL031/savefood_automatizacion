# Rutas HTTP: existentes y objetivo del prototipo

## Cierre final · 29-11-2026 · Implementadas

| Ruta | Autorización | Contrato |
|---|---|---|
| `GET /desperdicio/resumen`, `GET /desperdicio/registros` | Bearer | [Merma](contrato-desperdicio.md) |
| `POST /desperdicio/mermas`, `POST /desperdicio/revisar-vencidos` | Administrador | [Merma](contrato-desperdicio.md) |
| `GET /excedentes/riesgo` | Bearer | [Excedentes](contrato-excedentes.md) |
| `POST /excedentes/revisar` | Administrador | [Excedentes](contrato-excedentes.md) |
| `GET /produccion/cumplimiento` | Bearer | [Producción](contrato-produccion.md) |
| `GET`, `PUT /notificaciones/configuracion`; `GET /notificaciones/envios`; `POST /notificaciones/envios/{id}/conciliar`; `POST /notificaciones/prueba` | Administrador | [Avisos externos](contrato-notificaciones-externas.md) |
| `GET /informes/indicadores` | Bearer | [Indicadores](contrato-indicadores.md) |

## Caja presencial · 26-10-2026 · Implementada

[Contrato vigente](contrato-caja-presencial.md): precios, cotización, registro/consulta de tickets, recuperación y anulación limitada; router anterior al histórico dinámico. Integración de tienda, promociones comerciales, cierre y ML siguen como [diseño posterior](contrato-ventas-operativas.md).

## Corrección y recepción · 15-10-2026

Administrador: POST `/compras/propuestas/{id}/corregir` con motivo; retorna nueva propuesta manual y preserva original/reemplazo, sin envíos. POST `/pedidos/{id}/recepciones` con clave_idempotencia, fecha_recepcion, motivo y lineas[{linea_pedido_id,cantidad_compra,codigo_lote?,fecha_caducidad?}]; retorna detalle del pedido. GET pedidos añade recepcion_estado, recepciones y cantidades recibidas/pendientes por línea; GET propuestas añade reemplazo_id. Operador solo consulta. Errores 403/404/409/422 según [contrato](contrato-pedidos.md); migración 0018. La simulación sigue pendiente; las rutas de tickets se implementan en el corte del 26-10.

**K03/K04 · 20-10-2026:** modelos y corridas añaden paginación remota con `limite`, `desplazamiento` y `metadatos.total`; corridas filtra modelo/tipo/fechas. Evaluación admite fechas inclusivas. PATCH de ventas añade IDs de reevaluaciones reservadas en su transacción. No hay rutas ni migraciones nuevas. [Detalle vigente](contratos.md#k03k04-y-frontera-e01--20-10-2026).

Base `/api/v1`, salvo `/salud`. **La primera tabla está implementada**; las rutas de la segunda son contratos pendientes. Los contratos de cuerpo, unidades, errores e idempotencia están en [contratos.md](contratos.md) y [primera inicialización](contrato-importaciones.md).

| Ruta actual | Autorización |
|---|---|
| `POST /proveedores/{id}/mensaje-prueba` | Administrador; reserva durable y envío explícito único, clave y chat revisado |
| `GET /proveedores/{id}/mensajes-prueba` | Administrador; diez intentos recientes sin secreto |
| `GET`, `POST`, `DELETE /proveedores/telegram/configuracion` | Administrador; estado sin secreto, guardar/comprobar y deshabilitar |
| `POST /proveedores/telegram/comprobar` | Administrador; getMe sin envío |
| `POST /proveedores/telegram/chats-pruebas` | Administrador; buscar /start pendiente sin consumir updates |
| `POST /autenticacion/iniciar-sesion` | Pública |
| `GET /autenticacion/mi-perfil` | Bearer |
| `GET /usuarios`, `POST /usuarios`, `PATCH /usuarios/{id}` | Administrador; cuentas, roles y activación |
| `GET /negocios/actual` | Bearer |
| `PATCH /negocios/actual` | Administrador |
| `POST /programaciones-demo` | Administrador |
| `GET /programaciones-demo` | Bearer |
| `GET /programaciones-demo/{id}` | Bearer |
| `GET /ejecuciones-automatizacion` | Bearer |
| `GET /ejecuciones-automatizacion/{id}` | Bearer |
| `GET /pronosticos/modelos` | Bearer |
| `POST /pronosticos/preparar-modelo` | Administrador; reserva `PREPARAR_MODELO` y responde 202 |
| `GET /pronosticos/corridas` | Bearer; filtro opcional `modelo_id` |
| `GET /pronosticos/corridas/{id}` | Bearer |
| `GET /pronosticos/evaluacion` | Bearer; filtro opcional `modelo_id` |
| `GET /pronosticos/corridas/{id}/evaluacion` | Bearer |
| `POST /planes` | Administrador; M02 local, plan desde corrida y clave |
| `GET /planes`, `GET /planes/{id}` | Bearer; M02 local, snapshots y motivos |
| `POST /inicializacion/piloto-bakery` | Administrador; recibe un CSV bakery y reserva `PREPARAR_MODELO` |
| `GET /inicializacion/estado` | Bearer; estado durable de primera carga |
| `POST /inicializacion/vista-previa` | Administrador; valida dos XLSX o cinco CSV sin escribir |
| `POST /inicializacion/reintentar-preparacion` | Administrador; 202, sin archivos, preparación/evaluación idempotente |
| `POST /inicializacion/confirmar` | Administrador; carga completa con recetas e inventario reales |
| `GET /productos` | Bearer; consulta el catálogo |
| `POST /productos` | Administrador; alta manual `{codigo, nombre}` después de la carga inicial (`409 CARGA_INICIAL_PENDIENTE`, `CODIGO_DUPLICADO`). Sin SKU y con `demostrar=false` (FUN-003). |
| `PATCH /productos/{id}` | Administrador; `{nombre?, activo?}`. El código no se edita. Desactivar con reservas de tienda activas da `409 PRODUCTO_CON_RESERVAS`. |
| `GET /ventas/catalogo` | Bearer; productos/precios/stock vendible |
| `PUT /ventas/precios/{producto_id}` | Administrador; precio versionado |
| `POST /ventas/cotizaciones`, `POST /ventas/tickets` | Bearer; caja presencial idempotente |
| `GET /ventas/tickets`, `GET /ventas/tickets/{ticket_id}` | Bearer; historial y detalle de caja |
| `GET /ventas/tickets/por-clave/{clave}` | Bearer; resultado propio por clave |
| `POST /ventas/tickets/{ticket_id}/anular` | Administrador; mercancía no entregada y compensación |
| `GET /ventas` | Bearer; consulta ventas diarias |
| `GET /ventas/{id}/revisiones` | Bearer; historial de correcciones |
| `PATCH /ventas/{id}` | Administrador; corrige con revisión |
| `GET /ingredientes` | Bearer; catálogo y uso de unidad |
| `POST /ingredientes`, `PATCH /ingredientes/{id}` | Administrador |
| `GET /recetas`, `GET /recetas/{id}` | Bearer; receta activa o versión concreta |
| `GET /recetas/productos/{id}/versiones` | Bearer; historial |
| `POST /recetas/productos/{id}/versiones` | Administrador; crea nueva versión |
| `GET /inventario/entradas-productos/contexto` | Bearer; hoy/zona/catálogo activo |
| `POST /inventario/entradas-productos` | Administrador; varios lotes atómicos e idempotentes |
| `GET /inventario/entradas-productos`, `GET /inventario/entradas-productos/{id}` | Bearer; historial paginado y detalle |
| `GET /inventario/entradas-productos/por-clave/{clave}` | Bearer; recuperar resultado propio |
| `GET /inventario/disponibilidad`, `GET /inventario/movimientos` | Bearer; lectura por fecha/lote |
| `POST /inventario/ajustes` | Administrador; movimiento idempotente, promoción pendiente |
| `GET /proveedores`, `GET /proveedores/{id}/ofertas` | Bearer |
| `GET /proveedores/ofertas/preferida/{ingrediente_id}` | Bearer; consulta para Compras |
| `POST /proveedores`, `POST /proveedores/{id}/ofertas` | Administrador |
| `PATCH /proveedores/{id}/estado`, `PUT /proveedores/{id}/chat` | Administrador |
| `POST /proveedores/{id}/verificar-destino` | Administrador; comprueba bot/chat/permisos con credencial vigente |
| `GET/POST/DELETE /proveedores/telegram/configuracion` | Administrador; estado, guardar token protegido o deshabilitar |
| `POST /proveedores/telegram/comprobar`, `POST /proveedores/telegram/chats-pruebas` | Administrador; comprobar bot y buscar su chat por /start |
| `POST /proveedores/ofertas/{id}/preferida`, `PATCH /proveedores/ofertas/{id}/desactivar` | Administrador |
| `POST /planes/{id}/necesidades` | Administrador; completar una vez un plan anterior |
| `POST /pedidos/generar` | Administrador; borradores desde plan, sin envío |
| `GET /pedidos`, `GET /pedidos/{id}` | Bearer; cantidades y ofertas conservadas |
| `GET /compras/propuestas`, `GET /compras/propuestas/{id}` | Bearer; historial e incidencias |
| `POST /compras/propuestas/{id}/cancelar` | Administrador; motivo obligatorio, historial conservado |
| `POST /pedidos/{id}/aprobar` | Administrador; clave y chat revisado, 202 con decisión/envío pendiente |
| `POST /pedidos/{id}/rechazar` | Administrador; clave y motivo, sin envío |
| `POST /pedidos/{id}/conciliar` | Administrador; último intento incierto, evidencia/chat revisado; no transmite |
| `POST /pedidos/{id}/reintentar` | Administrador; fallo definitivo/conciliado, clave y revisión del destino; reserva intento N+1, 202 |
| `POST /compras/propuestas/{id}/verificar-destinos` | Administrador; revisar bloqueos de destino sin alterar snapshots |
| `GET /salud` | Pública, fuera de `/api/v1` |

`POST /autenticacion/renovar` **no existe**. El JWT actual expira en 30 minutos; el cliente solicita nuevo inicio de sesión. Las rutas actuales responden el sobre `error.codigo/mensaje` y los 422 incluyen `detalles`; [A01](contratos.md#contrato-a01-disponible-acceso-y-configuración), [A02](contratos.md#contrato-a02-programación-y-trazas-persistidas) y [A03](contratos.md#contrato-a03-despacho-recuperable-y-servicios-consumidores) documentan sus cuerpos y estados. `GET/PATCH /negocios/actual` incluyen `modo_envio_pedidos` tras aplicar `0001a_configuracion`. Las rutas de programación requieren `0001b_automatizaciones` y el motor A03 requiere `0001c_motor`. Pronósticos requiere `0002_e01_ventas` y `0003_pronosticos`; PREPARAR_MODELO, EVALUAR_MODELO y EVALUAR_PRONOSTICO están registrados, la carga completa ya reserva preparación; GENERAR_PROPUESTA conecta inferencia, plan M02/M03 y evaluación en el corte local.

## Objetivo de la demo

| Ruta propuesta | Propósito | Autorización |
|---|---|---|
| `GET /inventario` | Saldos por lote y agregado con unidad/caducidad. | Bearer |
| Evento tras `POST /inventario/ajustes` | Conectar promoción V03 al ajuste implementado. | Administrador |
| `GET /promociones/evaluaciones` | Sugerencia o motivo de rechazo por lote; no activa descuentos. | Bearer |

Actualmente `POST /pronosticos/preparar-modelo` reserva el entrenamiento a demanda y el worker registra el backtest al publicar el artefacto. El estado durable `configuracion_inicial` ya existe y el asistente consume recetas/inventario reales; la confirmación ya reserva su entrenamiento y el reintento no vuelve a importar. Aplicar 0008; el estado expone preparación, modelo y evaluación. Celery Beat revisa programaciones cada 30 segundos. La misma clave idempotente recupera la ejecución, y otra entrada con esa clave devuelve conflicto.

El acceso rápido `POST /inicializacion/piloto-bakery` recibe el CSV original del piloto desde la web y reserva su preparación en la misma transacción. Es independiente del asistente completo y no cambia `configuracion_inicial`.

## Visión futura, fuera de la demo

Recepción física de pedidos, **activación** de promociones, excedentes intradía, notificaciones, informes económicos o de impacto, importación recurrente, Google Sheets y automatización diaria con ventas reales. Proveedor mínimo, pedido y envío a chat de pruebas están implementados en el corte local de pasos 5/6 del [contrato](contrato-pedidos.md); bot real pendiente de configuración del usuario, conciliación y automático en paso 7.
## Paso 2 local · Planificación M02

| Método | Ruta bajo `/api/v1` | Acceso | Estado |
|---|---|---|---|
| POST | `/planes` | Administrador | Generar plan desde corrida persistida; clave y snapshots, sin movimiento de stock |
| GET | `/planes?corrida_id=...` | Sesión | Últimos 50 planes persistidos |
| GET | `/planes/{id}` | Sesión | Detalle de los snapshots y motivos por producto |

Contrato y ejemplo: [M02](contratos.md#m02--paso-2-local-plan-reproducible).
Necesidades y pedidos siguen pendientes en este corte local.
## Ampliación M03 local · 30-09-2026

`POST /api/v1/planes/{plan_id}/necesidades` (Administrador, sin cuerpo) completa una sola vez las necesidades de un plan anterior y devuelve su detalle. GET del plan incluye necesidades, faltantes y trazas persistidas. POST de planes nuevos ya incluye M03 de forma atómica. No crea pedidos ni movimientos.

## Reportes de lectura · 01-10-2026

GET `/api/v1/informes/resumen` y GET `/api/v1/informes/exportar?tipo=ventas|pronosticos|pedidos`, para Administrador y Operador autenticados. Filtros inclusivos desde/hasta y modelo_id, máximo 366 días. CSV del período completo, sin paginación de exportación. [Contrato](contrato-informes.md). Vista `/informes` y dashboard en `/`; informes económicos/impacto siguen fuera de alcance.

## Rutas disponibles · 11-10-2026

- GET/PUT `/api/v1/flujo-automatizacion/configuracion`: parámetros reutilizables; guardar no agenda.
- POST `/api/v1/flujo-automatizacion/comprobar`: diagnóstico sin red ni inferencia.
- POST `/api/v1/flujo-automatizacion/programar`: calendario finito y autorización automática explícita.
- POST `/api/v1/programaciones-demo/{id}/gestionar`: PAUSAR/REANUDAR/CANCELAR/EJECUTAR_AHORA con motivo.
- PATCH `/api/v1/programaciones-demo/{id}`: horario real futuro con motivo.
- GET/PUT `/api/v1/promociones/regla`: última versión; escritura crea versión inmutable.
- GET `/api/v1/promociones/evaluaciones` y `/{id}`: sugerencias/rechazos con referencias.
- GET programaciones, ejecuciones y evaluaciones: `limite`, `desplazamiento`, `metadatos.total`.

[Contrato y errores](contrato-flujo-promociones.md). Solo Administrador modifica; tareas despachadas conservan sus efectos y estado.


## Proyecto Tienda independiente · 21-10-2026

La API Payme vive en otro proyecto/origen: `http://localhost:8001/api/v1/pagos`.
No añadir sus rutas ni tablas al backend de FoodSave. Configuración, cotización,
checkout, consulta privada y S2S firmado: [contrato Payme](contrato-payme-pruebas.md).
La tienda web corre en 3101 y consume FoodSave solo por su API pública; véase
[ADR-010](../arquitectura/decisiones/ADR-010-tienda-independiente-payme.md).

## Operaciones compatibles · 28-10-2026

Nuevas rutas autenticadas /operaciones/* y portal temporal /proveedor/pedidos/{token}: [contrato](contrato-operacion-integrada.md). Ventas usa /ventas/*; no se habilita /operaciones/ventas ni checkout unido. Tienda independiente conserva ADR-010.

## Ampliación vigente · 28-10-2026 · Tienda por API

Rutas implementadas en /api/v1/tienda-admin y /api/v1/integracion-tienda; réplica propia en API tienda /api/v1/integracion/catalogo, /catalogo y /stock. Recuperación privada /pagos/recuperar y reintento comercial POST /pagos/{id}/sincronizar. Esquemas/autenticación y estados en [contrato de integración](contrato-integracion-tienda.md).
