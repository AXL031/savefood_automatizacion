"use client";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { PanelDetalle } from "@/components/ui/PanelDetalle";
import { consultarCumplimiento } from "@/services/produccion";
import type { Cumplimiento } from "@/types/produccion";

const pct = (v: number | null) => v === null ? "Sin dato" : `${v.toLocaleString("es-PE")} %`;

/** Cierra el día: lo planificado, lo producido en tandas, lo vendido y lo que terminó como merma. */
export function PanelCumplimiento({ token }: { token: string }) {
  const [filtro, setFiltro] = useState<{ desde?: string; hasta?: string }>({});
  const [borrador, setBorrador] = useState({ desde: "", hasta: "" });
  const [datos, setDatos] = useState<Cumplimiento | null>(null), [error, setError] = useState(""), [cargando, setCargando] = useState(true);
  const [plan, setPlan] = useState<Cumplimiento["detalle_planes"][number] | null>(null);

  useEffect(() => {
    const c = new AbortController(); setCargando(true); setError("");
    consultarCumplimiento(token, filtro.desde, filtro.hasta, c.signal).then((d) => {
      if (c.signal.aborted) return; setDatos(d); setBorrador({ desde: d.periodo.desde, hasta: d.periodo.hasta });
    }).catch((e: unknown) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar."); })
      .finally(() => { if (!c.signal.aborted) setCargando(false); });
    return () => c.abort();
  }, [token, filtro]);

  function aplicar(e: FormEvent) { e.preventDefault(); setFiltro({ ...borrador }); }

  return <>
    <section className="analytics-hero analytics-hero-compact"><div><span className="analytics-eyebrow">Plan frente a realidad</span><h2>¿Se produjo lo que el plan propuso?</h2>
      <p>Compara cada plan con las tandas registradas en Operación diaria y con lo vendido ese día. La merma cuenta los lotes que ingresaron ese día y luego se dieron de baja.</p></div>
      <Link href="/operaciones" className="hero-link">Registrar tandas ↗</Link></section>
    <section className="card"><form className="report-filters" onSubmit={aplicar}>
      <label>Desde<input type="date" required value={borrador.desde} onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })} /></label>
      <label>Hasta, inclusive<input type="date" required value={borrador.hasta} onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })} /></label>
      <button className="button-primary" disabled={cargando}>Consultar</button>
    </form></section>
    {error && <EstadoPanel tono="alerta" titulo="Revisa la consulta" descripcion={error} />}
    {datos && <>
      <div className="report-kpis">
        <div><span>Cumplimiento del plan</span><strong>{pct(datos.cumplimiento_pct)}</strong></div>
        <div><span>Planificado / producido</span><strong>{datos.planificado} / {datos.producido} u.</strong></div>
        <div><span>Vendido en esos días</span><strong>{datos.vendido} u.</strong></div>
        <div><span>Merma de lo ingresado</span><strong>{datos.merma_de_lo_ingresado} u.</strong></div>
      </div>
      <section className="card section-space"><h2>Por día</h2>
        <TablaDatos filas={datos.serie_diaria} idFila={(d) => d.fecha} cargando={cargando} vacioTitulo="Sin planes en el período" vacioDescripcion="Genera un plan en Automatización para comparar." columnas={[
          { clave: "fecha", encabezado: "Fecha", celda: (d) => d.fecha },
          { clave: "plan", encabezado: "Planificado", numerica: true, celda: (d) => `${d.planificado} u.` },
          { clave: "prod", encabezado: "Producido", numerica: true, celda: (d) => `${d.producido} u.` },
          { clave: "cumple", encabezado: "Cumplimiento", numerica: true, celda: (d) => pct(d.cumplimiento_pct) },
          { clave: "vend", encabezado: "Vendido", numerica: true, celda: (d) => `${d.vendido} u.` },
          { clave: "merma", encabezado: "Merma", numerica: true, celda: (d) => `${d.merma_de_lo_ingresado} u.` },
        ]} />
      </section>
      <section className="card section-space"><h2>Planes</h2>
        <TablaDatos filas={datos.detalle_planes} idFila={(p) => p.plan_id} columnas={[
          { clave: "plan", encabezado: "Plan", celda: (p) => <Link href={`/planificacion?plan_id=${p.plan_id}`}>#{p.plan_id}</Link> },
          { clave: "fecha", encabezado: "Fecha", celda: (p) => p.fecha },
          { clave: "cumple", encabezado: "Cumplimiento", numerica: true, celda: (p) => `${p.producido} de ${p.planificado} u. · ${pct(p.cumplimiento_pct)}` },
          { clave: "det", encabezado: "Productos", celda: (p) => <button className="button-secondary" onClick={() => setPlan(p)}>Ver productos</button> },
        ]} />
      </section>
    </>}
    {plan && <PanelDetalle titulo={`Plan #${plan.plan_id} · ${plan.fecha}`} onCerrar={() => setPlan(null)}>
      <TablaDatos filas={plan.lineas} idFila={(l) => l.producto_id} columnas={[
        { clave: "p", encabezado: "Producto", celda: (l) => l.producto ?? `#${l.producto_id}` },
        { clave: "plan", encabezado: "Planificado", numerica: true, celda: (l) => l.planificado === null ? "Sin cálculo" : `${l.planificado} u.` },
        { clave: "prod", encabezado: "Producido", numerica: true, celda: (l) => `${l.producido} u.` },
        { clave: "pend", encabezado: "Pendiente", numerica: true, celda: (l) => l.pendiente === null ? "—" : `${l.pendiente} u.` },
        { clave: "c", encabezado: "Cumplimiento", numerica: true, celda: (l) => pct(l.cumplimiento_pct) },
      ]} />
    </PanelDetalle>}
  </>;
}
