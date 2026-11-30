# Contrato de indicadores AS-IS / TO-BE

`GET /api/v1/informes/indicadores?desde&hasta` (cualquier sesión). Por defecto, 30 días hasta la fecha operativa; 422 `PERIODO_INVALIDO` si el período está desordenado o supera 366 días. Solo lee.

| Bloque | Indicadores | Fuente |
| --- | --- | --- |
| `automatizacion` | Ejecuciones, completadas, fallidas, tasa de éxito, con reintento, duración mediana y p95, mediana desde la hora programada hasta el resultado, desglose por tipo. | `ejecucion_automatizacion`, `intento_automatizacion`, `programacion_demo`. Cada ejecución se fecha por su primer instante conocido (inicio, despacho o fin). |
| `pronostico` | Pares evaluados; MAE, WAPE, faltantes y sobrantes del modelo; los mismos para la regla manual (mismo día de la semana anterior, o promedio de 7 días si no hubo registro) sobre los pares comunes; mejora en puntos de WAPE. | `evaluacion_pronostico` (última por producto-fecha de un modelo vigente y sobre la revisión actual observada) y `venta_diaria`. |
| `control` | Avisos del período por tipo (fallos definitivos, desviaciones, merma, riesgo de excedente, proveedor) y cuántos se resolvieron. | `aviso_operacion`. |
| `compras` | Pedidos por estado, enviados, mediana de aprobación a envío y envíos por verificar. | `pedido_compra`, `envio_pedido`. |
| `historial_operativo` | Unidades vendidas en tickets de los canales que van al historial (hoy solo `PRESENCIAL`, `ventas.cierre.CANALES`) y unidades llevadas al historial por el cierre del día. `cobertura_cierre_pct` = unidades vigentes cubiertas ÷ unidades confirmadas. Se compara por producto y fecha y el numerador se limita a las unidades de caja confirmadas; los tickets `TIENDA` no entran (ADR-009 §5, FUN-001). | Tickets confirmados y revisiones `CIERRE`. |
| `merma` | Unidades, valor estimado y tasa de merma. | `registro_merma` (ver contrato de merma). |
| `produccion` | Planes, planificado, producido, cumplimiento y vendido. | Ver contrato de producción. |
| `riesgo_excedente_actual` | Conteo por nivel y excedente esperado a la fecha operativa. | Ver contrato de excedentes. |
| `notificaciones` | Envíos externos por estado. | `notificacion_externa`. |

La referencia histórica (4 047 pares de julio–septiembre de 2022) está en [docs/indicadores/linea-base.md](../indicadores/linea-base.md) y se genera con `foodsave-ml/comparar_linea_base.py`.

Pruebas: `backend/tests/integration/test_indicadores_proceso.py`.
