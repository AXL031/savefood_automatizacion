"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { PanelDetalle } from "@/components/ui/PanelDetalle";
import { ProtectedShell, type ContextoSesion } from "@/components/layout/ProtectedShell";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { TablaDatos, type Columna } from "@/components/tables/TablaDatos";
import { CampoFecha } from "@/components/forms/CampoFecha";
import { CampoSelect } from "@/components/forms/CampoSelect";
import { CampoTexto } from "@/components/forms/CampoTexto";
import { BotonEnviar } from "@/components/forms/BotonEnviar";
import { corregirVenta, listarProductos, listarRevisiones, listarPaginaVentas } from "@/services/catalogo";
import type { Producto, RevisionVenta, VentaDiaria } from "@/types/catalogo";
import { formatearFechaHora } from "@/utils/fechas";

import { CajaPresencial } from "@/features/ventas/CajaPresencial";

type Correccion = { venta: VentaDiaria; unidades: string; motivo: string };

function PanelRevisiones({ token, venta }: { token: string; venta: VentaDiaria }) {
  const [revisiones, setRevisiones] = useState<RevisionVenta[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const control = new AbortController();
    listarRevisiones(token, venta.id, control.signal)
      .then(setRevisiones)
      .catch((fallo: unknown) => {
        if (control.signal.aborted) return;
        setError(fallo instanceof Error ? fallo.message : "No se pudo leer el historial.");
      });
    return () => control.abort();
  }, [token, venta.id]);

  if (error) return <p className="error-text">{error}</p>;
  if (!revisiones) return <p className="helper-text">Cargando historial…</p>;

  return (
    <ul className="timeline">
      {revisiones.map((revision) => (
        <li key={revision.id}>
          <div>
            <strong>Revisión {revision.numero_revision}: {revision.unidades_vendidas === null ? "Sin observación" : `${revision.unidades_vendidas} unidades`}</strong>
            <span className="badge badge-neutral">{revision.origen_cambio}</span>
          </div>
          <small>{revision.motivo} · {formatearFechaHora(revision.creado_en)}</small>
        </li>
      ))}
    </ul>
  );
}

