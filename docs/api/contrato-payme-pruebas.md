# Payme Flex en preproducción · 21-10-2026

> **Actualización 28-10-2026:** la implementación de catálogo, promociones aprobadas, reservas y ventas TIENDA por HTTP se documenta en [el contrato vigente](contrato-integracion-tienda.md). Sustituye las menciones históricas de integración pendiente de este documento para esas capacidades. El modo ejemplo sigue sin afectar inventario; Payme continúa solo en preproducción. Cierre diario, simuladores y ML siguen pendientes.

Ampliación expresa de Axel: integrar Payme para pruebas, con un botón por método.
Sustituye el pago local ficticio del checkout; no habilita cobros de producción ni
conecta el catálogo de ejemplo con inventario/Ventas/ML. Autor: Codex para Axel;
tienda bajo coordinación de Rojas, infraestructura de Cueva.

## Proyectos y frontera

La tienda es proyecto independiente (frontend 3101/API propia 8001), con Compose,
dependencias y datos propios. FoodSave solo se consume por HTTP. No imports ni DB
compartida. [ADR-010](../arquitectura/decisiones/ADR-010-tienda-independiente-payme.md)
y [arranque/configuración](../../tienda/README.md). El catálogo de ejemplo no requiere
FoodSave disponible. Las APIs reales de catálogo/stock/pedido siguen pendientes.

## Contrato antes de conectar consumidores

- Métodos exactos: `CARD`, `YAPE`, `QR`, `PAGOEFECTIVO`. Cada instancia de Flex recibe
  `display_settings.methods: [metodo]`. No captura de tarjetas propia ni PAN/CVV en API.
- Orígenes de red fijos de preproducción: auth/API Alignet y SDK `flex.dev.pay-me.cloud`.
  Secretos y Access Token solo en backend; navegador recibe nonce temporal/payload.
- Catálogo de prueba versionado en backend; cotización con Decimal/céntimos y moneda
  604/PEN. El navegador nunca decide cuánto se cobra. No utiliza precios/IDs del
  inventario administrativo; reserva y descuento de stock real siguen pendientes.
- Sesión de pago persistida con operación numérica única y snapshot de comprador,
  entrega, líneas y total. La clave UUID4 de checkout es una capacidad secreta del
  navegador: backend guarda su SHA-256. No equivale a identidad Google verificada.
- Solo Consulta autenticada del backend o notificación RSA/SHA-512 válida confirma
  pago. `meta.status.code`, abrir el formulario, cierre, QR/CIP generado y callback
  del navegador no autorizan una compra. Pendientes conservan estado y acceso.
- Repetición de clave/cuerpo devuelve la misma operación; cambiar solo `metodo`
  reutiliza ID, operación, importe y capacidad mientras siga `CREADO` sin ninguna
  transacción registrada. Otros cambios de cuerpo devuelven 409. Una operación
  con transacción registrada no cambia de método (409 `PAYME_PAGO_EN_CURSO`).
  Consulta/resultado sin la capacidad correcta devuelve 404.
- Intentos de transacción conservados; notificaciones idempotentes y fuera de orden
  no degradan un pago aprobado a pendiente. No hay reintento automático de cobro.
- Al alternar botones se termina el SDK anterior antes de preparar el siguiente,
  cada uno con un solo método. El borrador conserva su UUID aun si falla el nonce.
  El snapshot guarda los métodos efectivamente preparados: una respuesta tardía de
  un formulario anterior se verifica y conserva; no se admite un método que nunca
  se preparó. El resultado refleja el método real confirmado por Payme. Un callback
  recibido sin verificar bloquea temporalmente el cambio; el botón activo permite
  consultar el estado. Cerrar el SDK sin resultado permite volver a elegir.

## Rutas bajo `/api/v1/pagos`

| Ruta | Entrada / comportamiento |
|---|---|
| `GET /configuracion` | Solo disponibilidad, ambiente de pruebas y cuatro métodos; sin credenciales. |
| `POST /cotizar` | `{lineas:[{producto_id,cantidad}]}`; cotización sin efecto (catálogo de prueba o, en modo `api`, FoodSave). **Desde el 30-11-2026 (FUN-002):** `disponible` y `cantidad_maxima` dependen solo de `estado_stock`. Agotado admite 0, `ULTIMAS_UNIDADES` 1 y `DISPONIBLE` 6 por línea, de modo que la respuesta no permite deducir el stock real probando cantidades. `POST /pagos` aplica el mismo tope y devuelve `409 STOCK_INSUFICIENTE`. Riesgo residual: con promoción, el subtotal sigue mostrando cuántas unidades (hasta el tope) tienen precio promocional. |
| `POST /` | `clave_checkout` UUID4, método, líneas, comprador `{nombres,apellidos,correo}`, entrega; persiste operación, obtiene nonce y devuelve configuración Flex de un solo método. |
| `GET /mios` | FUN-006 (30-11-2026): cabecera `X-Sesion-Cliente` con el token de la tienda. La API valida el token con FoodSave (`GET /api/v1/tienda/sesion`, solo HTTP) y lista los 50 pagos más recientes vinculados a ese cliente, desde cualquier dispositivo. Sin sesión válida: `401 SESION_CLIENTE_REQUERIDA`. El checkout sigue siendo de **comprador invitado**: `POST /` acepta la misma cabecera opcional y, si es válida, guarda el vínculo en `pago_cliente`; si es inválida o falta, la compra sigue sin vínculo. |
| `GET /{id}` | Capacidad en `Authorization: Bearer <clave_checkout>`; snapshot y resultado seguro del pago. |
| `POST /{id}/verificar` | Misma capacidad, `{transaction_id?:string}`; consulta Payme, contrasta comercio/operación/método/monto/moneda y persiste estado. |
| `POST /notificaciones` | Body crudo y header `signature`; verificación RSA PKCS1v15/SHA-512 con llave de preproducción; no acepta callbacks del navegador como evidencia. |

