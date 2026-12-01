"""Importa la implementación ML compartida incluida en la imagen backend.

`foodsave-ml` expone módulos de nivel superior con nombres genéricos
(`metadata`, `features`, `artefacto`…). Para que una carpeta vacía o un paquete
instalado con el mismo nombre no los sustituya en silencio (auditoría ARQ-011),
solo se acepta una carpeta que contenga `MARCADOR`, y se comprueba que
`metadata` se resuelva desde ella.
"""

import importlib.util
import sys
from pathlib import Path

MARCADOR = "metadata.py"


def _candidatos() -> tuple[Path, ...]:
    padres = Path(__file__).resolve().parents
    return padres[3] / "foodsave-ml", padres[4] / "foodsave-ml"


def preparar_ruta_ml() -> None:
    ruta = next((c for c in _candidatos() if (c / MARCADOR).is_file()), None)
    if ruta is None:
        raise RuntimeError("No se encuentra foodsave-ml (con metadata.py) junto al backend")
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))
    cargado = sys.modules.get("metadata")
    origen = getattr(cargado, "__file__", None) if cargado else getattr(importlib.util.find_spec("metadata"), "origin", None)
    if not origen or Path(origen).resolve().parent != ruta.resolve():
        raise RuntimeError(f"El módulo 'metadata' se resuelve fuera de {ruta}; otro paquete lo oculta.")
