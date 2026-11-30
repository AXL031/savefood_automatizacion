# Guía de desarrollo — Indicadores AS-IS / TO-BE

**Carpeta:** `docs/indicadores`.

**Responsable:** Kevin Bohorquez. Coordina esta carpeta; cada dominio aporta sus mediciones.

**Bloque:** Pronósticos, analítica e indicadores.

## Leer antes de trabajar

- [Instrucciones para IA](../../AGENTS.md).
- [Política de evaluación del modelo](../../foodsave-ml/POLITICA_EVALUACION.md).
- [Experimentos y costo 2:1](../../foodsave-ml/EXPERIMENTOS_CATBOOST.md).

## Trabajo en esta carpeta

Guarda resultados reproducibles que sustentan la comparación entre el proceso manual (AS-IS) y el automatizado (TO-BE). Cada archivo indica el comando que lo genera; no editar cifras a mano. Si cambia el modelo o los datos, volver a ejecutar el comando y versionar el resultado nuevo.

- `linea-base.json` y `linea-base.md`: salida de `foodsave-ml/comparar_linea_base.py`.
- `medicion-tiempos.md`: protocolo y registro del ejercicio cronometrado manual frente al sistema.
