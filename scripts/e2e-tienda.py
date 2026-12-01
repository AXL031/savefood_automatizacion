"""E2E de integración FoodSave ↔ tienda (modo api) en un entorno Docker aislado y desechable.

Levanta PostgreSQL y Redis temporales, la API de FoodSave y la API de la tienda en una red propia
sin puertos publicados, siembra datos SINTÉTICOS, publica el catálogo por el outbox real, compra
(Payme falso: sin credenciales de preproducción), recorre los escenarios de fallo y verifica el
ticket TIENDA, la salida de stock y la idempotencia en la base temporal. Nunca toca la instalación
habitual. Al terminar elimina contenedores, red y volumen.

Uso: python scripts/e2e-tienda.py
     (imágenes: E2E_IMAGEN_FOODSAVE / E2E_IMAGEN_TIENDA; por defecto las del Compose local)
"""
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
GUIONES = RAIZ / "scripts" / "e2e_tienda"
FS_IMG = os.getenv("E2E_IMAGEN_FOODSAVE", "savefood_automatizacion-api:latest")
TI_IMG = os.getenv("E2E_IMAGEN_TIENDA", "maria-juanita-tienda-api:latest")
SUF = secrets.token_hex(3)
RED, VOL = f"e2e-red-{SUF}", f"e2e-datos-{SUF}"
PG, REDIS, FS, TI = (f"e2e-{n}-{SUF}" for n in ("pg", "redis", "fs", "tienda"))
ENTORNO = {**os.environ, "MSYS_NO_PATHCONV": "1"}
T1, T2, JS = (secrets.token_urlsafe(32) for _ in range(3))
DB = f"postgresql+psycopg://e2e:e2e-temporal@{PG}:5432/foodsave_e2e"


def docker(*args, comprobar=True) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True, env=ENTORNO)
    if comprobar and r.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args[:4])}… falló: {(r.stderr or r.stdout)[-600:]}")
    return r.stdout


def esperar(cmd: list[str], intentos=60):
    for _ in range(intentos):
        if subprocess.run(["docker", *cmd], capture_output=True, env=ENTORNO).returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError(f"No respondió: {' '.join(cmd)}")


def sql(consulta: str) -> list[list[str]]:
    salida = docker("exec", PG, "psql", "-U", "e2e", "-d", "foodsave_e2e", "-At", "-F", "|", "-c", consulta)
    return [linea.split("|") for linea in salida.strip().splitlines() if linea]


def tienda_script(nombre: str) -> str:
    return docker("run", "--rm", "--user", "root", "--network", RED, "-v", f"{VOL}:/datos",
                  "-v", f"{RAIZ / 'tienda' / 'backend'}:/src:ro", "-v", f"{GUIONES}:/e2e:ro",
                  "-e", "TIENDA_MODO=api", "-e", "TIENDA_DATABASE_URL=sqlite:////datos/tienda.db",
                  "-e", f"FOODSAVE_API_INTERNA_URL=http://{FS}:8000", "-e", f"FOODSAVE_INTEGRACION_TOKEN={T1}",
                  "-e", f"FOODSAVE_PUBLICACION_TOKEN={T2}", "-e", "PRODUCTOS=[1,2]", "-e", f"E2E_FOODSAVE=http://{FS}:8000",
                  "-e", "PYTHONDONTWRITEBYTECODE=1", TI_IMG, "sh", "-c",
                  f"pip install -q pytest >/dev/null 2>&1; mkdir /w && cp -r /src/checkout /src/tests /w/ && cd /w && python /e2e/{nombre}")


def comprobar(condicion: bool, texto: str, fallos: list[str]):
    print(("  OK  " if condicion else "  FALLA ") + texto)
    if not condicion:
        fallos.append(texto)


