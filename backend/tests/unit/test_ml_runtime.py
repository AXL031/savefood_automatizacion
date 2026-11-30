"""ARQ-011: la ruta de foodsave-ml ignora carpetas vacías y detecta módulos ocultos."""
import sys
import types

import pytest

from app.modules.pronosticos import ml_runtime


def test_ignora_carpeta_vacia_y_usa_la_que_tiene_codigo(tmp_path, monkeypatch):
    vacia, real = tmp_path / "backend" / "foodsave-ml", tmp_path / "foodsave-ml"
    vacia.mkdir(parents=True); real.mkdir()
    (real / "metadata.py").write_text("VALOR = 1\n", encoding="utf-8")
    monkeypatch.setattr(ml_runtime, "_candidatos", lambda: (vacia, real))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "metadata", raising=False)
    ml_runtime.preparar_ruta_ml()
    assert sys.path[0] == str(real)


def test_sin_codigo_ml_falla_con_mensaje(tmp_path, monkeypatch):
    monkeypatch.setattr(ml_runtime, "_candidatos", lambda: (tmp_path / "a", tmp_path / "b"))
    with pytest.raises(RuntimeError, match="No se encuentra foodsave-ml"):
        ml_runtime.preparar_ruta_ml()


def test_detecta_metadata_cargado_desde_otro_lugar(tmp_path, monkeypatch):
    real = tmp_path / "foodsave-ml"; real.mkdir()
    (real / "metadata.py").write_text("", encoding="utf-8")
    ajeno = types.ModuleType("metadata"); ajeno.__file__ = str(tmp_path / "otro" / "metadata.py")
    monkeypatch.setattr(ml_runtime, "_candidatos", lambda: (real,))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setitem(sys.modules, "metadata", ajeno)
    with pytest.raises(RuntimeError, match="otro paquete lo oculta"):
        ml_runtime.preparar_ruta_ml()
