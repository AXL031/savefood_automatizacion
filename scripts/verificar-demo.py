"""Comprobación previa a la sustentación: confirma por HTTP que la instalación puede mostrar los escenarios A y B.

Solo lee: no programa tareas, no aprueba pedidos y no envía mensajes.

Uso (desde la raíz del repositorio, con FoodSave encendido):
  python scripts/verificar-demo.py --api http://localhost:8000
Credenciales: variables FOODSAVE_CORREO y FOODSAVE_CLAVE o se piden por consola (nunca se guardan).
Sale con código 1 si alguna comprobación bloqueante falla.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

OK, AVISO, ERROR = "OK", "REVISAR", "ERROR"


class Api:
    def __init__(self, base: str):
        self.base, self.token = base.rstrip("/"), None

    def pedir(self, metodo: str, ruta: str, cuerpo: dict | None = None):
        cabeceras = {"Content-Type": "application/json"}
        if self.token:
            cabeceras["Authorization"] = f"Bearer {self.token}"
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        peticion = Request(self.base + ruta, data=datos, headers=cabeceras, method=metodo)
        try:
            with urlopen(peticion, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            finally:
                e.close()


def comprobar(api: Api, correo: str, clave: str) -> list[tuple[str, str, str]]:
    r: list[tuple[str, str, str]] = []
    try:
        estado, _ = api.pedir("GET", "/salud")
    except (URLError, OSError) as e:
        return [(ERROR, "API y base de datos", f"No responde {api.base}: {e}. Ejecuta iniciar-foodsave.cmd.")]
    r.append((OK if estado == 200 else ERROR, "API y base de datos", f"/salud respondió {estado}"))

    estado, cuerpo = api.pedir("POST", "/api/v1/autenticacion/iniciar-sesion", {"correo": correo, "contrasena": clave})
    if estado != 200:
        return r + [(ERROR, "Inicio de sesión", f"Respondió {estado}; revisa el correo y la contraseña del administrador.")]
    api.token = cuerpo["datos"]["token_acceso"]
    r.append((OK, "Inicio de sesión", "Sesión de administrador iniciada"))

    _, ini = api.pedir("GET", "/api/v1/inicializacion/estado")
    estado_carga = ini.get("datos", {}).get("estado")
    r.append((OK if estado_carga == "MODELO_LISTO" else AVISO if estado_carga in ("DATOS_CARGADOS", "ENTRENANDO") else ERROR,
              "Primera carga", f"Estado {estado_carga}"))

    _, modelos = api.pedir("GET", "/api/v1/pronosticos/modelos?limite=10")
    listos = [m for m in modelos.get("datos", []) if str(m.get("estado", "")).startswith("LISTO")]
    r.append((OK if listos else ERROR, "Modelo de pronóstico",
              f"{len(listos)} versión(es) lista(s); última {listos[0]['version_modelo']}" if listos else "No hay modelo listo: entrena uno en Pronósticos."))

    _, telegram = api.pedir("GET", "/api/v1/proveedores/telegram/configuracion")
    configurado = telegram.get("datos", {}).get("configurado")
    r.append((OK if configurado else AVISO, "Bot de Telegram", "Token guardado" if configurado else "Sin token: el envío del Escenario A no saldrá a Telegram."))

    _, proveedores = api.pedir("GET", "/api/v1/proveedores")
    verificados = [p for p in proveedores.get("datos", []) if p.get("activo") and p.get("destino_verificado")]
    r.append((OK if verificados else AVISO, "Proveedores con destino verificado",
              f"{len(verificados)} proveedor(es)" if verificados else "Ninguno: los pedidos quedarán BLOQUEADOS (sirve para el Escenario B)."))

    _, programaciones = api.pedir("GET", "/api/v1/programaciones-demo?limite=50")
    ahora = datetime.now(timezone.utc)
    atrasadas = [p for p in programaciones.get("datos", []) if p.get("estado") == "PROGRAMADA" and p.get("ejecutar_desde_utc")
                 and datetime.fromisoformat(p["ejecutar_desde_utc"].replace("Z", "+00:00")) < ahora - timedelta(minutes=2)]
    r.append((ERROR if atrasadas else OK, "Beat y worker",
              f"{len(atrasadas)} programación(es) vencida(s) sin despachar: revisa los contenedores beat y worker." if atrasadas
              else "Sin programaciones atrasadas"))

    _, ejecuciones = api.pedir("GET", "/api/v1/ejecuciones-automatizacion?limite=20")
    recientes = ejecuciones.get("datos", [])
    fallidas = [e for e in recientes if e.get("estado") == "FALLIDA"]
    r.append((AVISO if fallidas else OK, "Últimas tareas automáticas",
              f"{len(recientes)} revisadas; {len(fallidas)} fallida(s) (útiles para mostrar el Escenario B)"))

    for nombre, ruta in [("Indicadores AS-IS / TO-BE", "/api/v1/informes/indicadores"), ("Merma", "/api/v1/desperdicio/resumen"),
                         ("Riesgo de excedentes", "/api/v1/excedentes/riesgo"), ("Producción vs plan", "/api/v1/produccion/cumplimiento"),
                         ("Avisos externos", "/api/v1/notificaciones/configuracion"), ("Bandeja de avisos", "/api/v1/operaciones/avisos")]:
        estado, _ = api.pedir("GET", ruta)
        r.append((OK if estado == 200 else ERROR, nombre, f"{ruta} respondió {estado}"))
    return r


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default=os.getenv("FOODSAVE_API", "http://localhost:8000"))
    args = parser.parse_args()
    correo = os.getenv("FOODSAVE_CORREO") or input("Correo del administrador: ").strip()
    clave = os.getenv("FOODSAVE_CLAVE") or getpass.getpass("Contraseña: ")
    resultados = comprobar(Api(args.api), correo, clave)
    ancho = max(len(n) for _, n, _ in resultados)
    for estado, nombre, detalle in resultados:
        print(f"[{estado:7}] {nombre:<{ancho}}  {detalle}")
    errores = sum(1 for e, _, _ in resultados if e == ERROR)
    print(f"\n{len(resultados)} comprobaciones · {errores} bloqueante(s).")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
