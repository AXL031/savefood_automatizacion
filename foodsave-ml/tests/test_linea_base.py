"""Pruebas de la línea base ingenua usada como referencia del proceso AS-IS."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from linea_base import (  # noqa: E402
    comparar,
    construir_pares,
    predecir_linea_base,
    resumir_errores,
)
from metricas import ParEvaluacion  # noqa: E402
from comparar_linea_base import a_markdown  # noqa: E402


def _filas(**columnas) -> pd.DataFrame:
    base = {
        "article": ["A", "B", "C"],
        "fecha_objetivo": ["2022-07-01", "2022-07-01", "2022-07-02"],
        "ventas_ayer": [4.0, np.nan, 2.0],
        "ventas_hace_7_dias": [10.0, np.nan, np.nan],
        "promedio_7_dias": [6.4, 3.5, np.nan],
        "promedio_28_dias": [7.0, 3.0, 5.6],
        "unidades_vendidas": [12.0, 3.0, np.nan],
    }
    base.update(columnas)
    return pd.DataFrame(base)


class TestPrediccion(unittest.TestCase):
    def test_mismo_dia_semana_anterior_con_respaldo_sin_imputar_ceros(self):
        prediccion = predecir_linea_base(_filas(), "mismo_dia_semana_anterior")
        # A usa hace 7 días; B recurre al promedio de 7; C al de 28 (redondeado).
        self.assertEqual(prediccion.tolist(), [10.0, 4.0, 6.0])

    def test_venta_de_ayer_y_promedio(self):
        self.assertEqual(predecir_linea_base(_filas(), "venta_de_ayer").tolist(), [4.0, 4.0, 2.0])
        self.assertEqual(predecir_linea_base(_filas(), "promedio_7_dias").tolist(), [6.0, 4.0, 6.0])

    def test_sin_ninguna_referencia_conserva_nan(self):
        filas = _filas(ventas_hace_7_dias=[np.nan] * 3, promedio_7_dias=[np.nan] * 3,
                       promedio_28_dias=[np.nan] * 3)
        self.assertTrue(np.isnan(predecir_linea_base(filas, "mismo_dia_semana_anterior")).all())

    def test_no_devuelve_negativos(self):
        filas = _filas(ventas_hace_7_dias=[-3.0, 1.0, 1.0])
        self.assertEqual(predecir_linea_base(filas, "mismo_dia_semana_anterior")[0], 0.0)

    def test_metodo_desconocido(self):
        with self.assertRaises(ValueError):
            predecir_linea_base(_filas(), "intuicion")


class TestErrores(unittest.TestCase):
    def test_faltantes_sobrantes_y_dias_por_debajo(self):
        pares = [
            ParEvaluacion("A", "2022-07-01", previsto=10, real=12),
            ParEvaluacion("B", "2022-07-01", previsto=4, real=3),
            ParEvaluacion("C", "2022-07-02", previsto=6, real=None),
            ParEvaluacion("D", "2022-07-02", previsto=5, real=2),
        ]
        resumen = resumir_errores(pares)
        self.assertEqual(resumen.unidades_faltantes, 2)
        self.assertEqual(resumen.unidades_sobrantes, 4)
        self.assertEqual(resumen.dias_por_debajo, 1)
        self.assertEqual(resumen.dias_evaluados, 2)
        self.assertEqual(resumen.costo_relativo, 8)

    def test_construir_pares_omite_filas_sin_estimacion(self):
        pares = construir_pares(_filas(), [10.0, np.nan, 6.0])
        self.assertEqual([p.producto_id for p in pares], ["A", "C"])
        self.assertIsNone(pares[1].real)


class TestComparacion(unittest.TestCase):
    def test_compara_todos_los_metodos_sobre_las_mismas_filas(self):
        filas = _filas()
        resultado = comparar(filas, lambda f: np.full(len(f), 11.0))
        self.assertEqual(resultado["filas_comunes"], 3)
        metodos = [r["metodo"] for r in resultado["resultados"]]
        self.assertEqual(metodos[-1], "catboost")
        pares = {r["metodo"]: r["metricas"]["pares_evaluables"] for r in resultado["resultados"]}
        self.assertEqual(set(pares.values()), {2})
        mejora = resultado["mejora_modelo_vs_mismo_dia_semana_anterior"]
        # Línea base: |12-10| + |3-4| = 3 sobre 15; modelo: |12-11| + |3-11| = 9.
        self.assertEqual(mejora["wape_pct"]["linea_base"], 20.0)
        self.assertEqual(mejora["wape_pct"]["modelo"], 60.0)
        self.assertEqual(mejora["wape_pct"]["variacion_relativa_pct"], 200.0)

    def test_excluye_filas_donde_algun_metodo_no_tiene_referencia(self):
        filas = _filas(ventas_ayer=[4.0, np.nan, np.nan], promedio_7_dias=[6.4, 3.5, np.nan],
                       promedio_28_dias=[7.0, 3.0, np.nan])
        resultado = comparar(filas)
        self.assertEqual(resultado["filas_comunes"], 2)
        self.assertEqual(resultado["filas_excluidas_sin_referencia"], 1)
        self.assertIsNone(resultado["mejora_modelo_vs_mismo_dia_semana_anterior"])

    def test_markdown_incluye_tabla_y_nota(self):
        resultado = comparar(_filas(), lambda f: np.full(len(f), 11.0))
        resultado.update({"tramo_prueba": {"inicio": "2022-07-01", "fin": "2022-07-02"},
                          "version_modelo": "prueba", "nota": "Nota exploratoria."})
        texto = a_markdown(resultado)
        self.assertIn("| Método |", texto)
        self.assertIn("Modelo CatBoost cuantílico (TO-BE)", texto)
        self.assertIn("Nota exploratoria.", texto)


if __name__ == "__main__":
    unittest.main()
