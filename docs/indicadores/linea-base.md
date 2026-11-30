# Línea base ingenua frente al modelo

Tramo de prueba: 2022-07-01 a 2022-09-30. Versión del modelo: `comparacion-linea-base`. Filas comunes: 5066.

| Método | Pares evaluables | MAE | WAPE | Faltantes | Sobrantes | Costo 2:1 | Días por debajo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repite la venta del mismo día de la semana anterior | 4047 | 5.9857 | 32.56 % | 12051 | 12173 | 36275 | 46 de 90 |
| Promedio de las ventas conocidas de los 7 días previos | 4047 | 5.4712 | 29.77 % | 11060 | 11082 | 33202 | 36 de 90 |
| Repite la venta del día anterior | 4047 | 5.9812 | 32.54 % | 12130 | 12076 | 36336 | 50 de 90 |
| Modelo CatBoost cuantílico (TO-BE) | 4047 | 4.448 | 24.2 % | 6840 | 11161 | 24841 | 24 de 90 |

Variación del modelo frente a «mismo día de la semana anterior»:

- wape_pct: 32.56 → 24.2 (-25.68 %)
- mae: 5.9857 → 4.448 (-25.69 %)
- unidades_faltantes: 12051.0 → 6840.0 (-43.24 %)
- unidades_sobrantes: 12173.0 → 11161.0 (-8.31 %)
- costo_relativo_2_a_1: 36275.0 → 24841.0 (-31.52 %)

Comparación exploratoria: el tramo de prueba ya se inspeccionó durante el desarrollo. La línea base representa reglas de estimación manual; no es una medición de campo del proceso AS-IS.
