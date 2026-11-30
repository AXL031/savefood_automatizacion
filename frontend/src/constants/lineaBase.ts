/**
 * Referencia histórica AS-IS frente a TO-BE (copia de docs/indicadores/linea-base.json).
 * Generada con foodsave-ml/comparar_linea_base.py; si cambia el modelo, regenerar ambos archivos.
 */
export const LINEA_BASE_HISTORICA = {
  tramo: {"inicio": "2022-07-01", "fin": "2022-09-30"},
  pares: 4047,
  filas: [{"metodo": "mismo_dia_semana_anterior", "wape_pct": 32.56, "mae": 5.9857, "faltantes": 12051.0, "sobrantes": 12173.0, "costo": 36275.0}, {"metodo": "promedio_7_dias", "wape_pct": 29.77, "mae": 5.4712, "faltantes": 11060.0, "sobrantes": 11082.0, "costo": 33202.0}, {"metodo": "venta_de_ayer", "wape_pct": 32.54, "mae": 5.9812, "faltantes": 12130.0, "sobrantes": 12076.0, "costo": 36336.0}, {"metodo": "catboost", "wape_pct": 24.2, "mae": 4.448, "faltantes": 6840.0, "sobrantes": 11161.0, "costo": 24841.0}],
} as const;
