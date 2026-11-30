import { HttpError, solicitar } from "./http";
import type { Negocio, Perfil, Sesion, CambioNegocio } from "@/types/autenticacion";

export function iniciarSesion(correo: string, contrasena: string): Promise<Sesion> {
  return solicitar<Sesion>("/autenticacion/iniciar-sesion", {
    method: "POST",
    body: { correo, contrasena },
  });
}

/** FUN-007: espera confirmación de revocación antes del cierre local. */
export async function cerrarSesionServidor(token: string): Promise<void> {
  try {
    const respuesta = await solicitar<{ cerrada: boolean }>("/autenticacion/cerrar-sesion", {
      method: "POST", token, signal: AbortSignal.timeout(5000), silencioso: true, manejarSesionVencida: false,
    });
    if (!respuesta.cerrada) throw new Error("El servidor no confirmó el cierre.");
  } catch (fallo) {
    if (!(fallo instanceof HttpError && fallo.codigo === "SESION_CERRADA")) throw fallo;
  }
}

export function obtenerPerfil(token: string, signal?: AbortSignal): Promise<Perfil> {
  return solicitar<Perfil>("/autenticacion/mi-perfil", { token, signal });
}

export function obtenerNegocio(token: string, signal?: AbortSignal): Promise<Negocio> {
  return solicitar<Negocio>("/negocios/actual", { token, signal });
}

export function actualizarNegocio(token: string, datos: CambioNegocio): Promise<Negocio> {
  return solicitar<Negocio>("/negocios/actual", { method: "PATCH", token, body: datos });
}
