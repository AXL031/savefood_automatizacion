import { solicitar } from "@/services/http";
import type { Indicadores } from "@/types/indicadores";

export function consultarIndicadores(token: string, desde?: string, hasta?: string, signal?: AbortSignal) {
  const p = new URLSearchParams();
  if (desde) p.set("desde", desde);
  if (hasta) p.set("hasta", hasta);
  return solicitar<Indicadores>(`/informes/indicadores?${p}`, { token, signal });
}
