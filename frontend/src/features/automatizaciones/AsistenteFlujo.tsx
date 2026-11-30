"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { PasosAsistente } from "@/components/ui/PasosAsistente";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { listarProductos } from "@/services/catalogo";
import { listarModelos } from "@/services/pronosticos";
import { obtenerEstadoInicial } from "@/services/inicializacion";
import { leerConfiguracionFlujo, guardarConfiguracionFlujo, comprobarFlujo, programarFlujo } from "@/services/flujo";
import type { ConfiguracionFlujo, DiagnosticoFlujo } from "@/types/flujo";
import type { Producto } from "@/types/catalogo";
import type { Modelo } from "@/types/pronostico";
import { formatearEscenario } from "@/utils/fechas";
const pasos = [{ titulo: "Productos", detalle: "Modelo y catálogo" }, { titulo: "Horario", detalle: "Cuándo y qué día" }, { titulo: "Preparación", detalle: "Recetas, stock y ofertas" }, { titulo: "Envío", detalle: "Revisión o automático" }, { titulo: "Resumen", detalle: "Guardar y programar" }];
export function horarioNegocio(fecha: Date, zona: string) {
  const partes = new Intl.DateTimeFormat("en-CA", { timeZone: zona, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(fecha);
  const parte = (tipo: string) => partes.find((p) => p.type === tipo)?.value;
  return `${parte("year")}-${parte("month")}-${parte("day")}T${parte("hour")}:${parte("minute")}`;
}
function avanzarDias(valor: string, dias: number) {
  if (!valor) return "";
  const fecha = new Date(`${valor.slice(0, 10)}T12:00:00Z`);
  fecha.setUTCDate(fecha.getUTCDate() + dias);
  return fecha.toISOString().slice(0, 10) + valor.slice(10);
}
function AvisosCompras({ diagnostico, configurar }: { diagnostico: DiagnosticoFlujo | null; configurar: (enlace: string) => Promise<void> }) {
  const avisos = diagnostico?.avisos ?? [];
  if (!avisos.length) return null;
  return <section className="section-space" aria-label="Avisos de compras">
    <h4>Proveedores pendientes · puedes continuar con el plan</h4>
    <p>El plan y los faltantes se calcularán. Para preparar y enviar pedidos, configura los insumos y destinos indicados.</p>
    <p>Una oferta indica qué insumo suministra un proveedor y en qué presentación. Un mismo proveedor puede tener ofertas para varios insumos.</p>
    <details><summary>Ver {avisos.length} aviso(s) y recomendaciones</summary><ul className="flow-requirements">{avisos.map((a, i) => <li key={`${a.codigo}-${i}`}><div><strong>{a.titulo}</strong><p>{a.motivo}</p><p>{a.recomendacion}</p></div><button type="button" className="button-link" onClick={() => void configurar(a.enlace)}>Configurar proveedor →</button></li>)}</ul></details>
  </section>;
}
export function AsistenteFlujo({ token, zona, admin, alProgramar }: { token: string; zona: string; admin: boolean; alProgramar: () => void }) {
  const router = useRouter();
  const [config, setConfig] = useState<ConfiguracionFlujo>({ producto_ids: [], modelo_id: null, fecha_objetivo_demo: "", hora_simulada: "10:00", primera_ejecucion_local: "", dias: 1, prueba_repetible: false, modo_envio_pedidos: "REQUIERE_APROBACION" });
  const [productos, setProductos] = useState<Producto[]>([]), [modelos, setModelos] = useState<Modelo[]>([]);
  const [busqueda, setBusqueda] = useState("");
  const [soloSeleccionados, setSoloSeleccionados] = useState(false);
  const [paso, setPaso] = useState(0), [diagnostico, setDiagnostico] = useState<DiagnosticoFlujo | null>(null);
  const [confirmado, setConfirmado] = useState(false), [ocupado, setOcupado] = useState(false), [cargando, setCargando] = useState(true);
  const [error, setError] = useState(""), [mensaje, setMensaje] = useState(""); const clave = useRef("");
  const contenidoPaso = useRef<HTMLFieldSetElement>(null);
  useEffect(() => { if (!cargando) contenidoPaso.current?.focus({ preventScroll: false }); }, [paso, cargando]);
  useEffect(() => {
    const control = new AbortController(); clave.current = `flujo-${crypto.randomUUID()}`;
    Promise.all([leerConfiguracionFlujo(token, control.signal), listarProductos(token, { soloPronosticables: true }, control.signal), listarModelos(token, control.signal), obtenerEstadoInicial(token, control.signal)])
      .then(([guardada, catalogo, versiones, estado]) => {
        if (control.signal.aborted) return;
        const elegibles = catalogo.map((p) => p.id);
        const seleccion = guardada ? guardada.producto_ids.filter((id) => elegibles.includes(id)) : elegibles;
        const disponibles = versiones.filter((version) => version.estado === "LISTO_DEMO");
        const modeloId = disponibles.find((version) => version.id === guardada?.modelo_id)?.id ?? disponibles[0]?.id ?? null;
        setProductos(catalogo); setModelos(disponibles);
        if (guardada && seleccion.length === guardada.producto_ids.length && modeloId === guardada.modelo_id) {
          setPaso(Math.min(2, Math.max(0, Number(sessionStorage.getItem("foodsave:flujo-paso")) || 0)));
        } else if (guardada) {
          setPaso(0);
          setMensaje("Revisa los productos y el modelo. La configuración guardada incluye opciones que ya no están disponibles.");
        }
        const proxima = horarioNegocio(new Date(Date.now() + 5 * 60_000), zona);
        setConfig((c) => guardada ? { ...guardada, producto_ids: seleccion, modelo_id: modeloId, primera_ejecucion_local: guardada.primera_ejecucion_local > horarioNegocio(new Date(), zona) ? guardada.primera_ejecucion_local : proxima } : { ...c, producto_ids: seleccion, primera_ejecucion_local: proxima, modelo_id: modeloId, fecha_objetivo_demo: estado.fecha_objetivo_demo ?? disponibles[0]?.particion.inicio_prueba ?? proxima.slice(0, 10) });
      }).catch((e: unknown) => { if (!control.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo cargar la configuración."); })
      .finally(() => { if (!control.signal.aborted) setCargando(false); });
    return () => control.abort();
  }, [token, zona]);
  useEffect(() => { if (!cargando) sessionStorage.setItem("foodsave:flujo-paso", String(paso)); }, [paso, cargando]);
  function cambiar(cambio: Partial<ConfiguracionFlujo>) { setConfig((c) => ({ ...c, ...cambio })); if (Object.keys(cambio).some((campo) => campo !== "modo_envio_pedidos")) setDiagnostico(null); setConfirmado(false); setMensaje(""); clave.current = `flujo-${crypto.randomUUID()}`; }
  async function comprobar() {
    setOcupado(true); setError("");
    try { const d = await comprobarFlujo(token, config); setDiagnostico(d); return d; }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo comprobar el flujo."); return null; }
    finally { setOcupado(false); }
  }
  async function continuar() {
    setError("");
    if (paso === 0 && (!config.producto_ids.length || !config.modelo_id)) { setError("Elige productos y un modelo preparado."); return; }
    if (paso === 1 && (!config.primera_ejecucion_local || !config.fecha_objetivo_demo || !config.hora_simulada || config.dias < 1 || config.dias > 31)) { setError("Completa las fechas y el número de días (1 a 31)."); return; }
    if (paso === 1) { await comprobar(); setPaso(2); return; }
    if (paso === 2 && !diagnostico?.listo) { setError("Corrige los requisitos del plan y pulsa Comprobar de nuevo. Los avisos de proveedores permiten continuar."); return; }
    if (paso === 3 && config.modo_envio_pedidos === "AUTOMATICO" && !confirmado) { setError("Confirma el envío automático al chat verificado."); return; }
    setPaso((p) => Math.min(p + 1, 4));
  }
  async function guardar(soloConfig: boolean) {
    setOcupado(true); setError(""); setMensaje("");
    try {
      await guardarConfiguracionFlujo(token, config);
      if (soloConfig) setMensaje("Configuración guardada para continuar después. No se programó ninguna tarea.");
      else { const tareas = await programarFlujo(token, config, clave.current, confirmado); setMensaje(`${tareas.length} tarea(s) programada(s). Puedes seguirlas y gestionarlas abajo.`); alProgramar(); clave.current = `flujo-${crypto.randomUUID()}`; }
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo guardar el flujo."); } finally { setOcupado(false); }
  }
  async function corregir(enlace: string) {
    setOcupado(true); setError("");
    try { if (admin) await guardarConfiguracionFlujo(token, config); router.push(`${enlace}${enlace.includes("?") ? "&" : "?"}volver=automatizaciones`); }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo guardar el punto de partida."); setOcupado(false); }
  }
  const modelo = modelos.find((m) => m.id === config.modelo_id);
  const nombres = config.producto_ids.map((id) => productos.find((p) => p.id === id)?.nombre ?? `#${id}`);
  const visibles = productos.filter((p) => (!soloSeleccionados || config.producto_ids.includes(p.id)) && `${p.nombre} ${p.codigo}`.toLocaleLowerCase().includes(busqueda.trim().toLocaleLowerCase()));
  return <section className="card flow-assistant"><div className="section-heading"><div><h2>Configurar mi automatización</h2><p>Configúrala una vez; FoodSave la ejecuta en el horario elegido.</p></div><Link href="/promociones">Reglas de promociones →</Link></div>
    {cargando ? <p role="status">Recuperando configuración…</p> : <>
      <PasosAsistente pasos={pasos} actual={paso} />
      {error && <p className="inline-error" role="alert">{error}</p>}{mensaje && <p className="inline-success" role="status">{mensaje}</p>}
      <fieldset ref={contenidoPaso} tabIndex={-1} disabled={ocupado || !admin} className="flow-step">
        {paso === 0 && <><h3>Qué productos quieres planificar</h3>
          <p>Elige productos activos con un mapeo de ventas compatible.</p>
          <section className="flow-product-selection" aria-label="Selección de productos">
            <div className="section-heading"><div><strong role="status">{config.producto_ids.length} de {productos.length} seleccionados</strong><p>La selección se conserva entre páginas.</p></div><div className="form-actions"><button type="button" className="button-secondary" onClick={() => cambiar({ producto_ids: productos.map((p) => p.id) })}>Seleccionar todos</button><button type="button" className="button-link" onClick={() => cambiar({ producto_ids: [] })}>Quitar selección</button></div></div>
            <div className="flow-product-filters"><label className="field">Buscar producto<input type="search" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Nombre o código" /></label><label className="filter-label"><input type="checkbox" checked={soloSeleccionados} onChange={(e) => setSoloSeleccionados(e.target.checked)} />Solo seleccionados</label></div>
            <TablaDatos columnas={[
              { clave: "seleccion", encabezado: "Incluir", celda: (p: Producto) => <input type="checkbox" aria-label={`Incluir ${p.nombre}`} checked={config.producto_ids.includes(p.id)} onChange={(e) => cambiar({ producto_ids: e.target.checked ? [...config.producto_ids, p.id] : config.producto_ids.filter((id) => id !== p.id) })} /> },
              { clave: "nombre", encabezado: "Producto", celda: (p: Producto) => <strong>{p.nombre}</strong> },
              { clave: "codigo", encabezado: "Código", celda: (p: Producto) => <span className="mono-corto">{p.codigo}</span> },
            ]} filas={visibles} idFila={(p) => p.id} vacioTitulo="No hay productos en esta vista" vacioDescripcion="Cambia la búsqueda o desactiva Solo seleccionados para ver el catálogo." />
            <p className="helper-text">Seleccionar todos incluye los productos elegibles de todas las páginas.</p>
          </section>
          <label className="field">Modelo de pronóstico<select value={config.modelo_id ?? ""} onChange={(e) => cambiar({ modelo_id: Number(e.target.value) || null })}><option value="">Selecciona un modelo</option>{modelos.map((m) => <option key={m.id} value={m.id}>{m.version_modelo}</option>)}</select></label>{!modelos.length && <p>Prepara el modelo en <Link href="/inicializacion">Datos iniciales</Link>.</p>}</>}
        {paso === 1 && <><h3>Cuándo debe trabajar FoodSave</h3><label className="review-checkbox"><input type="checkbox" checked={Boolean(config.prueba_repetible)} onChange={(e) => cambiar({ prueba_repetible: e.target.checked })} />Prueba repetible: permitir nuevos pedidos para la misma fecha</label><p className="helper-text">Cada programación nueva conserva sus propios pedidos e historial. Repetir la misma solicitud sigue sin duplicarlos. Los pedidos se identificarán como prueba y conservarán el modo de aprobación elegido.</p><div className="form-grid"><label className="field">Primera ejecución · {zona}<input type="datetime-local" value={config.primera_ejecucion_local.slice(0, 16)} onChange={(e) => cambiar({ primera_ejecucion_local: e.target.value })} /></label><label className="field">Repetición<select value={config.dias === 1 ? "una" : "diaria"} onChange={(e) => cambiar({ dias: e.target.value === "una" ? 1 : 2 })}><option value="una">Una sola vez</option><option value="diaria">Cada día, con fecha final</option></select></label>{config.dias > 1 && <label className="field">Número de días<input type="number" min={2} max={31} value={config.dias} onChange={(e) => cambiar({ dias: Number(e.target.value) })} /></label>}<label className="field">Primer día a planificar<input type="date" min={modelo?.particion.inicio_prueba} max={modelo?.particion.fin_prueba} value={config.fecha_objetivo_demo} onChange={(e) => cambiar({ fecha_objetivo_demo: e.target.value })} /></label><label className="field">Hora de planificación<input type="time" value={config.hora_simulada.slice(0, 5)} onChange={(e) => cambiar({ hora_simulada: e.target.value })} /></label></div><p className="helper-text">Cada ejecución avanza un día desde la fecha seleccionada hasta completar {config.dias} ejecución(es). Última ejecución: {formatearEscenario(avanzarDias(config.primera_ejecucion_local, config.dias - 1))} ({zona}). Puedes pausar las tareas pendientes.</p><button type="button" className="button-secondary" onClick={() => cambiar({ primera_ejecucion_local: horarioNegocio(new Date(Date.now() + 60_000), zona), dias: 1 })}>Probar en un minuto</button><p className="helper-text">Prepara una sola ejecución próxima. Revisa los requisitos y confirma la programación en el último paso.</p></>}
        {paso === 2 && <><h3>Qué está listo y qué falta</h3><p>Los requisitos del plan deben estar completos. La cobertura del pronóstico se conocerá al ejecutar; los avisos de proveedores no impiden continuar.</p><button type="button" className="button-secondary" onClick={() => void comprobar()}>Comprobar de nuevo</button>
          {diagnostico?.listo && <p className="inline-success" role="status">Puedes continuar: los datos del plan están completos.</p>}
          <AvisosCompras diagnostico={diagnostico} configurar={corregir} />
          <ul className="flow-requirements">{diagnostico?.requisitos.filter((r) => !r.listo).map((r, i) => <li key={`${r.titulo}-${i}`}><div><strong>{r.titulo}</strong><p>{r.motivo}</p></div><span className="badge badge-advertencia">Pendiente</span><button type="button" className="button-link" onClick={() => void corregir(r.enlace)}>Configurar →</button></li>)}</ul>
          <details><summary>Ver requisitos completos ({diagnostico?.requisitos.filter((r) => r.listo).length ?? 0})</summary><ul className="flow-requirements">{diagnostico?.requisitos.filter((r) => r.listo).map((r, i) => <li key={`${r.titulo}-${i}`}><div><strong>{r.titulo}</strong><p>{r.motivo}</p></div><span className="badge badge-ok">Listo</span></li>)}</ul></details>
        </>}
        {paso === 3 && <><h3>Qué hacer con los pedidos</h3><label className="field">Modo de envío<select value={config.modo_envio_pedidos} onChange={(e) => cambiar({ modo_envio_pedidos: e.target.value as ConfiguracionFlujo["modo_envio_pedidos"] })}><option value="REQUIERE_APROBACION">Revisar y aprobar antes de enviar</option><option value="AUTOMATICO">Enviar automáticamente por Telegram</option></select></label><p>Sin faltantes no se genera un pedido. Si falta proveedor, oferta o destino válido, Compras lo indica y bloquea el envío. {config.prueba_repetible ? "Prueba repetible habilitada: esta ejecución puede generar pedidos aunque ya exista una compra para esa fecha." : "Una fecha con una compra activa conserva la protección de recompra."}</p><AvisosCompras diagnostico={diagnostico} configurar={corregir} />{config.modo_envio_pedidos === "AUTOMATICO" && <label className="review-checkbox"><input type="checkbox" checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />Autorizo el envío de estas {config.dias} ejecución(es) al chat verificado.</label>}</>}
        {paso === 4 && <><h3>Revisa tu programación</h3><dl className="flow-summary"><dt>Productos</dt><dd>{nombres.length} productos seleccionados<details><summary>Ver productos</summary><ul>{nombres.map((nombre, i) => <li key={config.producto_ids[i]}>{nombre}</li>)}</ul></details></dd><dt>Modelo</dt><dd>{modelo?.version_modelo}</dd><dt>Primera ejecución</dt><dd>{formatearEscenario(config.primera_ejecucion_local)} · {zona}</dd><dt>Primer día planificado</dt><dd>{formatearEscenario(config.fecha_objetivo_demo)} a las {config.hora_simulada.slice(0, 5)}</dd><dt>Calendario</dt><dd>{config.dias} día(s), una ejecución por día</dd><dt>Última ejecución</dt><dd>{formatearEscenario(avanzarDias(config.primera_ejecucion_local, config.dias - 1))} · {zona}</dd><dt>Último día planificado</dt><dd>{formatearEscenario(avanzarDias(config.fecha_objetivo_demo, config.dias - 1))}</dd><dt>Modalidad</dt><dd>{config.prueba_repetible ? "Prueba repetible · pedidos independientes para la misma fecha" : "Normal · una compra activa por fecha"}</dd><dt>Pedidos</dt><dd>{config.modo_envio_pedidos === "AUTOMATICO" ? "Envío automático autorizado" : "Esperan tu revisión y aprobación"}</dd></dl><p>Se generarán pronóstico, plan, faltantes, posibles pedidos y evaluación histórica. Promociones se evalúan al ajustar stock, según su regla.</p><button type="button" className="button-primary" onClick={() => void guardar(false)}>{config.prueba_repetible ? "Programar prueba nueva" : "Confirmar y programar"}</button></>}
        {paso === 4 && <AvisosCompras diagnostico={diagnostico} configurar={corregir} />}
      </fieldset>
      <div className="form-actions section-space"><button type="button" className="button-secondary" disabled={ocupado || paso === 0} onClick={() => setPaso((p) => p - 1)}>Anterior</button>{paso < 4 && <button type="button" className="button-primary" disabled={ocupado || !admin} onClick={() => void continuar()}>Continuar</button>}<button type="button" className="button-link" disabled={ocupado || !admin || !config.producto_ids.length} onClick={() => void guardar(true)}>Guardar para después</button></div>
      {!admin && <p>Solo un administrador puede configurar y programar el flujo.</p>}
    </>}
  </section>;
}