No se guardan respuestas completas del proveedor: solo identificador, estado,
fecha, huella del evento y datos de continuación permitidos (CIP/URL/expiración).
Sin credenciales, los cuatro métodos se muestran deshabilitados con estado de
configuración pendiente. Fallos de red no se presentan como pagos aprobados.

## Configuración y alcance de prueba

`PAYME_HABILITADO`, `PAYME_CLIENT_ID`, `PAYME_CLIENT_SECRET`, `PAYME_MERCHANT_CODE`;
llave pública S2S opcional por `PAYME_WEBHOOK_PUBLIC_KEY` si Payme rota la publicada.
Almacenamiento SQLite exclusivo del proyecto `tienda/`, volumen `pagos`; no hay
migración Payme en FoodSave ni conexión a su base. Credenciales en `tienda/.env`. Se requiere HTTPS público y registro con Payme para recibir
S2S desde fuera de localhost; Consulta permite revisar desde la página de estado.
Credenciales reales de preproducción y certificación por método quedan a cargo
del usuario; mocks no acreditan cobro externo.

## Referencias oficiales

- [Inicialización y métodos](https://docs.pay-me.com/checkout-web/flex/inicializar-el-componente)
- [Token](https://docs.pay-me.com/api-de-pagos/autenticacion), [nonce](https://docs.pay-me.com/checkout-web/flex/api-nonce)
- [Payload](https://docs.pay-me.com/checkout-web/flex/construccion-del-payload)
- [Consulta](https://docs.pay-me.com/payin/consulta), [S2S](https://docs.pay-me.com/payin/notificaciones)
- [PagoEfectivo pendiente](https://docs.pay-me.com/payin/autorizacion-pagoefectivo)


## Checkout invitado · ajuste solicitado por Axel

Sin inicio de sesión ni restricción Gmail para iniciar pagos sandbox. El checkout
muestra solo datos de entrega y método de pago; comprador con nombres/apellidos y
correo válido de cualquier proveedor como datos de facturación Payme. T02 Google
queda opcional en la navegación y separado del permiso de iniciar esta prueba.
El checkout acepta una sesión de cliente opcional mediante `X-Sesion-Cliente`. La tienda valida la sesión por HTTP con `GET /api/v1/tienda/sesion/vinculo` en FoodSave. La identidad se deriva del emisor y sujeto de Google verificados y queda vinculada al crear el pago en la misma transacción. Una sesión inválida permite comprar como invitado. La tabla SQLite `identidad_pago` se agrega al arrancar.

`GET /api/v1/pagos/mios` devuelve hasta 50 operaciones de esa identidad. Los pagos previos vinculados solo por ID numérico conservan acceso con la capacidad del navegador que los inició. Las sesiones de cliente emitidas antes de este cambio requieren volver a iniciar sesión con Google.


## Límites, tamaño de pedido, retención y diagnóstico (30-11-2026, auditoría Parte 3)

- **SEC-001:** `POST /cotizar` (120 por minuto) y `POST /` (20 cada 10 minutos) están limitados por IP: `429 DEMASIADAS_SOLICITUDES`. Un pedido admite hasta `TIENDA_MAX_UNIDADES_POR_PEDIDO` unidades en total (40 por defecto); si se supera, `422 PEDIDO_DEMASIADO_GRANDE`. Detrás de Docker Desktop todas las peticiones locales comparten la IP del gateway, así que en local el límite es casi global. En producción, la IP real debe llegar por un proxy de confianza.
- **SEC-006:** el conciliador anonimiza comprador y entrega (`(retirado)`) de los pagos terminales con más de `TIENDA_RETENCION_DIAS` días (90 por defecto). Se conservan importe, estado, operación y cotización. El lote selecciona solo pagos elegibles que aún tienen datos pendientes de retiro. Los pagos en curso y las ventas aprobadas pendientes de registro permanecen disponibles para conciliación.
- **SEC-003:** `TIENDA_DOCS_HABILITADA=0` oculta `/docs` y `/openapi.json`.
- **OPS-003:** cada respuesta lleva `X-Request-ID`; los 500 devuelven `error.id_peticion` y registran la traza (archivo, línea y función) sin el mensaje de la excepción.

**Cotización pública.** El tope por línea se deduce del estado de stock. Una línea inadmisible devuelve `disponible: false`, `cantidad_maxima`, `subtotal: null` y remueve los segmentos de promoción. El total queda en `null` y se omite la huella mientras haya una línea inadmisible. Crear el pago en ese estado devuelve `409 STOCK_INSUFICIENTE` antes de reservar o pedir un nonce.
