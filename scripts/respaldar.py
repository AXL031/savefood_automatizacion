"""Respaldo de FoodSave (PostgreSQL) y de la tienda (SQLite de pagos) — OPS-004.

Uso (desde la raíz del repositorio, con los contenedores en marcha):
    python scripts/respaldar.py                       # respalda y verifica
    python scripts/respaldar.py --probar-restauracion # además restaura en un PostgreSQL temporal y compara

Destino: --destino o FOODSAVE_RESPALDOS; por defecto ~/respaldos-foodsave (fuera del repositorio).
Los respaldos contienen datos de negocio y personales: guardarlos como información sensible.
No borra respaldos anteriores. Solo usa la biblioteca estándar y `docker`.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PG = os.getenv("FOODSAVE_CONTENEDOR_PG", "savefood_automatizacion-postgres-1")
TIENDA = os.getenv("FOODSAVE_CONTENEDOR_TIENDA", "maria-juanita-tienda-api-1")
ENTORNO = {**os.environ, "MSYS_NO_PATHCONV": "1"}  # Git Bash en Windows no reescribe rutas de contenedor.


def docker(*args, entrada=None, capturar=True) -> str:
    r = subprocess.run(["docker", *args], input=entrada, capture_output=capturar, text=True, env=ENTORNO)
    if r.returncode != 0:
        raise SystemExit(f"Falló: docker {' '.join(args[:3])}… → {(r.stderr or '').strip()[:300]}")
    return r.stdout


def respaldar_postgres(destino: Path, marca: str) -> Path:
    nombre = f"foodsave-{marca}.dump"
    docker("exec", PG, "pg_dump", "-U", "foodsave", "-d", "foodsave", "-Fc", "-f", f"/tmp/{nombre}")
    tablas = int(docker("exec", PG, "sh", "-c", f"pg_restore -l /tmp/{nombre} | grep -c 'TABLE DATA'").strip() or 0)
    docker("cp", f"{PG}:/tmp/{nombre}", str(destino / nombre))
    docker("exec", PG, "rm", "-f", f"/tmp/{nombre}")
    if tablas < 1:
        raise SystemExit("El dump de PostgreSQL no contiene datos de tablas.")
    print(f"PostgreSQL: {destino / nombre} ({tablas} tablas con datos)")
    return destino / nombre


def respaldar_tienda(destino: Path, marca: str) -> Path | None:
    nombre = f"tienda-{marca}.db"
    try:
        docker("inspect", TIENDA)
    except SystemExit:
        print("Tienda: contenedor no encontrado; se omite (no se falla el respaldo de FoodSave).")
        return None
    codigo = ("import sqlite3; o=sqlite3.connect('/datos/tienda.db'); d=sqlite3.connect('/tmp/%s'); "
              "o.backup(d); d.close(); c=sqlite3.connect('/tmp/%s'); "
              "print(c.execute('PRAGMA integrity_check').fetchone()[0])") % (nombre, nombre)
    estado = docker("exec", TIENDA, "python", "-c", codigo).strip()
    if estado != "ok":
        raise SystemExit(f"La copia de la tienda no pasó integrity_check: {estado}")
    docker("cp", f"{TIENDA}:/tmp/{nombre}", str(destino / nombre))
    docker("exec", TIENDA, "python", "-c", f"import os; os.remove('/tmp/{nombre}')")
    print(f"Tienda (SQLite): {destino / nombre} (integrity_check=ok)")
    return destino / nombre


def conteos(contenedor: str, usuario: str, base: str) -> dict[str, int]:
    sql = ("SELECT table_name, (xpath('/row/c/text()', query_to_xml('select count(*) as c from public.' || table_name, false, true, '')))[1]::text "
           "FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1;")
    salida = docker("exec", contenedor, "psql", "-U", usuario, "-d", base, "-At", "-F", "|", "-c", sql)
    return {t: int(n) for t, n in (linea.split("|") for linea in salida.splitlines() if "|" in linea)}


def probar_restauracion(dump: Path) -> None:
    nombre = f"foodsave-restauracion-{int(time.time())}"
    docker("run", "-d", "--rm", "--name", nombre, "-e", "POSTGRES_USER=foodsave", "-e", "POSTGRES_DB=foodsave",
           "-e", "POSTGRES_PASSWORD=solo-prueba-de-restauracion", "postgres:16-alpine")
    try:
        for _ in range(60):
            if subprocess.run(["docker", "exec", nombre, "pg_isready", "-U", "foodsave", "-d", "foodsave"],
                              capture_output=True, env=ENTORNO).returncode == 0:
                break
            time.sleep(1)
        docker("cp", str(dump), f"{nombre}:/tmp/r.dump")
        docker("exec", nombre, "pg_restore", "-U", "foodsave", "-d", "foodsave", "--no-owner", "/tmp/r.dump")
        origen, restaurado = conteos(PG, "foodsave", "foodsave"), conteos(nombre, "foodsave", "foodsave")
        distintos = {t: (origen.get(t), restaurado.get(t)) for t in origen if origen.get(t) != restaurado.get(t)}
        if distintos:
            raise SystemExit(f"La restauración difiere en {len(distintos)} tablas: {list(distintos)[:5]}")
        print(f"Restauración probada: {len(restaurado)} tablas con los mismos conteos que el origen.")
    finally:
        subprocess.run(["docker", "stop", nombre], capture_output=True, env=ENTORNO)


def _salida_utf8():
    """La consola de Windows (cp1252) no imprime algunos caracteres; se fuerza UTF-8."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--destino", default=os.getenv("FOODSAVE_RESPALDOS", str(Path.home() / "respaldos-foodsave")))
    parser.add_argument("--probar-restauracion", action="store_true")
    args = parser.parse_args()
    destino = Path(args.destino).expanduser().resolve()
    if Path(__file__).resolve().parents[1] in destino.parents or destino == Path(__file__).resolve().parents[1]:
        raise SystemExit("El destino no puede estar dentro del repositorio (los respaldos no se versionan).")
    destino.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    dump = respaldar_postgres(destino, marca)
    respaldar_tienda(destino, marca)
    if args.probar_restauracion:
        probar_restauracion(dump)


if __name__ == "__main__":
    _salida_utf8()
    sys.exit(main())
