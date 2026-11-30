export type LineaCumplimiento = {
  producto_id: number;
  producto: string | null;
  planificado: number | null;
  producido: number;
  pendiente: number | null;
  cumplimiento_pct: number | null;
  estado: string;
};

export type Cumplimiento = {
  periodo: { desde: string; hasta: string };
  planes: number;
  planificado: number;
  producido: number;
  vendido: number;
  merma_de_lo_ingresado: number;
  cumplimiento_pct: number | null;
  serie_diaria: { fecha: string; planificado: number; producido: number; vendido: number; merma_de_lo_ingresado: number; cumplimiento_pct: number | null; venta_sobre_producido_pct: number | null }[];
  detalle_planes: { plan_id: number; fecha: string; estado: string; planificado: number; producido: number; cumplimiento_pct: number | null; lineas: LineaCumplimiento[] }[];
};
