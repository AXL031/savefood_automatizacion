import type { ApiEnvelope, ApiErrorBody } from "@/types/api";
import { ayudaPorEstado, notificar, tituloExito } from "@/services/avisos";

const baseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class HttpError extends Error {
  constructor(
    public readonly status: number,
    mensaje: string,
    public readonly codigo?: string,
    public readonly detalles: { campo: string; mensaje: string }[] = [],
  ) {
    super(mensaje);
    this.name = "HttpError";
  }
}

type Opciones = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  token?: string;
  body?: unknown;
  formData?: FormData;
  signal?: AbortSignal;
  /** No mostrar avisos emergentes (consultas en segundo plano). */
  silencioso?: boolean;
  /** Permite que el flujo de cierre informe su resultado antes de redirigir. */
  manejarSesionVencida?: boolean;
};

/**
 * Avisos emergentes: los errores de conexión o del servidor se muestran siempre; los demás errores
 * y los éxitos, solo en operaciones que cambian datos. Las consultas GET con error 4xx ya se
 * explican dentro de cada pantalla. Un 401 lleva al inicio de sesión sin aviso.
 */
function avisarResultado(ruta: string, metodo: string, status: number, error?: HttpError, silencioso = false) {
  try { avisarResultadoSinProteger(ruta, metodo, status, error, silencioso); } catch { /* el aviso nunca altera la operación */ }
}

function avisarResultadoSinProteger(ruta: string, metodo: string, status: number, error?: HttpError, silencioso = false) {
  if (silencioso || typeof window === "undefined") return;
  const cambiaDatos = metodo !== "GET";
  if (!error) {
    const titulo = cambiaDatos ? tituloExito(ruta, metodo) : null;
    if (titulo) notificar({ tono: "exito", titulo });
    return;
  }
  if (status === 401) return;
  if (!cambiaDatos && status !== 0 && status < 500) return;
  const detalle = error.detalles.length ? ` ${error.detalles.map((d) => d.mensaje).join(" · ")}` : "";
  notificar({
    tono: status === 0 || status >= 500 ? "error" : status === 409 || status === 429 ? "advertencia" : "error",
    titulo: status === 0 ? "Sin conexión con FoodSave" : cambiaDatos ? "No se pudo completar la operación" : "No se pudieron cargar los datos",
    mensaje: `${error.message}${detalle}`,
    ayuda: ayudaPorEstado(status),
  });
}

function mensajeError(body: ApiErrorBody | null, status: number): string {
  if (body?.error?.mensaje) return body.error.mensaje;
  if (typeof body?.detail === "string") return body.detail;
  if (Array.isArray(body?.detail)) return body.detail.map((item) => item.msg ?? "Dato inválido").join("; ");
  if (status === 401) return "Tu sesión venció. Vuelve a iniciar sesión.";
  if (status === 403) return "No tienes permiso para realizar esta acción.";
  if (status === 404) return "La ruta o el registro solicitado no existe.";
  if (status === 501) return "Esta función no está disponible por ahora.";
  return `No se pudo completar la solicitud (${status}).`;
}

export async function solicitarSobre<T>(ruta: string, opciones: Opciones = {}): Promise<ApiEnvelope<T>> {
  const metodo = opciones.method ?? "GET";
  try {
    const sobre = await solicitarSobreSinAviso<T>(ruta, opciones);
    avisarResultado(ruta, metodo, 200, undefined, opciones.silencioso);
    return sobre;
  } catch (error) {
    if (error instanceof HttpError) avisarResultado(ruta, metodo, error.status, error, opciones.silencioso);
    throw error;
  }
}

async function solicitarSobreSinAviso<T>(ruta: string, opciones: Opciones): Promise<ApiEnvelope<T>> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`${baseUrl}/api/v1${ruta}`, {
      method: opciones.method ?? "GET",
      headers: {
        ...(opciones.body !== undefined && !opciones.formData ? { "Content-Type": "application/json" } : {}),
        ...(opciones.token ? { Authorization: `Bearer ${opciones.token}` } : {}),
      },
      body: opciones.formData ?? (opciones.body === undefined ? undefined : JSON.stringify(opciones.body)),
      signal: opciones.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new HttpError(0, "No se pudo conectar con el servidor. Revisa tu conexión e inténtalo otra vez.");
  }

  const texto = await respuesta.text();
  let body: ApiEnvelope<T> | ApiErrorBody | null = null;
  if (texto) {
    try {
      body = JSON.parse(texto) as ApiEnvelope<T> | ApiErrorBody;
    } catch {
      throw new HttpError(respuesta.status, "El servidor devolvió una respuesta inesperada. Inténtalo otra vez.");
    }
  }
  if (!respuesta.ok) {
    if (respuesta.status === 401 && opciones.token && opciones.manejarSesionVencida !== false && typeof window !== "undefined") {
      window.dispatchEvent(new Event("foodsave:sesion-vencida"));
    }
    const errorBody = body as ApiErrorBody | null;
    throw new HttpError(
      respuesta.status,
      mensajeError(errorBody, respuesta.status),
      errorBody?.error?.codigo,
      errorBody?.error?.detalles ?? [],
    );
  }
  if (!body || !("datos" in body)) throw new HttpError(respuesta.status, "El servidor no devolvió datos. Inténtalo otra vez.");
  return body;
}

