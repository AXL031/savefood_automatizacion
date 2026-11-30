import { solicitar, solicitarSobre } from "@/services/http";
import type { RegistroMerma, ResultadoBajaVencidos, ResumenMerma, SolicitudMerma } from "@/types/desperdicio";

function periodo(desde?: string, hasta?: string) {
  const p = new URLSearchParams();
  if (desde) p.set("desde", desde);
  if (hasta) p.set("hasta", hasta);
  return p;
}

export const resumenMerma = (token: string, desde?: string, hasta?: string, signal?: AbortSignal) =>
  solicitarSobre<ResumenMerma>(`/desperdicio/resumen?${periodo(desde, hasta)}`, { token, signal });

export const listarMermas = (token: string, desde?: string, hasta?: string, signal?: AbortSignal) =>
  solicitarSobre<RegistroMerma[]>(`/desperdicio/registros?${periodo(desde, hasta)}&limite=500`, { token, signal });

export const registrarMerma = (token: string, body: SolicitudMerma) =>
  solicitar<RegistroMerma>("/desperdicio/mermas", { token, method: "POST", body });

export const revisarVencidos = (token: string) =>
  solicitar<ResultadoBajaVencidos>("/desperdicio/revisar-vencidos", { token, method: "POST" });
