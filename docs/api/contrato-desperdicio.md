# Contrato de merma (desperdicio real)

Base: `/api/v1/desperdicio`. Lecturas con cualquier sesión; escrituras solo con rol Administrador. Respuestas en el sobre `{"datos": …}`; errores con `{"error": {"codigo", "mensaje", "detalles"}}`.

## Regla ECA de baja automática

CUANDO Beat ejecuta `foodsave.registrar_merma_vencida` (cada 600 s) o el administrador pulsa «Dar de baja lotes vencidos ahora», SI un lote de producto pasó su `fecha_limite_venta` o su día 5 de vida, o un lote de insumo pasó su `fecha_caducidad`, conserva saldo y no tiene reservas activas de la tienda, ENTONCES el sistema descuenta todo su saldo con un movimiento `MERMA`, guarda un `registro_merma` (origen `AUTOMATICA`, causa `VENCIMIENTO`) con el valor a precio de venta vigente y deja un aviso «Merma por vencimiento» en la bandeja.

La fecha evaluada es la fecha operativa: la del escenario si `configuracion_operacion` usa reloj `ESCENARIO`; si no, la fecha local del negocio. La clave `vencimiento:<tipo>:<lote>:<fecha>` impide repetir la baja. `MERMA_AUTOMATICA=0` desactiva solo la tarea de Beat.

## Rutas

| Método y ruta | Uso | Respuestas |
| --- | --- | --- |
| `GET /resumen?desde&hasta` | Totales del período: unidades, valor estimado, tasa de merma, por causa, por día, por producto e insumos. Por defecto, últimos 30 días hasta la fecha operativa. `metadatos.fecha_operativa`. | 200; 422 `PERIODO_INVALIDO` (desordenado o > 366 días) |
| `GET /registros?desde&hasta&limite&desplazamiento` | Registros con producto o insumo, lote, cantidad, valor, causa, origen y `movimiento_id`. | 200 |
| `POST /mermas` | Baja manual. Cuerpo: `clave_idempotencia`, `tipo_item` (`PRODUCTO`/`INGREDIENTE`), `lote_id`, `cantidad`, `causa` (`DANO`, `CALIDAD`, `VENCIMIENTO`, `OTRO`), `motivo`. | 201 creada; 200 repetida con el mismo contenido; 409 `CLAVE_REUTILIZADA`, 409 `STOCK_INSUFICIENTE` (descuenta reservas), 404 `LOTE_NO_ENCONTRADO`, 422 cantidad fraccionaria de producto, 403 Operador |
| `POST /revisar-vencidos` | Ejecuta la baja automática ahora. Devuelve lotes dados de baja, unidades, cantidad de insumos, valor, lotes omitidos por reserva y aviso. | 200; repetir no crea otra baja |

## Indicadores

- Tasa de merma = unidades de producto dadas de baja ÷ (unidades vendidas en tickets confirmados + unidades dadas de baja) del período.
- Valor estimado = cantidad × último precio de venta del producto. Los insumos no tienen costo registrado y no suman valor.

Pruebas: `backend/tests/integration/test_desperdicio_merma.py`.
