import { solicitar } from "@/services/http";

export type ConfiguracionAvisos = {
  telegram_habilitado: boolean;
  telegram_chat_id: string | null;
  correo_habilitado: boolean;
  correo_destino: string | null;
  tipos: string[];
  tipos_disponibles: Record<string, string>;
  smtp_configurado: boolean;
  desde_aviso_id: number;
};

export type EnvioExterno = {
  id: number; aviso_id: number; titulo: string; canal: "TELEGRAM" | "CORREO"; destino: string;
  estado: "PENDIENTE" | "ENVIANDO" | "ENVIADA" | "FALLIDA" | "PENDIENTE_VERIFICACION";
  intentos: number; message_id: number | null; ultimo_error: string | null; creado_en: string | null; enviado_en: string | null;
};

export const verConfiguracionAvisos = (token: string, signal?: AbortSignal) => solicitar<ConfiguracionAvisos>("/notificaciones/configuracion", { token, signal });
export const guardarConfiguracionAvisos = (token: string, body: Pick<ConfiguracionAvisos, "telegram_habilitado" | "telegram_chat_id" | "correo_habilitado" | "correo_destino" | "tipos">) =>
  solicitar<ConfiguracionAvisos>("/notificaciones/configuracion", { token, method: "PUT", body });
export const listarEnviosExternos = (token: string, signal?: AbortSignal) => solicitar<EnvioExterno[]>("/notificaciones/envios", { token, signal });
export const probarCanal = (token: string, canal: "TELEGRAM" | "CORREO") =>
  solicitar<{ estado: string; detalle: string | null; message_id: number | null }>("/notificaciones/prueba", { token, method: "POST", body: { canal } });
export const conciliarEnvio = (token: string, id: number, entregado: boolean) =>
  solicitar<{ id: number; estado: string }>(`/notificaciones/envios/${id}/conciliar`, { token, method: "POST", body: { entregado } });
