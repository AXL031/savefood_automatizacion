"""Línea base ingenua para comparar el pronóstico CatBoost con la estimación manual (AS-IS).

En el proceso actual el encargado estima la producción "a ojo", normalmente
repitiendo lo vendido en un día de referencia. Este módulo formaliza esas reglas
como pronósticos ingenuos reproducibles y los evalúa sobre los MISMOS pares
producto-día que el modelo, con las mismas métricas de POLITICA_EVALUACION.md.

Métodos (todos usan solo historia anterior a la fecha objetivo):

  - ``mismo_dia_semana_anterior``: repite la venta del mismo día de la semana
    anterior (regla habitual del encargado).
  - ``promedio_7_dias``: promedio de las ventas conocidas de los 7 días previos.
  - ``venta_de_ayer``: repite la venta del día anterior.

Si el dato de referencia es desconocido (no hubo registro), cada método recurre
en orden a ``promedio_7_dias`` y luego a ``promedio_28_dias``. Ninguna ausencia
se convierte en cero. Todas las predicciones aplican max(0, x) y np.rint, igual
que el contrato de inferencia del modelo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np
import pandas as pd

from metricas import ParEvaluacion, evaluar_pares


METODOS_LINEA_BASE: dict[str, tuple[str, ...]] = {
    "mismo_dia_semana_anterior": ("ventas_hace_7_dias", "promedio_7_dias", "promedio_28_dias"),
    "promedio_7_dias": ("promedio_7_dias", "promedio_28_dias"),
    "venta_de_ayer": ("ventas_ayer", "promedio_7_dias", "promedio_28_dias"),
}

DESCRIPCION_METODOS: dict[str, str] = {
    "mismo_dia_semana_anterior": "Repite la venta del mismo día de la semana anterior",
    "promedio_7_dias": "Promedio de las ventas conocidas de los 7 días previos",
    "venta_de_ayer": "Repite la venta del día anterior",
}

# Costo relativo acordado en EXPERIMENTOS_CATBOOST.md: un faltante pesa el doble que un sobrante.
COSTO_FALTANTE = 2.0
COSTO_SOBRANTE = 1.0


def predecir_linea_base(features: pd.DataFrame, metodo: str) -> np.ndarray:
    """Devuelve la predicción ingenua redondeada para cada fila de ``features``.

    Raises:
        ValueError: si el método no existe o faltan columnas de características.
    """
    if metodo not in METODOS_LINEA_BASE:
        raise ValueError(f"Método de línea base desconocido: {metodo!r}")
    columnas = METODOS_LINEA_BASE[metodo]
    faltan = [c for c in columnas if c not in features.columns]
    if faltan:
        raise ValueError(f"Faltan columnas de características: {faltan}")

    prediccion = pd.Series(np.nan, index=features.index, dtype="float64")
    for columna in columnas:
        prediccion = prediccion.fillna(pd.to_numeric(features[columna], errors="coerce"))
    # Si no hay ninguna referencia conocida, el encargado no tendría a qué recurrir:
    # se conserva NaN y la fila se informa como sin estimación.
    valores = prediccion.to_numpy(dtype="float64")
    return np.where(np.isnan(valores), np.nan, np.rint(np.maximum(0.0, valores)))


@dataclass(frozen=True)
class ResumenErrores:
    """Errores direccionales sobre los pares evaluables (venta real conocida)."""

    unidades_faltantes: float
    unidades_sobrantes: float
    dias_por_debajo: int
    dias_evaluados: int

    @property
    def costo_relativo(self) -> float:
        return COSTO_FALTANTE * self.unidades_faltantes + COSTO_SOBRANTE * self.unidades_sobrantes

    def as_dict(self) -> dict:
        return {
            "unidades_faltantes": round(self.unidades_faltantes, 2),
            "unidades_sobrantes": round(self.unidades_sobrantes, 2),
            "costo_relativo_2_a_1": round(self.costo_relativo, 2),
            "dias_total_por_debajo_de_la_venta": self.dias_por_debajo,
            "dias_evaluados": self.dias_evaluados,
        }


def resumir_errores(pares: Sequence[ParEvaluacion]) -> ResumenErrores:
    """Suma faltantes (real > previsto) y sobrantes (previsto > real) sin imputar ausencias."""
    faltantes = 0.0
    sobrantes = 0.0
    por_dia: dict[str, list[float]] = {}
    for par in pares:
        if par.real is None:
            continue
        faltantes += max(0.0, par.real - par.previsto)
        sobrantes += max(0.0, par.previsto - par.real)
        totales = por_dia.setdefault(par.fecha_local, [0.0, 0.0])
        totales[0] += par.previsto
        totales[1] += par.real
    dias_debajo = sum(1 for previsto, real in por_dia.values() if previsto < real)
    return ResumenErrores(faltantes, sobrantes, dias_debajo, len(por_dia))


def construir_pares(
    filas: pd.DataFrame,
    predicciones: Sequence[float],
) -> list[ParEvaluacion]:
    """Arma pares de evaluación; omite filas sin predicción (NaN)."""
    pares: list[ParEvaluacion] = []
    for prediccion, (_, fila) in zip(predicciones, filas.iterrows()):
        if prediccion is None or (isinstance(prediccion, float) and np.isnan(prediccion)):
            continue
        real = fila["unidades_vendidas"]
        pares.append(ParEvaluacion(
            producto_id=str(fila["article"]),
            fecha_local=pd.to_datetime(fila["fecha_objetivo"]).strftime("%Y-%m-%d"),
            previsto=float(prediccion),
            real=float(real) if pd.notna(real) else None,
        ))
    return pares


def evaluar_metodo(
    nombre: str,
    filas: pd.DataFrame,
    predictor: Callable[[pd.DataFrame], Sequence[float]],
) -> dict:
    """Evalúa un método sobre ``filas`` y devuelve métricas y errores direccionales."""
    predicciones = list(predictor(filas))
    pares = construir_pares(filas, predicciones)
    metricas = evaluar_pares(pares).as_dict()
    errores = resumir_errores(pares).as_dict()
    return {
        "metodo": nombre,
        "filas_sin_estimacion": int(len(filas) - len(pares)),
        "metricas": metricas,
        "errores": errores,
    }


def comparar(
    filas: pd.DataFrame,
    predictor_modelo: Callable[[pd.DataFrame], Sequence[float]] | None = None,
    nombre_modelo: str = "catboost",
) -> dict:
    """Compara los métodos ingenuos y, si se entrega, el modelo sobre las mismas filas.

    Para que la comparación sea justa, se evalúan solo las filas donde TODOS los
    métodos tienen estimación; así cada método se mide sobre los mismos pares.
    """
    predicciones = {
        metodo: predecir_linea_base(filas, metodo) for metodo in METODOS_LINEA_BASE
    }
    mascara = np.ones(len(filas), dtype=bool)
    for valores in predicciones.values():
        mascara &= ~np.isnan(valores)
    comunes = filas.loc[mascara]

    resultados = [
        evaluar_metodo(metodo, comunes, lambda f, m=metodo: predecir_linea_base(f, m))
        for metodo in METODOS_LINEA_BASE
    ]
    if predictor_modelo is not None:
        resultados.append(evaluar_metodo(nombre_modelo, comunes, predictor_modelo))

    referencia = resultados[0]
    comparacion = None
    if predictor_modelo is not None:
        modelo = resultados[-1]
        comparacion = _mejora(referencia, modelo)

    return {
        "filas_comunes": int(len(comunes)),
        "filas_excluidas_sin_referencia": int(len(filas) - len(comunes)),
        "resultados": resultados,
        "descripcion_metodos": DESCRIPCION_METODOS,
        "mejora_modelo_vs_mismo_dia_semana_anterior": comparacion,
    }


def _variacion(antes: float | None, despues: float | None) -> float | None:
    if antes in (None, 0) or despues is None:
        return None
    return round(100.0 * (despues - antes) / antes, 2)


def _mejora(base: dict, modelo: dict) -> dict:
    return {
        "wape_pct": {
            "linea_base": base["metricas"]["wape_pct"],
            "modelo": modelo["metricas"]["wape_pct"],
            "variacion_relativa_pct": _variacion(
                base["metricas"]["wape_pct"], modelo["metricas"]["wape_pct"]
            ),
        },
        "mae": {
            "linea_base": base["metricas"]["mae"],
            "modelo": modelo["metricas"]["mae"],
            "variacion_relativa_pct": _variacion(base["metricas"]["mae"], modelo["metricas"]["mae"]),
        },
        "unidades_faltantes": {
            "linea_base": base["errores"]["unidades_faltantes"],
            "modelo": modelo["errores"]["unidades_faltantes"],
            "variacion_relativa_pct": _variacion(
                base["errores"]["unidades_faltantes"], modelo["errores"]["unidades_faltantes"]
            ),
        },
        "unidades_sobrantes": {
            "linea_base": base["errores"]["unidades_sobrantes"],
            "modelo": modelo["errores"]["unidades_sobrantes"],
            "variacion_relativa_pct": _variacion(
                base["errores"]["unidades_sobrantes"], modelo["errores"]["unidades_sobrantes"]
            ),
        },
        "costo_relativo_2_a_1": {
            "linea_base": base["errores"]["costo_relativo_2_a_1"],
            "modelo": modelo["errores"]["costo_relativo_2_a_1"],
            "variacion_relativa_pct": _variacion(
                base["errores"]["costo_relativo_2_a_1"], modelo["errores"]["costo_relativo_2_a_1"]
            ),
        },
    }
