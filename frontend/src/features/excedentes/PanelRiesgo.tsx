"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { PanelDetalle } from "@/components/ui/PanelDetalle";
import { consultarRiesgo, revisarRiesgo } from "@/services/excedentes";
import { etiquetasFuente, type MetaRiesgo, type NivelRiesgo, type RiesgoProducto } from "@/types/excedentes";

const tono: Record<NivelRiesgo, string> = { ALTO: "alerta", MEDIO: "prioridad", BAJO: "ok", DESCONOCIDO: "neutral" };
const nombre: Record<NivelRiesgo, string> = { ALTO: "Alto", MEDIO: "Medio", BAJO: "Bajo", DESCONOCIDO: "Sin datos" };

/** Stock que no alcanzaría a venderse antes de su límite, con la acción preventiva sugerida. */
export function PanelRiesgo({ token, esAdmin }: { token: string; esAdmin: boolean }) {
  const [fecha, setFecha] = useState("");
  const [filas, setFilas] = useState<RiesgoProducto[]>([]), [meta, setMeta] = useState<MetaRiesgo | null>(null);
  const [error, setError] = useState(""), [cargando, setCargando] = useState(true), [revision, setRevision] = useState(0);
  const [detalle, setDetalle] = useState<RiesgoProducto | null>(null), [ocupado, setOcupado] = useState(false), [mensaje, setMensaje] = useState("");

  useEffect(() => {
    const c = new AbortController(); setCargando(true); setError("");
    consultarRiesgo(token, fecha || undefined, c.signal).then((r) => {
      if (c.signal.aborted) return;
      setFilas(r.datos); setMeta(r.metadatos as unknown as MetaRiesgo);
      if (!fecha) setFecha(String(r.metadatos?.fecha ?? ""));
    }).catch((e: unknown) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo calcular el riesgo."); })
      .finally(() => { if (!c.signal.aborted) setCargando(false); });
    return () => c.abort();
  }, [token, fecha, revision]);

  async function avisar() {
    setOcupado(true); setMensaje("");
    try { const r = await revisarRiesgo(token); setMensaje(r.avisos.length ? `${r.avisos.length} aviso(s) nuevo(s) en Notificaciones.` : "No hay riesgos altos nuevos: no se crearon avisos."); setRevision((v) => v + 1); }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo revisar."); }
    finally { setOcupado(false); }
  }

  return <>
    <section className="analytics-hero analytics-hero-compact"><div><span className="analytics-eyebrow">Prevención</span><h2>Detecta el excedente antes de que sea merma.</h2>
      <p>Compara el stock vendible de cada producto con su demanda esperada hasta la fecha límite de venta de cada lote. La demanda sale del pronóstico del día o, si no hay, del promedio de ventas de los últimos 7 días.</p></div>
      <Link href="/promociones" className="hero-link">Promociones sugeridas ↗</Link></section>
    <section className="card">
      <div className="report-filters">
        <label>Fecha evaluada<input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} /></label>
        <button type="button" className="button-secondary" disabled={cargando} onClick={() => setRevision((v) => v + 1)}>Actualizar</button>
        {esAdmin && <button type="button" className="button-primary" disabled={ocupado} onClick={() => void avisar()}>{ocupado ? "Revisando…" : "Avisar riesgos altos ahora"}</button>}
      </div>
      {meta && <p className="helper-text">Riesgo alto: excedente esperado de al menos {meta.criterio_alto.unidades_minimas} unidades y del {meta.criterio_alto.porcentaje_del_stock} % del stock vendible. Beat lo revisa cada diez minutos y avisa una vez por producto y día.</p>}
      {mensaje && <p className="inline-success" role="status">{mensaje}</p>}
    </section>
    {error && <EstadoPanel tono="alerta" titulo="No se pudo calcular" descripcion={error} />}
    {meta && <div className="report-kpis">
      <div><span>Productos con riesgo alto</span><strong>{meta.por_nivel.ALTO}</strong></div>
      <div><span>Riesgo medio</span><strong>{meta.por_nivel.MEDIO}</strong></div>
      <div><span>Excedente esperado</span><strong>{meta.excedente_esperado_total} u.</strong></div>
      <div><span>Stock vendible</span><strong>{meta.stock_vendible_total} u.</strong></div>
    </div>}
    <section className="card section-space"><h2>Productos con stock</h2>
      <TablaDatos filas={filas} idFila={(r) => r.producto_id} cargando={cargando} vacioTitulo="Sin stock vendible" vacioDescripcion="No hay lotes vigentes con saldo en esta fecha." columnas={[
        { clave: "producto", encabezado: "Producto", celda: (r) => <strong>{r.producto}</strong> },
        { clave: "nivel", encabezado: "Riesgo", celda: (r) => <span className={`badge badge-${tono[r.nivel]}`}>{nombre[r.nivel]}</span> },
        { clave: "stock", encabezado: "Stock vendible", numerica: true, celda: (r) => `${r.stock_vendible} u.` },
        { clave: "demanda", encabezado: "Demanda diaria", numerica: true, celda: (r) => r.demanda_diaria === null ? "Sin dato" : `${Number(r.demanda_diaria).toLocaleString("es-PE")} u.` },
        { clave: "excedente", encabezado: "Excedente esperado", numerica: true, celda: (r) => r.excedente_esperado === null ? "—" : `${r.excedente_esperado} u.` },
        { clave: "accion", encabezado: "Acción sugerida", celda: (r) => r.accion_sugerida },
        { clave: "detalle", encabezado: "Lotes", celda: (r) => <button className="button-secondary" onClick={() => setDetalle(r)}>Ver lotes</button> },
      ]} />
    </section>
    {detalle && <PanelDetalle titulo={`Lotes de ${detalle.producto}`} onCerrar={() => setDetalle(null)}>
      <p>Fuente de la demanda: {detalle.fuente_demanda ? etiquetasFuente[detalle.fuente_demanda] : "sin datos"}. La venta se asigna día por día al lote que vence primero.</p>
      <TablaDatos filas={detalle.lotes} idFila={(l) => l.lote_id} columnas={[
        { clave: "lote", encabezado: "Lote", celda: (l) => l.codigo_lote },
        { clave: "saldo", encabezado: "Saldo libre", numerica: true, celda: (l) => `${l.saldo_libre} u.` },
        { clave: "limite", encabezado: "Límite de venta", celda: (l) => `${l.fecha_limite_venta} (${l.dias_para_vender === 0 ? "hoy" : `${l.dias_para_vender} día(s)`})` },
        { clave: "exc", encabezado: "Excedente esperado", numerica: true, celda: (l) => `${l.excedente_esperado} u.` },
      ]} />
    </PanelDetalle>}
  </>;
}
