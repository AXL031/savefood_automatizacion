"use client";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { TablaDatos } from "@/components/tables/TablaDatos";
import { Campo } from "@/components/forms/Campo";
import { conciliarEnvio, guardarConfiguracionAvisos, listarEnviosExternos, probarCanal, verConfiguracionAvisos, type ConfiguracionAvisos, type EnvioExterno } from "@/services/notificacionesExternas";

const etiquetaEstado: Record<EnvioExterno["estado"], [string, string]> = {
  PENDIENTE: ["Pendiente", "neutral"], ENVIANDO: ["Enviando", "info"], ENVIADA: ["Enviada", "ok"],
  FALLIDA: ["Fallida", "alerta"], PENDIENTE_VERIFICACION: ["Por verificar", "prioridad"],
};

/** Reenvío de avisos críticos al administrador por Telegram o correo, con su historial de envíos. */
export function AvisosExternos({ token }: { token: string }) {
  const [config, setConfig] = useState<ConfiguracionAvisos | null>(null), [envios, setEnvios] = useState<EnvioExterno[]>([]);
  const [borrador, setBorrador] = useState({ telegram_habilitado: false, telegram_chat_id: "", correo_habilitado: false, correo_destino: "", tipos: [] as string[] });
  const [ocupado, setOcupado] = useState(false), [error, setError] = useState(""), [mensaje, setMensaje] = useState("");

  const cargar = useCallback(async (signal?: AbortSignal) => {
    const [c, e] = await Promise.all([verConfiguracionAvisos(token, signal), listarEnviosExternos(token, signal)]);
    setConfig(c); setEnvios(e);
    setBorrador({ telegram_habilitado: c.telegram_habilitado, telegram_chat_id: c.telegram_chat_id ?? "", correo_habilitado: c.correo_habilitado, correo_destino: c.correo_destino ?? "", tipos: c.tipos });
  }, [token]);
  useEffect(() => { const c = new AbortController(); cargar(c.signal).catch((e) => { if (!c.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo leer."); }); return () => c.abort(); }, [cargar]);

  async function accion(f: () => Promise<string>) {
    setOcupado(true); setError(""); setMensaje("");
    try { setMensaje(await f()); await cargar(); } catch (e) { setError(e instanceof Error ? e.message : "No se pudo completar."); } finally { setOcupado(false); }
  }
  function guardar(e: FormEvent) {
    e.preventDefault();
    void accion(async () => { await guardarConfiguracionAvisos(token, { ...borrador, telegram_chat_id: borrador.telegram_chat_id || null, correo_destino: borrador.correo_destino || null }); return "Configuración guardada. Solo se reenviarán los avisos que lleguen desde ahora."; });
  }

  if (!config) return error ? <p className="inline-error" role="alert">{error}</p> : null;
  return <section className="card section-space" aria-labelledby="titulo-avisos-externos">
    <h2 id="titulo-avisos-externos">Avisos fuera de FoodSave</h2>
    <p>Reenvía al administrador los avisos críticos de esta bandeja. Beat revisa cada 30 segundos; un envío sin confirmación queda «por verificar» y no se repite solo.</p>
    <form className="form-grid" onSubmit={guardar}>
      <label className="review-checkbox"><input type="checkbox" checked={borrador.telegram_habilitado} onChange={(e) => setBorrador({ ...borrador, telegram_habilitado: e.target.checked })} />Enviar por Telegram (usa el bot ya configurado en Proveedores)</label>
      <Campo etiqueta="Chat del administrador" htmlFor="aviso-chat" ayuda="Identificador numérico del chat privado o grupo."><input id="aviso-chat" inputMode="numeric" value={borrador.telegram_chat_id} onChange={(e) => setBorrador({ ...borrador, telegram_chat_id: e.target.value })} /></Campo>
      <label className="review-checkbox"><input type="checkbox" checked={borrador.correo_habilitado} disabled={!config.smtp_configurado} onChange={(e) => setBorrador({ ...borrador, correo_habilitado: e.target.checked })} />Enviar por correo{config.smtp_configurado ? "" : " (configura SMTP_HOST en el servidor)"}</label>
      <Campo etiqueta="Correo del administrador" htmlFor="aviso-correo"><input id="aviso-correo" type="email" value={borrador.correo_destino} onChange={(e) => setBorrador({ ...borrador, correo_destino: e.target.value })} /></Campo>
      <fieldset className="field field-full"><legend>Avisos que se reenvían</legend>
        {Object.entries(config.tipos_disponibles).map(([clave, texto]) => <label key={clave} className="review-checkbox"><input type="checkbox" checked={borrador.tipos.includes(clave)} onChange={(e) => setBorrador({ ...borrador, tipos: e.target.checked ? [...borrador.tipos, clave] : borrador.tipos.filter((t) => t !== clave) })} />{texto}</label>)}
      </fieldset>
      <div className="form-actions">
        <button className="button-primary" disabled={ocupado}>Guardar</button>
        <button type="button" className="button-secondary" disabled={ocupado || !config.telegram_chat_id} onClick={() => void accion(async () => { const r = await probarCanal(token, "TELEGRAM"); return r.estado === "ENVIADA" ? `Mensaje de prueba enviado (Telegram #${r.message_id}).` : `Telegram: ${r.detalle ?? r.estado}`; })}>Probar Telegram</button>
        {config.smtp_configurado && <button type="button" className="button-secondary" disabled={ocupado || !config.correo_destino} onClick={() => void accion(async () => { const r = await probarCanal(token, "CORREO"); return r.estado === "ENVIADA" ? "Correo de prueba enviado." : `Correo: ${r.detalle ?? r.estado}`; })}>Probar correo</button>}
      </div>
    </form>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {mensaje && <p className="inline-success" role="status">{mensaje}</p>}
    <TablaDatos filas={envios} idFila={(e) => e.id} vacioTitulo="Sin envíos todavía" vacioDescripcion="Los avisos críticos reenviados aparecerán aquí con su estado." columnas={[
      { clave: "aviso", encabezado: "Aviso", celda: (e) => <><strong>{e.titulo}</strong><br /><small>#{e.aviso_id}</small></> },
      { clave: "canal", encabezado: "Canal", celda: (e) => `${e.canal === "TELEGRAM" ? "Telegram" : "Correo"} · ${e.destino}` },
      { clave: "estado", encabezado: "Estado", celda: (e) => <span className={`badge badge-${etiquetaEstado[e.estado][1]}`}>{etiquetaEstado[e.estado][0]}</span> },
      { clave: "intentos", encabezado: "Intentos", numerica: true, celda: (e) => e.intentos },
      { clave: "detalle", encabezado: "Detalle", celda: (e) => e.ultimo_error ?? (e.message_id ? `Mensaje #${e.message_id}` : "—") },
      { clave: "accion", encabezado: "Conciliar", celda: (e) => e.estado === "PENDIENTE_VERIFICACION" ? <span className="action-row">
        <button className="button-secondary" disabled={ocupado} onClick={() => void accion(async () => { await conciliarEnvio(token, e.id, true); return "Envío marcado como recibido."; })}>Llegó</button>
        <button className="button-secondary" disabled={ocupado} onClick={() => void accion(async () => { await conciliarEnvio(token, e.id, false); return "Se reenviará en el próximo ciclo."; })}>No llegó: reenviar</button></span> : "—" },
    ]} />
  </section>;
}
