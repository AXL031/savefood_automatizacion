"""SEC-001: límites de tasa por IP para las rutas públicas que reservan stock o consultan a FoodSave.

Ventana deslizante en memoria del proceso (un solo worker de uvicorn). Se reinicia con la API.
La IP es la del socket: detrás de Docker Desktop todas las peticiones locales comparten la IP del
gateway, así que en local el límite actúa casi como global. En producción, un proxy de confianza
debe entregar la IP real (y conviene un límite también en el proxy).
"""
import os
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from .errores import ErrorAPI

_ventanas: dict[tuple[str, str], deque] = defaultdict(deque)
_candado = Lock()


def _limite(nombre: str, defecto: int) -> int:
    try:
        return max(1, int(os.getenv(nombre, str(defecto))))
    except ValueError:
        return defecto


def controlar(accion: str, clave: str, maximo: int, ventana_s: int) -> None:
    ahora = time.monotonic()
    with _candado:
        marcas = _ventanas[(accion, clave)]
        while marcas and ahora - marcas[0] >= ventana_s:
            marcas.popleft()
        if len(marcas) >= maximo:
            espera = int(ventana_s - (ahora - marcas[0])) + 1
            raise ErrorAPI(429, "DEMASIADAS_SOLICITUDES",
                           f"Demasiadas solicitudes desde este equipo. Vuelve a intentarlo en {espera} s.")
        marcas.append(ahora)


def reiniciar() -> None:
    with _candado:
        _ventanas.clear()


def _ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def limite_cotizar(request: Request) -> None:
    controlar("cotizar", _ip(request), _limite("TIENDA_LIMITE_COTIZAR_POR_MINUTO", 120), 60)


def limite_pagos(request: Request) -> None:
    """Cada checkout reserva stock real (modo api) hasta 20 min: se limita su frecuencia por IP."""
    controlar("pagos", _ip(request), _limite("TIENDA_LIMITE_PAGOS_POR_10_MIN", 20), 600)


def maximo_unidades_por_pedido() -> int:
    return _limite("TIENDA_MAX_UNIDADES_POR_PEDIDO", 40)