def _salida_utf8():
    """La consola de Windows (cp1252) no imprime algunos caracteres; se fuerza UTF-8."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> int:
    fallos: list[str] = []
    try:
        docker("network", "create", RED); docker("volume", "create", VOL)
        docker("run", "-d", "--rm", "--name", PG, "--network", RED, "-e", "POSTGRES_DB=foodsave_e2e",
               "-e", "POSTGRES_USER=e2e", "-e", "POSTGRES_PASSWORD=e2e-temporal", "postgres:16-alpine")
        docker("run", "-d", "--rm", "--name", REDIS, "--network", RED, "redis:7-alpine")
        esperar(["exec", PG, "pg_isready", "-U", "e2e", "-d", "foodsave_e2e"])
        docker("run", "--rm", "--network", RED, "-e", f"DATABASE_URL={DB}", FS_IMG, "alembic", "upgrade", "head")
        docker("run", "-d", "--rm", "--name", FS, "--network", RED, "-e", f"DATABASE_URL={DB}",
               "-e", f"REDIS_URL=redis://{REDIS}:6379/0", "-e", f"JWT_SECRET={JS}", "-e", "TIENDA_INTEGRACION_HABILITADA=1",
               "-e", "TIENDA_INTEGRACION_ID=tienda-e2e", "-e", f"TIENDA_INTEGRACION_TOKEN={T1}", "-e", f"TIENDA_PUBLICACION_TOKEN={T2}",
               "-e", f"TIENDA_API_INTERNA_URL=http://{TI}:8001", "-e", "MODEL_ARTIFACT_DIR=/tmp", FS_IMG)
        docker("run", "-d", "--rm", "--name", TI, "--network", RED, "-v", f"{VOL}:/datos", "-e", "TIENDA_MODO=api",
               "-e", "TIENDA_DATABASE_URL=sqlite:////datos/tienda.db", "-e", f"FOODSAVE_API_INTERNA_URL=http://{FS}:8000",
               "-e", f"FOODSAVE_INTEGRACION_TOKEN={T1}", "-e", f"FOODSAVE_PUBLICACION_TOKEN={T2}", TI_IMG)
        esperar(["exec", FS, "python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/salud')"])
        esperar(["exec", TI, "python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8001/salud')"])

        print("1. Siembra sintética y publicación por outbox")
        docker("cp", str(GUIONES / "semilla.py"), f"{FS}:/tmp/semilla.py")
        semilla = json.loads(docker("exec", "-w", "/code", "-e", f"DATABASE_URL={DB}", FS, "python", "/tmp/semilla.py").strip().splitlines()[-1])
        comprobar(semilla["entregas"] and all(e["estado"] == "CONFIRMADO" for e in semilla["entregas"]),
                  "catálogo publicado y confirmado por la tienda", fallos)

        print("2. Compra, idempotencia, pago denegado y tope público")
        c = json.loads(tienda_script("compra.py").strip().splitlines()[-1])
        comprobar(c["catalogo_modo"] == "api" and "stock" not in c["catalogo_claves"], "catálogo api sin cantidades", fallos)
        comprobar(c["checkout"] == 200 and c["verificado"]["pagado"], "pago aprobado verificado en servidor", fallos)
        ticket = (c["verificado"]["comercial"] or {}).get("ticket") or {}
        comprobar(ticket.get("canal") == "TIENDA" and ticket.get("estado") == "CONFIRMADA", "ticket TIENDA confirmado", fallos)
        comprobar(c["checkout_repetido"] and c["reverificado_ticket"] == ticket, "repetición sin duplicar (INT-006)", fallos)
        comprobar(not c["denegado"]["pagado"] and c["denegado"]["comercial"]["estado"] == "LIBERADA"
                  and not c["denegado"]["comercial"]["ticket"], "pago denegado libera sin ticket (INT-004)", fallos)
        comprobar(c["sobre_tope_disponible"] is False and c["sobre_tope_pago"] == [409, "STOCK_INSUFICIENTE"],
                  "cantidad sobre el tope rechazada (INT-003)", fallos)
        comprobar(c["pedido_ajeno"] == 404, "pedido ajeno inaccesible (INT-010)", fallos)

        print("3. Escenarios de fallo")
        salida = [l for l in tienda_script("fallos.py").splitlines() if l.startswith("FALLOS ")]
        f = json.loads(salida[-1][7:])
        comprobar(f["INT-005"]["estado"] == "PENDIENTE" and not f["INT-005"]["pagado"] and not f["INT-005"]["ticket"],
                  "pago pendiente sin venta (INT-005)", fallos)
        comprobar(f["INT-008"]["tras_reintentos"] == [f["INT-008"]["ticket"]] * 2, "reintentos sin duplicar (INT-008)", fallos)
        comprobar(f["INT-002"]["pago_con_cotizacion_vieja"] == [409, "COTIZACION_CAMBIO"], "cambio de precio detectado (INT-002)", fallos)
        comprobar(f["INT-001"]["cotizar"][1] == "PRODUCTO_NO_PUBLICADO" and f["INT-001"]["pagar"][1] == "PRODUCTO_NO_PUBLICADO",
                  "producto desactivado rechazado (INT-001)", fallos)

        print("4. Base de FoodSave")
        tickets = sql("select count(*), count(distinct pedido_externo), count(distinct pago_externo_id) from ticket_venta where canal='TIENDA'")[0]
        comprobar(tickets == ["2", "2", "2"], f"2 tickets TIENDA únicos ({tickets})", fallos)
        ventas = sql("select count(*), sum(delta) from movimiento_inventario where tipo='VENTA'")[0]
        comprobar(ventas[0] == "2" and float(ventas[1]) == -3, f"2 salidas VENTA por −3 unidades ({ventas})", fallos)
        saldo = sql("select saldo_disponible from lote_producto where codigo_lote='PAN-E2E-L1'")[0][0]
        comprobar(float(saldo) == 7, f"saldo del lote 10 → 7 ({saldo})", fallos)
        comprobar(sql("select count(*) from venta_diaria")[0][0] == "0", "ventas TIENDA fuera de venta_diaria (ADR-009)", fallos)

        print("5. FoodSave no disponible (INT-009)")
        docker("stop", FS)
        r = docker("exec", TI, "python", "-c", (
            "import json,urllib.request,urllib.error\n"
            "cat=json.loads(urllib.request.urlopen('http://127.0.0.1:8001/api/v1/catalogo',timeout=20).read())['datos']\n"
            "req=urllib.request.Request('http://127.0.0.1:8001/api/v1/pagos/cotizar',data=json.dumps({'lineas':[{'producto_id':1,'cantidad':1}],'origen_catalogo':cat['origen']}).encode(),headers={'Content-Type':'application/json'})\n"
            "try:\n urllib.request.urlopen(req,timeout=20); print('200')\n"
            "except urllib.error.HTTPError as e: print(e.code, json.loads(e.read())['error']['codigo'], cat['disponibilidad_actualizada'])"))
        comprobar(r.split() == ["503", "FOODSAVE_NO_DISPONIBLE", "False"], f"error controlado sin FoodSave ({r.strip()})", fallos)
    except Exception as error:  # noqa: BLE001 - se informa y se limpia igual
        fallos.append(f"error del entorno: {error}")
        print(f"  FALLA error del entorno: {error}")
    finally:
        for nombre in (TI, FS, REDIS, PG):
            docker("stop", nombre, comprobar=False)
        docker("network", "rm", RED, comprobar=False)
        docker("volume", "rm", VOL, comprobar=False)
    print(f"\nResultado: {'OK' if not fallos else f'{len(fallos)} comprobaciones fallidas'}")
    return 1 if fallos else 0


if __name__ == "__main__":
    _salida_utf8()
    sys.exit(main())
