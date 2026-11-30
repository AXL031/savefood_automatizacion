import { solicitar, solicitarSobre } from "@/services/http";
import type { RiesgoProducto } from "@/types/excedentes";

export const consultarRiesgo = (token: string, fecha?: string, signal?: AbortSignal) =>
  solicitarSobre<RiesgoProducto[]>(`/excedentes/riesgo${fecha ? `?fecha=${encodeURIComponent(fecha)}` : ""}`, { token, signal });

export const revisarRiesgo = (token: string) =>
  solicitar<{ fecha: string; avisos: number[] }>("/excedentes/revisar", { token, method: "POST" });
