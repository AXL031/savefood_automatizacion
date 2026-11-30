"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { estadoSimulacion, type EstadoSimulacion } from "@/services/simulacion";

/** Franja visible en todas las pantallas cuando la instalación es la demostración con ventas simuladas. */
export function BandaSimulacion({ token }: { token: string }) {
  const [estado, setEstado] = useState<EstadoSimulacion | null>(null);

  useEffect(() => {
    const control = new AbortController();
    let activo = true;
    const cargar = () => {
      estadoSimulacion(token, control.signal)
        .then((datos) => {
          if (activo && datos.habilitada) setEstado(datos);
        })
        .catch(() => {
          /* En instalación normal o si falla en segundo plano, no interrumpir la pantalla. */
        });
    };
    cargar();
    const timer = window.setInterval(cargar, 60_000);
    return () => {
      activo = false;
      control.abort();
      window.clearInterval(timer);
    };
  }, [token]);

  if (!estado?.habilitada) return null;

  const totalTickets = (estado.tickets_hoy.PRESENCIAL ?? 0) + (estado.tickets_hoy.TIENDA ?? 0);

  return (
    <div className="return-flow simulacion-banda" role="status">
      <span>
        <strong>Modo demostración · ventas simuladas</strong>
        {" · "}
        {estado.pausada ? "Pausada" : `En vivo (${estado.hora_local}, horario ${estado.horario})`}
        {" · "}
        Hoy: {totalTickets} tickets (S/ {estado.ingresos_hoy})
        {estado.historial_hasta ? ` · Historial hasta ${estado.historial_hasta}` : ""}
      </span>
      <Link href="/ventas">Ver ventas</Link>
    </div>
  );
}
