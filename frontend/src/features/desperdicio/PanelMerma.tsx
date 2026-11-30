"use client";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { GraficoBarras } from "@/components/charts/GraficosOperacion";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { Campo } from "@/components/forms/Campo";
import { consultarDisponibilidad } from "@/services/inventario";
import { listarMermas, registrarMerma, resumenMerma, revisarVencidos } from "@/services/desperdicio";
import type { DisponibilidadItem } from "@/types/inventario";
import { etiquetasCausa, type CausaMerma, type RegistroMerma, type ResultadoBajaVencidos, type ResumenMerma } from "@/types/desperdicio";

const soles = (v: string | null) => v === null ? "Sin precio" : `S/ ${Number(v).toLocaleString("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const nuevaClave = () => `merma-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

/** Merma real del período: lo que salió del stock sin venderse, por vencimiento o por daño. */
export function PanelMerma({ token, esAdmin }: { token: string; esAdmin: boolean }) {
  const [filtro, setFiltro] = useState<{ desde?: string; hasta?: string }>({});
  const [borrador, setBorrador] = useState({ desde: "", hasta: "" });
  const [resumen, setResumen] = useState<ResumenMerma | null>(null);
  const [fechaOperativa, setFechaOperativa] = useState("");
  const [registros, setRegistros] = useState<RegistroMerma[]>([]);
  const [error, setError] = useState(""), [cargando, setCargando] = useState(true), [revision, setRevision] = useState(0);
  const [ocupado, setOcupado] = useState(false), [baja, setBaja] = useState<ResultadoBajaVencidos | null>(null);

  useEffect(() => {
    const c = new AbortController(); setCargando(true); setError("");
    Promise.all([resumenMerma(token, filtro.desde, filtro.hasta, c.signal), listarMermas(token, filtro.desde, filtro.hasta, c.signal)])
      .then(([r, l]) => {
        if (c.signal.aborted) return;
        setResumen(r.datos); setRegistros(l.datos);
        setFechaOperativa(String(r.metadatos?.fecha_operativa ?? ""));
        setBorrador({ desde: r.datos.periodo.desde, hasta: r.datos.periodo.hasta });
      })
      .catch((e: unknown) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar la merma."); })
      .finally(() => { if (!c.signal.aborted) setCargando(false); });
    return () => c.abort();
  }, [token, filtro, revision]);

  async function darDeBaja() {
    setOcupado(true); setBaja(null);
    try { setBaja(await revisarVencidos(token)); setRevision((v) => v + 1); }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo revisar los lotes vencidos."); }
    finally { setOcupado(false); }
  }

  function aplicar(e: FormEvent) {
    e.preventDefault();
    if (borrador.desde > borrador.hasta) { setError("La fecha inicial debe ser anterior o igual a la final."); return; }
    setFiltro({ desde: borrador.desde, hasta: borrador.hasta });
  }

  return <>
    <section className="analytics-hero analytics-hero-compact"><div><span className="analytics-eyebrow">Desperdicio real</span><h2>Lo que no se vendió también se mide.</h2>
      <p>Cada lote que pasa su límite de venta se da de baja solo como merma (Beat revisa cada diez minutos). Las bajas por daño o calidad se registran a mano. Todo queda como movimiento auditable del inventario.</p></div></section>

    <section className="card">
      <form className="report-filters" onSubmit={aplicar}>
        <label>Desde<input type="date" required value={borrador.desde} onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })} /></label>
        <label>Hasta, inclusive<input type="date" required value={borrador.hasta} onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })} /></label>
        <button type="submit" className="button-primary" disabled={cargando}>Consultar</button>
        {esAdmin && <button type="button" className="button-secondary" disabled={ocupado} onClick={() => void darDeBaja()}>{ocupado ? "Revisando lotes…" : "Dar de baja lotes vencidos ahora"}</button>}
      </form>
      {fechaOperativa && <p className="helper-text">Fecha operativa: {fechaOperativa}. Un lote es merma desde el día siguiente a su fecha límite de venta.</p>}
      {baja && <p className="inline-success" role="status">{baja.lotes_dados_de_baja
        ? `Se dieron de baja ${baja.lotes_dados_de_baja} lote(s): ${baja.unidades_producto} unidad(es) de producto (${soles(baja.valor_estimado)}) y ${baja.cantidad_ingredientes} de insumos.`
        : "No había lotes vencidos con saldo. Nada cambió."}{baja.lotes_omitidos_por_reserva.length ? ` ${baja.lotes_omitidos_por_reserva.length} lote(s) con compras en curso quedaron para la siguiente revisión.` : ""}</p>}
    </section>

    {error && <EstadoPanel tono="alerta" titulo="Revisa la consulta" descripcion={error} />}
    {cargando && <p role="status">Consultando merma…</p>}
    {resumen && <>
      <div className="report-kpis">
        <div><span>Unidades de producto perdidas</span><strong>{resumen.unidades_producto}</strong></div>
        <div><span>Valor a precio de venta</span><strong>{soles(resumen.valor_estimado)}</strong></div>
        <div><span>Tasa de merma</span><strong>{resumen.tasa_merma_pct === null ? "Sin dato" : `${resumen.tasa_merma_pct.toLocaleString("es-PE")} %`}</strong></div>
        <div><span>Unidades vendidas en el período</span><strong>{resumen.unidades_vendidas}</strong></div>
      </div>
      <p className="helper-text">Tasa de merma = unidades dadas de baja ÷ (unidades vendidas + dadas de baja). Las ventas cuentan tickets confirmados de caja y tienda.</p>
      <div className="report-charts">
        <section className="card"><GraficoBarras titulo="Productos con más merma" descripcion="Primeros 8 por unidades" filas={resumen.por_producto.slice(0, 8).map((p) => ({ etiqueta: p.producto ?? `#${p.producto_id}`, cantidad: p.unidades }))} /></section>
        <section className="card"><GraficoBarras titulo="Merma por causa" descripcion="Unidades de producto" tono="pedidos" filas={resumen.por_causa.map((c) => ({ etiqueta: etiquetasCausa[c.causa], cantidad: c.unidades }))} /></section>
      </div>
    </>}

    {esAdmin && <FormularioMerma token={token} fecha={fechaOperativa} alRegistrar={() => setRevision((v) => v + 1)} />}

    <section className="card section-space"><h2>Registros de merma</h2>
      <TablaDatos filas={registros} idFila={(r) => r.id} cargando={cargando} vacioTitulo="Sin merma en este período" vacioDescripcion="Cuando un lote venza o se registre una baja, aparecerá aquí con su movimiento de inventario." columnas={[
        { clave: "fecha", encabezado: "Fecha", celda: (r) => r.fecha },
        { clave: "item", encabezado: "Producto o insumo", celda: (r) => <strong>{r.item ?? `#${r.item_id}`}</strong> },
        { clave: "lote", encabezado: "Lote", celda: (r) => `#${r.lote_id}` },
        { clave: "cantidad", encabezado: "Cantidad", numerica: true, celda: (r) => String(r.cantidad) },
        { clave: "valor", encabezado: "Valor estimado", numerica: true, celda: (r) => r.tipo_item === "PRODUCTO" ? soles(r.valor_estimado) : "—" },
        { clave: "causa", encabezado: "Causa", celda: (r) => <span className={`badge badge-${r.origen === "AUTOMATICA" ? "info" : "neutral"}`}>{etiquetasCausa[r.causa]} · {r.origen === "AUTOMATICA" ? "automática" : "manual"}</span> },
        { clave: "motivo", encabezado: "Motivo", celda: (r) => r.motivo },
      ]} />
    </section>
  </>;
}