export async function solicitar<T>(ruta: string, opciones: Opciones = {}): Promise<T> {
  return (await solicitarSobre<T>(ruta, opciones)).datos;
}

/** Descarga autenticada: el token nunca se coloca en la URL. */
export async function solicitarArchivo(ruta: string, opciones: { token: string; signal?: AbortSignal }): Promise<Blob> {
  try {
    const archivo = await solicitarArchivoSinAviso(ruta, opciones);
    notificar({ tono: "exito", titulo: "Archivo CSV generado", mensaje: "La descarga empezará en tu navegador." });
    return archivo;
  } catch (error) {
    if (error instanceof HttpError) notificar({ tono: "error", titulo: "No se pudo descargar el archivo", mensaje: error.message, ayuda: ayudaPorEstado(error.status) });
    throw error;
  }
}

async function solicitarArchivoSinAviso(ruta: string, opciones: { token: string; signal?: AbortSignal }): Promise<Blob> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`${baseUrl}/api/v1${ruta}`, {
      headers: { Authorization: `Bearer ${opciones.token}` }, signal: opciones.signal, cache: "no-store",
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new HttpError(0, "No se pudo conectar con el servidor. Revisa tu conexión e inténtalo otra vez.");
  }
  if (!respuesta.ok) {
    if (respuesta.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event("foodsave:sesion-vencida"));
    const body = await respuesta.json().catch(() => null) as ApiErrorBody | null;
    throw new HttpError(respuesta.status, mensajeError(body, respuesta.status), body?.error?.codigo);
  }
  if (!respuesta.headers.get("Content-Type")?.startsWith("text/csv")) throw new HttpError(respuesta.status, "No se pudo generar el archivo CSV. Inténtalo otra vez.");
  return respuesta.blob();
}

/**
 * Envía un formulario multipart, para subir los archivos de la primera carga.
 *
 * No se fija `Content-Type`: el navegador lo completa con el `boundary`. Se
 * comparte el mismo manejo de sobre y de error que `solicitar`.
 */
export async function enviarFormulario<T>(
  ruta: string,
  formulario: FormData,
  opciones: { token?: string; signal?: AbortSignal } = {},
): Promise<T> {
  try {
    const datos = await enviarFormularioSinAviso<T>(ruta, formulario, opciones);
    avisarResultado(ruta, "POST", 200);
    return datos;
  } catch (error) {
    if (error instanceof HttpError) avisarResultado(ruta, "POST", error.status, error);
    throw error;
  }
}

async function enviarFormularioSinAviso<T>(
  ruta: string,
  formulario: FormData,
  opciones: { token?: string; signal?: AbortSignal },
): Promise<T> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`${baseUrl}/api/v1${ruta}`, {
      method: "POST",
      headers: opciones.token ? { Authorization: `Bearer ${opciones.token}` } : undefined,
      body: formulario,
      signal: opciones.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new HttpError(0, "No se pudo conectar con el servidor. Revisa tu conexión e inténtalo otra vez.");
  }

  const texto = await respuesta.text();
  let body: ApiEnvelope<T> | ApiErrorBody | null = null;
  if (texto) {
    try {
      body = JSON.parse(texto) as ApiEnvelope<T> | ApiErrorBody;
    } catch {
      throw new HttpError(respuesta.status, "El servidor devolvió una respuesta inesperada. Inténtalo otra vez.");
    }
  }
  if (!respuesta.ok) {
    if (respuesta.status === 401 && opciones.token && typeof window !== "undefined") {
      window.dispatchEvent(new Event("foodsave:sesion-vencida"));
    }
    const errorBody = body as ApiErrorBody | null;
    throw new HttpError(
      respuesta.status,
      mensajeError(errorBody, respuesta.status),
      errorBody?.error?.codigo,
      errorBody?.error?.detalles ?? [],
    );
  }
  if (!body || !("datos" in body)) throw new HttpError(respuesta.status, "El servidor no devolvió datos. Inténtalo otra vez.");
  return body.datos;
}
