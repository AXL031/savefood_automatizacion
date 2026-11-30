export type NivelRiesgo = "ALTO" | "MEDIO" | "BAJO" | "DESCONOCIDO";

export type RiesgoProducto = {
  producto_id: number;
  producto: string;
  stock_vendible: number;
  demanda_diaria: string | null;
  fuente_demanda: "PRONOSTICO" | "PROMEDIO_HISTORIAL_7_DIAS" | "PROMEDIO_TICKETS_7_DIAS" | null;
  excedente_esperado: number | null;
  nivel: NivelRiesgo;
  accion_sugerida: string;
  lotes: { lote_id: number; codigo_lote: string; saldo_libre: number; fecha_limite_venta: string; dias_para_vender: number; excedente_esperado: number }[];
};

export type MetaRiesgo = {
  fecha: string;
  productos: number;
  por_nivel: Record<NivelRiesgo, number>;
  excedente_esperado_total: number;
  stock_vendible_total: number;
  criterio_alto: { porcentaje_del_stock: string; unidades_minimas: number };
};

export const etiquetasFuente: Record<NonNullable<RiesgoProducto["fuente_demanda"]>, string> = {
  PRONOSTICO: "Pronóstico del día",
  PROMEDIO_HISTORIAL_7_DIAS: "Promedio del historial (7 días)",
  PROMEDIO_TICKETS_7_DIAS: "Promedio de tickets (7 días)",
};