function FormularioMerma({ token, fecha, alRegistrar }: { token: string; fecha: string; alRegistrar: () => void }) {
  const [tipo, setTipo] = useState<"PRODUCTO" | "INGREDIENTE">("PRODUCTO");
  const [items, setItems] = useState<DisponibilidadItem[]>([]);
  const [loteId, setLoteId] = useState(""), [cantidad, setCantidad] = useState(""), [causa, setCausa] = useState<CausaMerma>("DANO"), [motivo, setMotivo] = useState("");
  const [clave, setClave] = useState(nuevaClave), [ocupado, setOcupado] = useState(false), [error, setError] = useState(""), [hecho, setHecho] = useState("");

  useEffect(() => {
    if (!fecha) return;
    const c = new AbortController();
    consultarDisponibilidad(token, fecha, tipo === "PRODUCTO" ? "producto" : "ingrediente", c.signal)
      .then((v) => { if (!c.signal.aborted) { setItems(v); setLoteId(""); } })
      .catch((e: unknown) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo leer el inventario."); });
    return () => c.abort();
  }, [token, fecha, tipo]);

  const lotes = useMemo(() => items.flatMap((i) => i.lotes.filter((l) => Number(l.saldo) > 0)
    .map((l) => ({ id: l.lote_id, texto: `${i.nombre} · lote ${l.codigo_lote} · saldo ${l.saldo} ${i.unidad}${l.estado === "MERMA" || l.estado === "VENCIDO" ? " · vencido" : ""}` }))), [items]);

  async function enviar(e: FormEvent) {
    e.preventDefault(); setOcupado(true); setError(""); setHecho("");
    try {
      const r = await registrarMerma(token, { clave_idempotencia: clave, tipo_item: tipo, lote_id: Number(loteId), cantidad, causa, motivo });
      setHecho(`Merma #${r.id} registrada: ${r.cantidad} de ${r.item ?? "lote #" + r.lote_id}.`);
      setClave(nuevaClave()); setCantidad(""); setMotivo(""); setLoteId(""); alRegistrar();
    } catch (err) { setError(err instanceof Error ? err.message : "No se pudo registrar la merma."); }
    finally { setOcupado(false); }
  }

  return <section className="card section-space"><h2>Registrar una baja manual</h2>
    <p>Para producto dañado, con problema de calidad u otra causa. Descuenta el saldo del lote con un movimiento MERMA; repetir el envío no lo duplica.</p>
    <form className="form-grid" onSubmit={enviar}>
      <Campo etiqueta="Tipo" htmlFor="merma-tipo"><select id="merma-tipo" value={tipo} onChange={(e) => setTipo(e.target.value as "PRODUCTO" | "INGREDIENTE")}><option value="PRODUCTO">Producto terminado</option><option value="INGREDIENTE">Insumo</option></select></Campo>
      <Campo etiqueta="Lote" htmlFor="merma-lote" ancho="completo"><select id="merma-lote" required value={loteId} onChange={(e) => setLoteId(e.target.value)}><option value="">Elige un lote con saldo</option>{lotes.map((l) => <option key={l.id} value={l.id}>{l.texto}</option>)}</select></Campo>
      <Campo etiqueta="Cantidad" htmlFor="merma-cantidad" ayuda={tipo === "PRODUCTO" ? "Unidades enteras." : "En la unidad base del insumo."}><input id="merma-cantidad" required inputMode="decimal" pattern={tipo === "PRODUCTO" ? "[0-9]+" : "[0-9]+([.][0-9]{1,3})?"} value={cantidad} onChange={(e) => setCantidad(e.target.value)} /></Campo>
      <Campo etiqueta="Causa" htmlFor="merma-causa"><select id="merma-causa" value={causa} onChange={(e) => setCausa(e.target.value as CausaMerma)}>{(Object.keys(etiquetasCausa) as CausaMerma[]).map((c) => <option key={c} value={c}>{etiquetasCausa[c]}</option>)}</select></Campo>
      <Campo etiqueta="Motivo" htmlFor="merma-motivo" ancho="completo"><input id="merma-motivo" required minLength={3} maxLength={280} value={motivo} onChange={(e) => setMotivo(e.target.value)} /></Campo>
      <div className="form-actions"><button className="button-primary" disabled={ocupado || !loteId}>{ocupado ? "Registrando…" : "Registrar merma"}</button></div>
    </form>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {hecho && <p className="inline-success" role="status">{hecho}</p>}
  </section>;
}
