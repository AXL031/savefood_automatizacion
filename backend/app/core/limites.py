"""SEC-001: límite de tasa por IP para rutas públicas de FoodSave (ventana deslizante en memoria).

Un solo worker de uvicorn por instalación; el estado se reinicia con la API. Detrás de Docker
Desktop las peticiones locales comparten la IP del gateway (límite casi global en local).
"""
import os
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from app.core.errores import ErrorAPI

_ventanas: dict[tuple[str, str], deque] = defaultdict(deque)
_candado = Lock()


def controlar(accion: str, clave: str, maximo: int, ventana_s: int) -> None:
    ahora = time.monotonic()
    with _candado:
        marcas = _ventanas[(accion, clave)]
        while marcas and ahora - marcas[0] >= ventana_s:
            marcas.popleft()
        if len(marcas) >= maximo:
            raise ErrorAPI(429, "DEMASIADAS_SOLICITUDES", "Demasiadas solicitudes desde este equipo. Espera un momento.")
        marcas.append(ahora)


def reiniciar() -> None:
    with _candado:
        _ventanas.clear()


def limite_sesion_google(request: Request) -> None:
    try:
        maximo = max(1, int(os.getenv("TIENDA_LIMITE_SESION_POR_MINUTO", "30")))
    except ValueError:
        maximo = 30
    controlar("sesion-google", request.client.host if request.client else "desconocida", maximo, 60)