function Historico({ contexto }: { contexto: ContextoSesion }) {
  const { token, perfil, negocio } = contexto;
  const administrador = perfil.rol === "ADMINISTRADOR";

  const [productos, setProductos] = useState<Producto[]>([]);
  const [ventas, setVentas] = useState<VentaDiaria[]>([]);
  const [productoId, setProductoId] = useState("");
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [correccion, setCorreccion] = useState<Correccion | null>(null);
  const [detalle, setDetalle] = useState<VentaDiaria | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [pagina, setPagina] = useState(1);
  const [tamano, setTamano] = useState(10);
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const control = new AbortController();
    listarProductos(token, {}, control.signal).then(setProductos).catch(() => undefined);
    return () => control.abort();
  }, [token]);

  const cargar = useCallback(
    (signal?: AbortSignal) => {
      setCargando(true);
      setError("");
      listarPaginaVentas(
        token,
        {
          productoId: productoId ? Number(productoId) : undefined,
          desde: desde || undefined,
          hasta: hasta || undefined,
          limite: tamano,
          desplazamiento: (pagina - 1) * tamano,
        },
        signal,
      )
        .then((resultado) => { if (!signal?.aborted) { setVentas(resultado.filas); setTotal(resultado.total); } })
        .catch((fallo: unknown) => {
          if (signal?.aborted) return;
          setError(fallo instanceof Error ? fallo.message : "No se pudieron cargar las ventas.");
        })
        .finally(() => {
          if (!signal?.aborted) setCargando(false);
        });
    },
    [token, productoId, desde, hasta, pagina, tamano],
  );

  useEffect(() => {
    const control = new AbortController();
    cargar(control.signal);
    return () => control.abort();
  }, [cargar]);

  async function guardarCorreccion(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (!correccion) return;
    const unidades = Number(correccion.unidades);
    if (!Number.isInteger(unidades) || unidades < 0) {
      setError("Las unidades deben ser un entero no negativo.");
      return;
    }
    if (correccion.motivo.trim().length < 3) {
      setError("El motivo es obligatorio y queda registrado en la revisión.");
      return;
    }
    setGuardando(true);
    setError("");
    try {
      const resultado = await corregirVenta(token, correccion.venta.id, unidades, correccion.motivo.trim());
      const tareas = resultado.reevaluaciones?.length ?? 0;
      setMensaje(
        `Venta revisada: ${correccion.venta.producto}, ${correccion.venta.fecha_local}. El historial se conserva. ` +
          (tareas ? `${tareas === 1 ? "Se reservó" : "Se reservaron"} ${tareas} ${tareas === 1 ? "tarea de evaluación" : "tareas de evaluación"}; puedes seguir su estado en Automatización.` : "No hay pronósticos de esa fecha que requieran reevaluación."),
      );
      setCorreccion(null);
      cargar();
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se pudo guardar la corrección.");
    } finally {
      setGuardando(false);
    }
  }

  const columnas: Columna<VentaDiaria>[] = [
    { clave: "fecha", encabezado: "Fecha", celda: (fila) => <span className="mono-corto">{fila.fecha_local}</span> },
    { clave: "producto", encabezado: "Producto", celda: (fila) => fila.producto },
    { clave: "unidades", encabezado: "Unidades", numerica: true, celda: (fila) => <strong>{fila.unidades_vendidas}</strong> },
    { clave: "revision", encabezado: "Revisión", numerica: true, celda: (fila) => fila.revision_actual },
    {
      clave: "acciones",
      encabezado: "Historial",
      celda: (fila) => (
        <button
          type="button"
          className="button-link"
          onClick={() => setDetalle(detalle?.id === fila.id ? null : fila)}
        >
          {detalle?.id === fila.id ? "Ocultar" : "Ver"}
        </button>
      ),
    },
  ];

  if (administrador) {
    columnas.push({
      clave: "corregir",
      encabezado: "Corregir",
      celda: (fila) => (
        <button
          type="button"
          className="button-link"
          onClick={() => {
            setMensaje("");
            setCorreccion({ venta: fila, unidades: String(fila.unidades_vendidas), motivo: "" });
          }}
        >
          Corregir
        </button>
      ),
    });
  }

  return (
    <>
      <section className="card main-card">
        <div className="section-heading">
          <div>
            <h2>Ventas diarias</h2>
            <p>
              Unidades agregadas por producto y día en {negocio.nombre}. Una fecha sin fila es
              <strong> desconocida</strong>, no cero; un cero explícito sí es dato.
            </p>
          </div>
        </div>

        <div className="form-grid">
          <CampoSelect
            id="filtro-producto"
            etiqueta="Producto"
            valor={productoId}
            onCambio={(valor) => { setProductoId(valor); setPagina(1); }}
            opciones={[
              { valor: "", texto: "Todos" },
              ...productos.map((fila) => ({ valor: String(fila.id), texto: fila.nombre })),
            ]}
          />
          <CampoFecha id="filtro-desde" etiqueta="Desde" valor={desde} onCambio={(valor) => { setDesde(valor); setPagina(1); }} max={hasta || undefined} />
          <CampoFecha id="filtro-hasta" etiqueta="Hasta" valor={hasta} onCambio={(valor) => { setHasta(valor); setPagina(1); }} min={desde || undefined} />
        </div>

        {mensaje ? <p className="inline-success">{mensaje}</p> : null}
        {error ? <EstadoPanel tono="alerta" titulo="Revisa la operación" descripcion={error} /> : null}

        <TablaDatos
          columnas={columnas}
          filas={ventas}
          idFila={(fila) => fila.id}
          cargando={cargando}
          vacioTitulo="No hay ventas para este filtro"
          vacioDescripcion="Completa la primera carga o amplía el rango de fechas."
          paginacion={{ pagina, tamano, total, cargando, onCambio: (p, t) => { setPagina(p); setTamano(t); } }}
        />
      </section>

      {detalle ? (
        <PanelDetalle titulo={`Historial de ${detalle.producto}`} onCerrar={() => setDetalle(null)}><section className="card">
          <div className="section-heading">
            <div>
              <h2>Historial de {detalle.producto}</h2>
              <p>{detalle.fecha_local}. Una corrección no borra el valor anterior.</p>
            </div>
          </div>
          <PanelRevisiones token={token} venta={detalle} />
        </section></PanelDetalle>
      ) : null}

      {correccion ? (
        <PanelDetalle titulo="Corregir venta" onCerrar={() => setCorreccion(null)} ocupado={guardando}><section className="card">
          <div className="section-heading">
            <div>
              <h2>Corregir venta</h2>
              <p>
                {correccion.venta.producto} · {correccion.venta.fecha_local}. Se crea una revisión nueva y
                se conserva la anterior.
              </p>
            </div>
          </div>
          {error && <EstadoPanel tono="alerta" titulo="Revisa la corrección" descripcion={error} />}
          <form onSubmit={guardarCorreccion} className="form-grid">
            <CampoTexto
              id="correccion-unidades"
              etiqueta="Unidades vendidas"
              valor={correccion.unidades}
              onCambio={(valor) => setCorreccion({ ...correccion, unidades: valor })}
              ayuda="Unidades completas; escribe 0 solo si sabes que no hubo ventas."
            />
            <CampoTexto
              id="correccion-motivo"
              etiqueta="Motivo"
              valor={correccion.motivo}
              onCambio={(valor) => setCorreccion({ ...correccion, motivo: valor })}
              ayuda="Queda registrado en la revisión."
              ancho="completo"
            />
            <div className="form-actions">
              <BotonEnviar enviando={guardando} textoEnviando="Guardando…">Guardar corrección</BotonEnviar>
              <button type="button" className="button-secondary" disabled={guardando} onClick={() => setCorreccion(null)}>
                Cancelar
              </button>
            </div>
          </form>
        </section></PanelDetalle>
      ) : null}
    </>
  );
}

function Contenido({ contexto }: { contexto: ContextoSesion }) {
  const [vista, setVista] = useState<"caja" | "historico">("caja");
  return <><nav className="form-actions section-space" aria-label="Vistas de ventas"><button type="button" className={vista === "caja" ? "button-primary" : "button-secondary"} aria-pressed={vista === "caja"} onClick={() => setVista("caja")}>Caja y compras de tienda</button><button type="button" className={vista === "historico" ? "button-primary" : "button-secondary"} aria-pressed={vista === "historico"} onClick={() => setVista("historico")}>Histórico importado</button></nav>{vista === "caja" ? <CajaPresencial contexto={contexto} /> : <Historico contexto={contexto} />}</>;
}

export default function PaginaVentas() {
  return (
    <ProtectedShell
      titulo="Ventas"
      descripcion="Registra ventas presenciales y consulta compras de tienda, detalle e historial."
    >
      {(contexto) => <Contenido contexto={contexto} />}
    </ProtectedShell>
  );
}
