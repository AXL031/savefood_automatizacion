"use client";
import { ProtectedShell } from "@/components/layout/ProtectedShell";
import { PanelMerma } from "@/features/desperdicio/PanelMerma";

export default function DesperdicioPage() {
  return <ProtectedShell titulo="Merma" descripcion="Unidades que salieron del stock sin venderse, con su causa, valor estimado y movimiento de inventario.">
    {(contexto) => <div className="analytics-page"><PanelMerma token={contexto.token} esAdmin={contexto.perfil.rol === "ADMINISTRADOR"} /></div>}
  </ProtectedShell>;
}
