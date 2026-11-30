# Contrato de producción frente al plan

`GET /api/v1/produccion/cumplimiento?desde&hasta` (cualquier sesión; por defecto, 30 días hasta la fecha operativa; 422 `PERIODO_INVALIDO` si el período está desordenado o supera 366 días).

| Campo | Significado |
| --- | --- |
| `planificado` | Suma de `cantidad_producir` de los elementos con cálculo de los planes del período. |
| `producido` | Unidades registradas en tandas (`registro_operacion` PRODUCCION) para esos planes. |
| `cumplimiento_pct` | producido ÷ planificado × 100. |
| `vendido` | Tickets confirmados de caja y tienda del mismo día, solo de productos del plan. |
| `merma_de_lo_ingresado` | Unidades de merma de los lotes que ingresaron ese día (producción o entradas), aunque la baja ocurra después. |
| `serie_diaria` | Las mismas cifras por fecha, con `venta_sobre_producido_pct`. |
| `detalle_planes` | Por plan y producto: planificado, producido, pendiente y cumplimiento. |

Solo lectura: no modifica planes ni stock. Pruebas: `backend/tests/integration/test_produccion_cumplimiento.py`.
