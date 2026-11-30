import { solicitar } from "@/services/http";

export type EstadoSimulacion = {
  habilitada: boolean;
  pausada: boolean;
  intensidad: string;
  ultima_actividad: string | null;
  hoy: string;
  hora_local: string;
  horario: string;
  tickets_hoy: Partial<Record<"PRESENCIAL" | "TIENDA", number>>;
  ingresos_hoy: string;
  plan_hoy_id: number | null;
  historial_hasta: string | null;
  ventas: {
    tickets: number;
    unidades: number;
    tienda: number;
    errores: number;
    sin_stock: number;
    hora_local?: string;
    ultimo_error?: string;
  } | null;
  preparacion: Record<string, unknown> | null;
};

export const estadoSimulacion = (token: string, signal?: AbortSignal) =>
  solicitar<EstadoSimulacion>("/simulacion/estado", { token, signal, silencioso: true });

export const ajustarSimulacion = (token: string, body: { pausada?: boolean; intensidad?: string }) =>
  solicitar<EstadoSimulacion>("/simulacion", { token, method: "PATCH", body });

export const ejecutarSimulacion = (token: string) =>
  solicitar<{ estado: EstadoSimulacion }>("/simulacion/ejecutar", { token, method: "POST" });
