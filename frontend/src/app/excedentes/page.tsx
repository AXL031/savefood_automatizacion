"use client";
import { ProtectedShell } from "@/components/layout/ProtectedShell";
import { PanelRiesgo } from "@/features/excedentes/PanelRiesgo";

export default function ExcedentesPage() {
  return <ProtectedShell titulo="Riesgo de excedentes" descripcion="Stock que no alcanzaría a venderse antes de su límite y la acción preventiva sugerida.">
    {(contexto) => <div className="analytics-page"><PanelRiesgo token={contexto.token} esAdmin={contexto.perfil.rol === "ADMINISTRADOR"} /></div>}
  </ProtectedShell>;
}
