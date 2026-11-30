"use client";
import Link from "next/link";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { LINEA_BASE_HISTORICA } from "@/constants/lineaBase";
import { consultarIndicadores } from "@/services/indicadores";
import type { Indicadores } from "@/types/indicadores";

const num = (v: number | null | undefined, sufijo = "") => v === null || v === undefined ? "Sin dato" : `${v.toLocaleString("es-PE", { maximumFractionDigits: 2 })}${sufijo}`;
const segundos = (v: number | null) => v === null ? "Sin dato" : v < 120 ? `${num(v)} s` : `${num(v / 60)} min`;
const nombresMetodo: Record<string, string> = {
  mismo_dia_semana_anterior: "AS-IS · mismo día de la semana anterior", promedio_7_dias: "AS-IS · promedio de 7 días",
  venta_de_ayer: "AS-IS · venta de ayer", catboost: "TO-BE · modelo CatBoost cuantílico",
};

function Kpi({ titulo, valor, nota }: { titulo: string; valor: ReactNode; nota?: string }) {
  return <div><span>{titulo}</span><strong>{valor}</strong>{nota && <small className="helper-text">{nota}</small>}</div>;
}

/** Indicadores del proceso: cómo cambia la operación con FoodSave frente al proceso manual. */
export function PanelIndicadores({ token }: { token: string }) {
  const [filtro, setFiltro] = useState<{ desde?: string; hasta?: string }>({});
  const [borrador, setBorrador] = useState({ desde: "", hasta: "" });
  const [d, setD] = useState<Indicadores | null>(null), [error, setError] = useState(""), [cargando, setCargando] = useState(true);

  useEffect(() => {
    const c = new AbortController(); setCargando(true); setError("");
    consultarIndicadores(token, filtro.desde, filtro.hasta, c.signal).then((v) => { if (!c.signal.aborted) { setD(v); setBorrador({ desde: v.periodo.desde, hasta: v.periodo.hasta }); } })
      .catch((e: unknown) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudieron calcular los indicadores."); })
      .finally(() => { if (!c.signal.aborted) setCargando(false); });
    return () => c.abort();
  }, [token, filtro]);

  function aplicar(e: FormEvent) { e.preventDefault(); setFiltro({ ...borrador }); }
  const base = LINEA_BASE_HISTORICA.filas[0], modelo = LINEA_BASE_HISTORICA.filas[LINEA_BASE_HISTORICA.filas.length - 1];
  const variacion = (a: number, b: number) => `${((b - a) / a * 100).toLocaleString("es-PE", { maximumFractionDigits: 1 })} %`;

  return <>
    <section className="analytics-hero analytics-hero-compact"><div><span className="analytics-eyebrow">AS-IS frente a TO-BE</span><h2>¿Cuánto mejora el proceso?</h2>
      <p>La referencia manual es la regla con la que el encargado estimaba la producción: repetir lo vendido el mismo día de la semana anterior. Las cifras del período se calculan en vivo desde la base de datos.</p></div>
      <Link href="/informes" className="hero-link">Reportes ↗</Link></section>

    <section className="card"><h2>Referencia histórica</h2>
      <p>Tramo de prueba {LINEA_BASE_HISTORICA.tramo.inicio} a {LINEA_BASE_HISTORICA.tramo.fin}: {LINEA_BASE_HISTORICA.pares.toLocaleString("es-PE")} pares producto-día evaluados con las mismas reglas.</p>
      <div className="report-kpis">
        <Kpi titulo="WAPE (error relativo)" valor={`${num(base.wape_pct)} % → ${num(modelo.wape_pct)} %`} nota={`${variacion(base.wape_pct, modelo.wape_pct)} frente a la regla manual`} />
        <Kpi titulo="Unidades faltantes" valor={`${num(base.faltantes)} → ${num(modelo.faltantes)}`} nota={variacion(base.faltantes, modelo.faltantes)} />
        <Kpi titulo="Unidades sobrantes" valor={`${num(base.sobrantes)} → ${num(modelo.sobrantes)}`} nota={variacion(base.sobrantes, modelo.sobrantes)} />
        <Kpi titulo="Costo relativo 2:1" valor={`${num(base.costo)} → ${num(modelo.costo)}`} nota={variacion(base.costo, modelo.costo)} />
      </div>
      <TablaDatos filas={[...LINEA_BASE_HISTORICA.filas]} idFila={(f) => f.metodo} columnas={[
        { clave: "m", encabezado: "Método", celda: (f) => nombresMetodo[f.metodo] ?? f.metodo },
        { clave: "w", encabezado: "WAPE", numerica: true, celda: (f) => `${num(f.wape_pct)} %` },
        { clave: "mae", encabezado: "MAE", numerica: true, celda: (f) => num(f.mae) },
        { clave: "f", encabezado: "Faltantes", numerica: true, celda: (f) => num(f.faltantes) },
        { clave: "s", encabezado: "Sobrantes", numerica: true, celda: (f) => num(f.sobrantes) },
      ]} />
    </section>

    <section className="card section-space"><form className="report-filters" onSubmit={aplicar}>
      <label>Desde<input type="date" required value={borrador.desde} onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })} /></label>
      <label>Hasta, inclusive<input type="date" required value={borrador.hasta} onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })} /></label>
      <button className="button-primary" disabled={cargando}>Consultar</button>
    </form>{d && <p className="helper-text">Calculado el {new Date(d.generado_en).toLocaleString("es-PE")}.</p>}</section>
    {error && <EstadoPanel tono="alerta" titulo="No se pudieron calcular" descripcion={error} />}
    {cargando && <p role="status">Calculando indicadores…</p>}
    {d && <>
      <section className="card section-space"><h2>Pronóstico en operación</h2>
        <p>{d.pronostico.pares} pares evaluados; {d.pronostico.pares_con_linea_base} con dato para la regla manual. {d.pronostico.regla_linea_base}</p>
        <div className="report-kpis">
          <Kpi titulo="WAPE del modelo" valor={num(d.pronostico.modelo_en_pares_comunes?.wape_pct ?? d.pronostico.modelo?.wape_pct, " %")} />
          <Kpi titulo="WAPE de la regla manual" valor={num(d.pronostico.linea_base?.wape_pct, " %")} />
          <Kpi titulo="Mejora" valor={num(d.pronostico.mejora_wape_puntos, " pp")} nota="Puntos porcentuales de WAPE" />
          <Kpi titulo="Faltantes modelo / manual" valor={`${num(d.pronostico.modelo_en_pares_comunes?.unidades_faltantes)} / ${num(d.pronostico.linea_base?.unidades_faltantes)}`} />
        </div>
      </section>
      <section className="card section-space"><h2>Automatización y control</h2>
        <div className="report-kpis">
          <Kpi titulo="Tareas automáticas" valor={d.automatizacion.ejecuciones} nota={`${d.automatizacion.completadas} completadas · ${d.automatizacion.fallidas} fallidas`} />
          <Kpi titulo="Tasa de éxito" valor={num(d.automatizacion.tasa_exito_pct, " %")} nota={`${d.automatizacion.con_reintento} con reintento`} />
          <Kpi titulo="Hora programada → resultado" valor={segundos(d.automatizacion.hora_programada_a_resultado_mediana_s)} nota="Mediana; antes: cálculo manual" />
          <Kpi titulo="Duración de una tarea" valor={segundos(d.automatizacion.duracion_mediana_s)} nota={`p95 ${segundos(d.automatizacion.duracion_p95_s)}`} />
          <Kpi titulo="Fallos avisados" valor={d.control.fallos_definitivos.total} nota={`${d.control.fallos_definitivos.resueltos} resueltos`} />
          <Kpi titulo="Desviaciones del pronóstico" valor={d.control.desviaciones.total} nota={`${d.control.desviaciones.resueltos} resueltas`} />
          <Kpi titulo="Pedidos enviados" valor={`${d.compras.enviados} de ${d.compras.pedidos}`} nota={`Aprobación → envío: ${segundos(d.compras.aprobacion_a_envio_mediana_s)} · ${d.compras.envios_inciertos} por verificar`} />
          <Kpi titulo="Ventas al historial" valor={num(d.historial_operativo.cobertura_cierre_pct, " %")} nota={`${d.historial_operativo.unidades_cerradas_al_historial} de ${d.historial_operativo.unidades_en_tickets} unidades por cierre del día`} />
        </div>
        <TablaDatos filas={d.automatizacion.por_tipo} idFila={(t) => t.tipo} vacioTitulo="Sin tareas en el período" columnas={[
          { clave: "t", encabezado: "Tipo de tarea", celda: (t) => t.tipo },
          { clave: "n", encabezado: "Total", numerica: true, celda: (t) => t.total },
          { clave: "c", encabezado: "Completadas", numerica: true, celda: (t) => t.completadas },
          { clave: "f", encabezado: "Fallidas", numerica: true, celda: (t) => t.fallidas },
          { clave: "r", encabezado: "Con reintento", numerica: true, celda: (t) => t.con_reintento },
        ]} />
      </section>
      <section className="card section-space"><h2>Producción, merma y excedentes</h2>
        <div className="report-kpis">
          <Kpi titulo="Cumplimiento del plan" valor={num(d.produccion.cumplimiento_pct, " %")} nota={`${d.produccion.producido} de ${d.produccion.planificado} u. en ${d.produccion.planes} plan(es)`} />
          <Kpi titulo="Merma" valor={`${d.merma.unidades_producto} u.`} nota={`S/ ${d.merma.valor_estimado} · tasa ${num(d.merma.tasa_merma_pct, " %")}`} />
          <Kpi titulo="Riesgo alto de excedente hoy" valor={d.riesgo_excedente_actual.por_nivel.ALTO ?? 0} nota={`${d.riesgo_excedente_actual.excedente_esperado_total} u. esperadas`} />
          <Kpi titulo="Avisos enviados fuera" valor={d.notificaciones.enviadas} nota="Telegram o correo al administrador" />
        </div>
        <p className="helper-text"><Link href="/desperdicio">Merma</Link> · <Link href="/excedentes">Riesgo de excedentes</Link> · <Link href="/produccion">Producción vs plan</Link></p>
      </section>
    </>}
  </>;
}
