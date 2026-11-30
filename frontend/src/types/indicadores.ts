type Metricas = { mae: number; wape_pct: number | null; unidades_faltantes: number; unidades_sobrantes: number } | null;

export type Indicadores = {
  periodo: { desde: string; hasta: string };
  generado_en: string;
  automatizacion: {
    ejecuciones: number; completadas: number; fallidas: number; tasa_exito_pct: number | null; con_reintento: number;
    duracion_mediana_s: number | null; duracion_p95_s: number | null; hora_programada_a_resultado_mediana_s: number | null;
    programadas_completadas: number; por_tipo: { tipo: string; total: number; completadas: number; fallidas: number; con_reintento: number }[];
  };
  pronostico: { pares: number; pares_con_linea_base: number; modelo: Metricas; modelo_en_pares_comunes?: Metricas; linea_base: Metricas; mejora_wape_puntos?: number | null; regla_linea_base?: string };
  control: Record<"fallos_definitivos" | "desviaciones" | "merma" | "riesgo_excedente" | "proveedor", { total: number; resueltos: number }> & { avisos: number };
  compras: { pedidos: number; enviados: number; aprobacion_a_envio_mediana_s: number | null; envios_inciertos: number; por_estado: Record<string, number> };
  historial_operativo: { unidades_en_tickets: number; unidades_cerradas_al_historial: number; cobertura_cierre_pct: number | null };
  merma: { unidades_producto: number; valor_estimado: string; tasa_merma_pct: number | null; unidades_vendidas: number; registros: number };
  produccion: { planes: number; planificado: number; producido: number; cumplimiento_pct: number | null; vendido: number };
  riesgo_excedente_actual: { productos: number; por_nivel: Record<string, number>; excedente_esperado_total: number; stock_vendible_total: number };
  notificaciones: { por_estado: Record<string, number>; enviadas: number };
};
