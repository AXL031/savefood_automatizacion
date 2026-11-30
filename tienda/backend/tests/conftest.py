"""Configuración común: el limitador de tasa (SEC-001) es estado de proceso; se reinicia en cada prueba."""
import pytest

from checkout import limites


@pytest.fixture(autouse=True)
def _limites_limpios():
    limites.reiniciar()
    yield
    limites.reiniciar()
