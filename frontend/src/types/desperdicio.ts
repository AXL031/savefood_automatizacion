export type CausaMerma = "VENCIMIENTO" | "DANO" | "CALIDAD" | "OTRO";

export type RegistroMerma = {
  id: number;
  fecha: string;
  origen: "AUTOMATICA" | "MANUAL";
  causa: CausaMerma;
  tipo_item: "PRODUCTO" | "INGREDIENTE";
  item_id: number;
  item: string | null;
  lote_id: number;
  /** Entero para productos; texto decimal para insumos en su unidad base. */
  cantidad: number | string;
  valor_estimado: string | null;
  movimiento_id: number;
  motivo: string;
  creado_en: string | null;
};

export type ResumenMerma = {
  periodo: { desde: string; hasta: string };
  unidades_producto: number;
  valor_estimado: string;
  registros: number;
  unidades_vendidas: number;
  tasa_merma_pct: number | null;
  por_causa: { causa: CausaMerma; unidades: number }[];
  por_dia: { fecha: string; unidades: number; valor_estimado: string }[];
  por_producto: { producto_id: number; producto: string | null; unidades: number; valor_estimado: string }[];
  insumos: { ingrediente_id: number; ingrediente: string | null; cantidad: string }[];
};

export type ResultadoBajaVencidos = {
  fecha: string;
  registros: number[];
  lotes_dados_de_baja: number;
  unidades_producto: number;
  cantidad_ingredientes: string;
  valor_estimado: string;
  lotes_omitidos_por_reserva: number[];
  aviso_id: number | null;
};

export type SolicitudMerma = {
  clave_idempotencia: string;
  tipo_item: "PRODUCTO" | "INGREDIENTE";
  lote_id: number;
  cantidad: string;
  causa: CausaMerma;
  motivo: string;
};

export const etiquetasCausa: Record<CausaMerma, string> = {
  VENCIMIENTO: "Vencimiento", DANO: "Daño", CALIDAD: "Calidad", OTRO: "Otra causa",
};
