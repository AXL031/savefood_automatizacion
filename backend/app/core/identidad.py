"""Dependencias públicas de identidad y autorización."""

import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.base_datos import obtener_sesion
from app.core.errores import ErrorAPI
from app.modules.autenticacion.modelos import Usuario

seguridad = HTTPBearer(auto_error=False)


def sesion_revocada(validas_desde: datetime | None, iat) -> bool:
    """FUN-007: un token emitido antes del último cierre de sesión ya no vale (granularidad de 1 s)."""
    if validas_desde is None:
        return False
    if validas_desde.tzinfo is None:
        validas_desde = validas_desde.replace(tzinfo=timezone.utc)
    try:
        emitido = int(iat)
    except (TypeError, ValueError):
        return True  # Token sin `iat` (anterior a 0028): no se puede probar que sea posterior.
    return emitido < int(validas_desde.timestamp())


def cerrar_sesiones(titular) -> None:
    """Revoca todas las sesiones vigentes del titular (usuario o cliente). No confirma."""
    titular.sesiones_validas_desde = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=1)


def identidad_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(seguridad),
    sesion: Session = Depends(obtener_sesion),
) -> Usuario:
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise ErrorAPI(status.HTTP_401_UNAUTHORIZED, "AUTENTICACION_REQUERIDA", "Inicia sesión para continuar")
    try:
        payload = jwt.decode(credenciales.credentials, os.environ["JWT_SECRET"], algorithms=["HS256"])
        usuario_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise ErrorAPI(status.HTTP_401_UNAUTHORIZED, "CREDENCIAL_INVALIDA", "Credencial inválida") from None
    usuario = sesion.get(Usuario, usuario_id)
    if not usuario or not usuario.activo:
        raise ErrorAPI(status.HTTP_401_UNAUTHORIZED, "USUARIO_NO_DISPONIBLE", "Usuario no disponible")
    if sesion_revocada(usuario.sesiones_validas_desde, payload.get("iat")):
        raise ErrorAPI(status.HTTP_401_UNAUTHORIZED, "SESION_CERRADA", "La sesión se cerró. Vuelve a iniciar sesión.")
    return usuario


def requiere_administrador(usuario: Usuario = Depends(identidad_actual)) -> Usuario:
    if usuario.rol != "ADMINISTRADOR":
        raise ErrorAPI(status.HTTP_403_FORBIDDEN, "PERMISO_DENEGADO", "Se requiere administrador")
    return usuario
