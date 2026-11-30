# Contrato de riesgo de excedentes

Base: `/api/v1/excedentes`. Lectura con cualquier sesión; revisión manual solo Administrador. No crea movimientos de stock ni modifica planes.

## Cálculo

Para la fecha evaluada (por defecto, la fecha operativa) se toman los lotes de producto con saldo libre de reservas que cuentan como vendibles (`OPTIMO`, `PRIORIDAD` o `DESCONOCIDO` con fecha límite). Cada lote solo puede venderse hasta su `fecha_limite_venta` (o su caducidad si no tiene límite).

La demanda diaria esperada de cada producto se toma, en este orden:

1. `PRONOSTICO`: cantidad DISPONIBLE de la corrida COMPLETADA más reciente para esa fecha.
2. `PROMEDIO_HISTORIAL_7_DIAS`: promedio de `venta_diaria` conocida en los 7 días previos.
3. `PROMEDIO_TICKETS_7_DIAS`: promedio diario de tickets confirmados de caja y tienda en los 7 días previos.

Sin ninguna fuente, el nivel es `DESCONOCIDO` (una ausencia no se toma como cero). La simulación asigna la demanda de cada día al lote vigente que vence primero; lo que queda en un lote al pasar su límite es su excedente esperado.

Niveles: `BAJO` sin excedente; `ALTO` si el excedente es ≥ 3 unidades y ≥ 30 % del stock vendible; `MEDIO` en los demás casos.

## Regla ECA

CUANDO Beat ejecuta `foodsave.revisar_riesgo_excedente` (cada 600 s) o el administrador pulsa «Avisar riesgos altos ahora», SI un producto tiene riesgo ALTO, ENTONCES deja el aviso «Riesgo de excedente · <producto>» con la demanda, la fuente, el excedente y la acción sugerida. Clave `excedente:<fecha>:<producto>`: un aviso por producto y día.

## Rutas

| Método y ruta | Respuesta |
| --- | --- |
| `GET /riesgo?fecha` | `datos`: productos ordenados por nivel con stock vendible, demanda diaria, fuente, excedente esperado, nivel, acción sugerida y lotes. `metadatos`: fecha, conteo por nivel, totales y criterio de riesgo alto. |
| `POST /revisar` | Avisos nuevos creados y el mismo resumen. 403 para Operador. |

Pruebas: `backend/tests/integration/test_excedentes_riesgo.py`.
