"""Compara el modelo CatBoost con la estimación ingenua (AS-IS) en el tramo de prueba.

Uso con un artefacto existente:
  python foodsave-ml/comparar_linea_base.py \\
      --csv ventas_diarias_normalizadas.csv \\
      --artefacto-dir /ruta/a/model_artifacts \\
      --salida docs/indicadores/linea-base.json

Uso desde el CSV del piloto (normaliza y entrena en una carpeta temporal):
  python foodsave-ml/comparar_linea_base.py \\
      --bakery foodsave-ml/bakery_sales_limpio_final.csv \\
      --comercio piloto --sucursal principal \\
      --salida docs/indicadores/linea-base.json

El tramo de prueba, la elegibilidad de productos (productos entrenados y al menos
N observaciones en 28 días) y las métricas son los mismos que usa ejecutar_backtest.py.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from catboost import CatBoostRegressor

from ejecutar_backtest import _filtrar_cobertura
from features import FEATURES, construir_features
from linea_base import DESCRIPCION_METODOS, comparar
from metadata import verificar_artefacto_completo


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    origen = parser.add_mutually_exclusive_group(required=True)
    origen.add_argument("--csv", type=Path, help="CSV normalizado")
    origen.add_argument("--bakery", type=Path, help="CSV legacy de la panadería")
    parser.add_argument("--artefacto-dir", type=Path, help="Artefacto existente (con --csv)")
    parser.add_argument("--comercio", default="piloto")
    parser.add_argument("--sucursal", default="principal")
    parser.add_argument("--salida", type=Path, default=None, help="JSON de resultados")
    parser.add_argument("--markdown", type=Path, default=None, help="Resumen en Markdown")
    return parser.parse_args()


def _preparar_desde_bakery(bakery: Path, comercio: str, sucursal: str, carpeta: Path) -> tuple[Path, Path]:
    from artefacto import entrenar_y_exportar
    from normalizar_ventas import normalizar
    from particion import calcular_particion

    frame, _ = normalizar(bakery, "bakery", comercio, sucursal)
    csv = carpeta / "ventas_diarias_normalizadas.csv"
    frame.to_csv(csv, index=False)
    particion = calcular_particion(csv, comercio, sucursal)
    artefacto = carpeta / "artefacto"
    artefacto.mkdir()
    entrenar_y_exportar(csv, comercio, sucursal, particion, artefacto, version="comparacion-linea-base")
    return csv, artefacto


def ejecutar_comparacion(csv: Path, artefacto_dir: Path) -> dict:
    meta = verificar_artefacto_completo(artefacto_dir)
    particion = meta["particion"]
    modelo = CatBoostRegressor()
    modelo.load_model(str(artefacto_dir / meta.get("artefacto", "catboost_model.cbm")))

    features = construir_features(
        csv_path=csv,
        comercio_id=meta["comercio_id"],
        sucursal_id=meta["sucursal_id"],
        inicio=particion["inicio_prueba"],
        fin=particion["fin_prueba"],
    )
    elegibles = _filtrar_cobertura(features, meta).reset_index(drop=True)

    def predecir_modelo(filas):
        if filas.empty:
            return np.array([])
        return np.rint(np.maximum(0.0, modelo.predict(filas[FEATURES])))

    resultado = comparar(elegibles, predecir_modelo, nombre_modelo="catboost")
    resultado.update({
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version_modelo": meta["version_modelo"],
        "tramo_prueba": {"inicio": particion["inicio_prueba"], "fin": particion["fin_prueba"]},
        "filas_elegibles": int(len(elegibles)),
        "nota": (
            "Comparación exploratoria: el tramo de prueba ya se inspeccionó durante el "
            "desarrollo. La línea base representa reglas de estimación manual; no es una "
            "medición de campo del proceso AS-IS."
        ),
    })
    return resultado


def a_markdown(resultado: dict) -> str:
    filas = [
        "| Método | Pares evaluables | MAE | WAPE | Faltantes | Sobrantes | Costo 2:1 | Días por debajo |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in resultado["resultados"]:
        m, e = r["metricas"], r["errores"]
        nombre = DESCRIPCION_METODOS.get(r["metodo"], "Modelo CatBoost cuantílico (TO-BE)")
        filas.append(
            f"| {nombre} | {m['pares_evaluables']} | {m['mae']} | {m['wape_pct']} % | "
            f"{e['unidades_faltantes']:.0f} | {e['unidades_sobrantes']:.0f} | "
            f"{e['costo_relativo_2_a_1']:.0f} | {e['dias_total_por_debajo_de_la_venta']} de {e['dias_evaluados']} |"
        )
    mejora = resultado.get("mejora_modelo_vs_mismo_dia_semana_anterior") or {}
    lineas = [
        "# Línea base ingenua frente al modelo",
        "",
        f"Tramo de prueba: {resultado['tramo_prueba']['inicio']} a {resultado['tramo_prueba']['fin']}. "
        f"Versión del modelo: `{resultado['version_modelo']}`. Filas comunes: {resultado['filas_comunes']}.",
        "",
        *filas,
        "",
    ]
    if mejora:
        lineas.append("Variación del modelo frente a «mismo día de la semana anterior»:")
        lineas.append("")
        for clave, datos in mejora.items():
            lineas.append(
                f"- {clave}: {datos['linea_base']} → {datos['modelo']} "
                f"({datos['variacion_relativa_pct']} %)"
            )
        lineas.append("")
    lineas.append(resultado["nota"])
    return "\n".join(lineas) + "\n"


def main() -> None:
    args = _args()
    with tempfile.TemporaryDirectory() as temporal:
        if args.bakery:
            csv, artefacto = _preparar_desde_bakery(
                args.bakery, args.comercio, args.sucursal, Path(temporal)
            )
        else:
            if not args.artefacto_dir:
                print("[ERROR] --csv requiere --artefacto-dir", file=sys.stderr)
                sys.exit(1)
            csv, artefacto = args.csv, args.artefacto_dir
        resultado = ejecutar_comparacion(csv, artefacto)

    print(a_markdown(resultado))
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(a_markdown(resultado), encoding="utf-8")


if __name__ == "__main__":
    main()
