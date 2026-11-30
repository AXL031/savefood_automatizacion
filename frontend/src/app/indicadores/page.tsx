"use client";
import { ProtectedShell } from "@/components/layout/ProtectedShell";
import { PanelIndicadores } from "@/features/indicadores/PanelIndicadores";

export default function IndicadoresPage() {
  return <ProtectedShell titulo="Indicadores del proceso" descripcion="Comparación AS-IS frente a TO-BE y cifras de automatización, control, producción y merma.">
    {(contexto) => <div className="analytics-page"><PanelIndicadores token={contexto.token} /></div>}
  </ProtectedShell>;
}
