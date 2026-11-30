import { solicitar } from "@/services/http";
import type { Cumplimiento } from "@/types/produccion";

export function consultarCumplimiento(token: string, desde?: string, hasta?: string, signal?: AbortSignal) {
  const p = new URLSearchParams();
  if (desde) p.set("desde", desde);
  if (hasta) p.set("hasta", hasta);
  return solicitar<Cumplimiento>(`/produccion/cumplimiento?${p}`, { token, signal });
}
