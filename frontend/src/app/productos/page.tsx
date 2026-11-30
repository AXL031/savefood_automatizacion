"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { BotonEnviar } from "@/components/forms/BotonEnviar";
import { CampoSelect } from "@/components/forms/CampoSelect";
import { CampoTexto } from "@/components/forms/CampoTexto";
import { ProtectedShell, type ContextoSesion } from "@/components/layout/ProtectedShell";
import { EstadoPanel } from "@/components/ui/EstadoPanel";
import { PanelDetalle } from "@/components/ui/PanelDetalle";
import { ValorOpcional } from "@/components/ui/ValorOpcional";
import { TablaDatos, type Columna } from "@/components/tables/TablaDatos";
import { cambiarProducto, crearProducto, listarProductos } from "@/services/catalogo";
import type { Producto } from "@/types/catalogo";

type Edicion = { producto: Producto; nombre: string; activo: boolean };

function Contenido({ contexto }: { contexto: ContextoSesion }) {
  const { token, perfil } = contexto;
  const administrador = perfil.rol === "ADMINISTRADOR";
  const [productos, setProductos] = useState<Producto[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [nuevo, setNuevo] = useState({ codigo: "", nombre: "" });
  const [creando, setCreando] = useState(false);
  const [edicion, setEdicion] = useState<Edicion | null>(null);
  const [guardando, setGuardando] = useState(false);

  const cargar = useCallback(
    (signal?: AbortSignal) => {
      setCargando(true);
      listarProductos(token, {}, signal)
        .then((filas) => {
          setProductos(filas);
          setError("");
        })
        .catch((fallo: unknown) => {
          if (signal?.aborted) return;
          setError(fallo instanceof Error ? fallo.message : "No se pudo cargar el catálogo.");
        })
        .finally(() => {
          if (!signal?.aborted) setCargando(false);
        });
    },
    [token],
  );

  useEffect(() => {
    const control = new AbortController();
    cargar(control.signal);
    return () => control.abort();
  }, [cargar]);

  async function crear(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (!nuevo.codigo.trim() || !nuevo.nombre.trim()) {
      setError("El código y el nombre son obligatorios.");
      return;
    }
    setGuardando(true);
    setError("");
    try {
      const creado = await crearProducto(token, { codigo: nuevo.codigo.trim(), nombre: nuevo.nombre.trim() });
      setMensaje(`Producto ${creado.nombre} registrado. Configura su precio en Ventas y su receta antes de venderlo o producirlo.`);
      setNuevo({ codigo: "", nombre: "" });
      setCreando(false);
      cargar();
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se pudo registrar el producto.");
    } finally {
      setGuardando(false);
    }
  }

  async function guardarEdicion(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (!edicion) return;
    const { producto } = edicion;
    const cambios: { nombre?: string; activo?: boolean } = {};
    if (edicion.nombre.trim() !== producto.nombre) cambios.nombre = edicion.nombre.trim();
    if (edicion.activo !== producto.activo) cambios.activo = edicion.activo;
    if (!Object.keys(cambios).length) {
      setEdicion(null);
      return;
    }
    setGuardando(true);
    setError("");
    try {
      const actualizado = await cambiarProducto(token, producto.id, cambios);
      setMensaje(`Se guardaron los cambios de ${actualizado.nombre}.`);
      setEdicion(null);
      cargar();
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se pudo guardar el cambio.");
    } finally {
      setGuardando(false);
    }
  }

  const columnas: Columna<Producto>[] = [
    { clave: "nombre", encabezado: "Producto", celda: (fila) => <strong>{fila.nombre}</strong> },
    { clave: "codigo", encabezado: "Código interno", celda: (fila) => <span className="mono-corto">{fila.codigo}</span> },
    {
      clave: "sku",
      encabezado: "Código del archivo (SKU)",
      celda: (fila) => <span className="mono-corto"><ValorOpcional valor={fila.sku_externo} textoAusente="Alta manual" /></span>,
    },
    { clave: "origen", encabezado: "Origen", celda: (fila) => <ValorOpcional valor={fila.origen} /> },
    {
      clave: "activo",
      encabezado: "Estado",
      celda: (fila) => <span className={`badge badge-${fila.activo ? "ok" : "alerta"}`}>{fila.activo ? "Activo" : "Inactivo"}</span>,
    },
  ];
  if (administrador) {
    columnas.push({
      clave: "editar",
      encabezado: "Editar",
      celda: (fila) => (
        <button type="button" className="button-link" onClick={() => { setMensaje(""); setError(""); setEdicion({ producto: fila, nombre: fila.nombre, activo: fila.activo }); }}>
          Editar
        </button>
      ),
    });
  }

  const activos = productos.filter((fila) => fila.activo).length;

  return (
    <>
      <section className="card main-card">
        <div className="section-heading">
          <div>
            <h2>Catálogo</h2>
            <p>
              Los productos llegan con la carga inicial o se registran a mano. El SKU identifica cada producto en las
              ventas importadas. Para planificar, el producto requiere un mapeo de ventas compatible.
              Desactivar un producto lo retira de la caja, la planificación y la tienda.
            </p>
          </div>
          {administrador && <button type="button" className="button-primary" onClick={() => { setCreando(true); setError(""); }}>Registrar producto</button>}
        </div>

        {error ? <EstadoPanel tono="alerta" titulo="Revisa la operación" descripcion={error} /> : null}
        {mensaje ? <p className="inline-success" role="status">{mensaje}</p> : null}

        <TablaDatos
          columnas={columnas}
          filas={productos}
          idFila={(fila) => fila.id}
          cargando={cargando}
          vacioTitulo="Todavía no hay catálogo"
          vacioDescripcion="Completa la primera carga para registrar productos y sus SKU."
          pie={
            productos.length
              ? `${productos.length} productos; ${activos} activos. Automatización muestra los productos con mapeo de ventas compatible.`
              : undefined
          }
        />
      </section>

      {administrador && creando ? (
        <PanelDetalle titulo="Registrar producto" ocupado={guardando} onCerrar={() => setCreando(false)}><section className="card main-card section-space">
          {error && <EstadoPanel tono="alerta" titulo="Revisa el producto" descripcion={error} />}
          <form onSubmit={crear}>
            <div className="form-grid">
              <CampoTexto id="nuevo-codigo" etiqueta="Código" valor={nuevo.codigo} onCambio={(v) => setNuevo({ ...nuevo, codigo: v })} ayuda="Único; no se puede cambiar después." requerido />
              <CampoTexto id="nuevo-nombre" etiqueta="Nombre" valor={nuevo.nombre} onCambio={(v) => setNuevo({ ...nuevo, nombre: v })} requerido />
            </div>
            <div className="form-actions">
              <BotonEnviar enviando={guardando} textoEnviando="Registrando…">Registrar producto</BotonEnviar>
            </div>
          </form>
        </section></PanelDetalle>
      ) : null}

      {administrador && edicion ? (
        <PanelDetalle titulo={`Editar ${edicion.producto.nombre}`} onCerrar={() => setEdicion(null)} ocupado={guardando}><section className="card main-card section-space">
          {error && <EstadoPanel tono="alerta" titulo="Revisa el producto" descripcion={error} />}
          <form onSubmit={guardarEdicion}>
            <div className="form-grid">
              <CampoTexto id="editar-nombre" etiqueta="Nombre" valor={edicion.nombre} onCambio={(v) => setEdicion({ ...edicion, nombre: v })} requerido />
              <CampoSelect
                id="editar-estado"
                etiqueta="Estado"
                valor={edicion.activo ? "si" : "no"}
                opciones={[{ valor: "si", texto: "Activo" }, { valor: "no", texto: "Inactivo" }]}
                onCambio={(v) => setEdicion({ ...edicion, activo: v === "si" })}
                ayuda="Inactivo: deja de venderse en caja y tienda y no entra en nuevos planes. El historial se conserva."
              />
            </div>
            <div className="form-actions">
              <button type="button" className="button-secondary" disabled={guardando} onClick={() => setEdicion(null)}>Cancelar</button>
              <BotonEnviar enviando={guardando} textoEnviando="Guardando…">Guardar cambios</BotonEnviar>
            </div>
          </form>
        </section></PanelDetalle>
      ) : null}
    </>
  );
}

export default function PaginaProductos() {
  return (
    <ProtectedShell
      titulo="Productos"
      descripcion="Productos registrados y códigos usados para reconocer sus ventas importadas."
    >
      {(contexto) => <Contenido contexto={contexto} />}
    </ProtectedShell>
  );
}
