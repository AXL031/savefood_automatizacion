import os
from datetime import datetime, timedelta, timezone
from threading import Lock

import jwt
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.core.identidad import cerrar_sesiones, identidad_actual
from app.modules.autenticacion.modelos import Usuario

router = APIRouter(prefix="/autenticacion", tags=["autenticacion"])
password_hash = PasswordHash.recommended()


class Credenciales(BaseModel):
    correo: EmailStr
    contrasena: str


class Perfil(BaseModel):
    id: int
    correo: str
    nombre: str
    rol: str


MAX_FALLOS = 5
VENTANA_FALLOS = timedelta(minutes=15)
_fallos: dict[str, list[datetime]] = {}
_candado = Lock()


def _fallos_vigentes(correo: str, ahora: datetime) -> list[datetime]:
    """Fallos del correo dentro de la ventana. En memoria del proceso: instalación local de un solo worker (ARQ-013)."""
    vigentes = [t for t in _fallos.get(correo, []) if ahora - t < VENTANA_FALLOS]
    if vigentes:
        _fallos[correo] = vigentes
    else:
        _fallos.pop(correo, None)
    return vigentes


def reiniciar_intentos() -> None:
    with _candado:
        _fallos.clear()


@router.post("/iniciar-sesion")
def iniciar_sesion(datos: Credenciales, sesion: Session = Depends(obtener_sesion)):
    correo = datos.correo.lower()
    ahora = datetime.now(timezone.utc)
    with _candado:
        fallos = _fallos_vigentes(correo, ahora)
        if len(fallos) >= MAX_FALLOS:
            minutos = max(1, int((VENTANA_FALLOS - (ahora - fallos[0])).total_seconds() // 60) + 1)
            raise ErrorAPI(status.HTTP_429_TOO_MANY_REQUESTS, "DEMASIADOS_INTENTOS",
                           f"Demasiados intentos fallidos. Vuelve a intentarlo en {minutos} min.")
    usuario = sesion.scalar(select(Usuario).where(Usuario.correo == correo))
    if not usuario or not usuario.activo or not password_hash.verify(datos.contrasena, usuario.hash_contrasena):
        with _candado:
            _fallos.setdefault(correo, []).append(ahora)
        raise ErrorAPI(status.HTTP_401_UNAUTHORIZED, "CREDENCIALES_INVALIDAS", "Credenciales inválidas")
    with _candado:
        _fallos.pop(correo, None)
    emitido = datetime.now(timezone.utc)
    expira = emitido + timedelta(minutes=30)
    token = jwt.encode({"sub": str(usuario.id), "iat": int(emitido.timestamp()), "exp": expira},
                       os.environ["JWT_SECRET"], algorithm="HS256")
    return {"datos": {"token_acceso": token, "tipo": "bearer", "expira_en": expira.isoformat()}}


@router.post("/cerrar-sesion")
def cerrar_sesion(usuario: Usuario = Depends(identidad_actual), sesion: Session = Depends(obtener_sesion)):
    """FUN-007: revoca en el servidor todas las sesiones del usuario (todos sus dispositivos)."""
    cerrar_sesiones(sesion.merge(usuario))
    sesion.commit()
    return {"datos": {"cerrada": True}}


@router.get("/mi-perfil")
def mi_perfil(usuario: Usuario = Depends(identidad_actual)):
    return {"datos": Perfil.model_validate(usuario, from_attributes=True).model_dump()}
