"use client";
import { ProtectedShell } from "@/components/layout/ProtectedShell";
import { PanelCumplimiento } from "@/features/produccion/PanelCumplimiento";

export default function ProduccionPage() {
  return <ProtectedShell titulo="Producción frente al plan" descripcion="Cumplimiento de cada plan, venta del día y merma de lo producido.">
    {(contexto) => <div className="analytics-page"><PanelCumplimiento token={contexto.token} /></div>}
  </ProtectedShell>;
}
