# Despliegue de FoodSave y Tienda con la migración 0029

Procedimiento para actualizar la instalación habitual de Windows en una sola ventana de mantenimiento. FoodSave usa la web 3100 y la API 8000. Tienda usa la web 3101 y la API 8001. Cada proyecto conserva su propio volumen y se comunica por HTTP. La preparación de Cloud Shell es una exposición temporal con otra configuración.

## Versión a desplegar

El candidato funcional es `af99aae`, basado en el PR [#27](https://github.com/AXL031/savefood_automatizacion/pull/27). Publicar las correcciones como actualización de ese PR, comprobar que aparecen en su diff y esperar `comprobar-base`, `comprobar-tienda-independiente` y `e2e-integracion-tienda` para el nuevo SHA. Después de integrar, preparar las imágenes desde el commit de `main` que contiene las correcciones y registrar su SHA exacto. La migración esperada es `0029_cierre_presencial`.

La configuración local comprobada el 1 de diciembre de 2026 resuelve `TIENDA_MODO=api`, integración comercial activa, credenciales recíprocas concordantes, Payme habilitado en preproducción y simulación apagada. El ID de Google no está configurado en ninguno de los dos proyectos. Para incluir Google y «Mis compras» en la aceptación, cargar el mismo `GOOGLE_CLIENT_ID` en los dos `.env`, confirmar que el origen `http://localhost:3101` esté registrado y probar con una cuenta de prueba tras reconstruir. Las sesiones de Tienda requieren volver a iniciar sesión. [Configuración de Google](api/configurar-google-tienda.md)

## Preparar sin interrumpir

Desde el checkout limpio del candidato, usar los `.env` de la instalación habitual y su override existente. Los nombres explícitos de proyecto evitan que Compose cree volúmenes distintos al ejecutar desde un worktree.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$instalacion = 'C:\Users\axel.cueva\Desktop\uni\savefood_automatizacion'
$foodsave = @('compose', '-p', 'savefood_automatizacion', '--env-file', (Join-Path $instalacion '.env'), '-f', 'compose.yaml', '-f', (Join-Path $instalacion '.tmp/compose.rojas.yaml'))
$tienda = @('compose', '-p', 'maria-juanita-tienda', '--env-file', (Join-Path $instalacion 'tienda/.env'), '-f', 'tienda/compose.yaml')
docker @foodsave config --quiet
docker @tienda config --quiet
docker @foodsave ps -a
docker @tienda ps -a
docker volume inspect savefood_automatizacion_postgres_data --format '{{.Name}}'
docker volume inspect maria-juanita-tienda_pagos --format '{{.Name}}'
```

Registrar estado, revisión de Alembic, volúmenes y SHA de las imágenes activas. Ante un proyecto o volumen distinto al esperado, resolver el nombre antes de ejecutar la actualización. Etiquetar por servicio las imágenes anteriores por su ID con una marca de reversión y guardar la configuración efectiva en un lugar privado. Las etiquetas de reversión deben coexistir con las etiquetas que Compose reconstruirá. Hacer el build de ambos proyectos antes del corte y comprobar el resultado de cada comando.

```powershell
docker @foodsave build migraciones api worker beat comercio frontend
docker @tienda build api conciliador frontend
```

## Cortar escrituras y respaldar

1. Cerrar la entrada de nuevas ventas y pagos. Revisar reservas vigentes, pagos en curso o sin registro y envíos a proveedores en estado incierto. Esperar las operaciones en curso o documentar su conciliación por ID. Evitar reintentar envíos inciertos y conservar los eventos de pago pendientes para conciliación.
2. Detener los escritores de ambos proyectos y levantar únicamente PostgreSQL y Redis si estaban detenidos. Los comandos siguientes presuponen que los proyectos y sus volúmenes se comprobaron en el paso anterior.

   ```powershell
   docker @foodsave stop beat
   docker @tienda stop frontend api conciliador
   docker @foodsave stop frontend worker comercio api
   docker @foodsave ps
   docker @tienda ps
   docker @foodsave start --wait postgres redis
   docker @foodsave exec -T postgres psql -U foodsave -d foodsave -Atc 'SELECT version_num FROM alembic_version'
   ```

3. Crear un directorio privado de respaldo fuera de ambos checkouts. Guardar allí las dos configuraciones `.env` y el override utilizado. Con los escritores detenidos, generar el dump PostgreSQL, verificar el catálogo de `pg_restore` y copiar el dump. Crear una copia SQLite coherente con `sqlite3.Connection.backup` usando un contenedor efímero de Tienda con su volumen existente. El contenedor ejecuta solo Python, sin publicar puertos ni iniciar la pasarela.

   ```powershell
   $respaldo = Join-Path ([Environment]::GetFolderPath('UserProfile')) ("respaldos-foodsave\pr27-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
   New-Item -ItemType Directory -Path $respaldo -ErrorAction Stop | Out-Null
   Copy-Item -LiteralPath (Join-Path $instalacion '.env') -Destination (Join-Path $respaldo 'foodsave.env')
   Copy-Item -LiteralPath (Join-Path $instalacion 'tienda/.env') -Destination (Join-Path $respaldo 'tienda.env')
   Copy-Item -LiteralPath (Join-Path $instalacion '.tmp/compose.rojas.yaml') -Destination $respaldo
   $dump = Join-Path $respaldo 'foodsave.dump'
   docker @foodsave exec -T postgres pg_dump -U foodsave -d foodsave -Fc -f /tmp/foodsave-pre-0029.dump
   docker @foodsave exec -T postgres pg_restore --list /tmp/foodsave-pre-0029.dump | Select-String 'TABLE DATA' | Measure-Object
   docker @foodsave cp postgres:/tmp/foodsave-pre-0029.dump $dump
   docker @tienda run -T --rm --no-deps --user root -v "${respaldo}:/respaldo" --entrypoint python api -c "import sqlite3; o=sqlite3.connect('file:/datos/tienda.db?mode=ro',uri=True); d=sqlite3.connect('/respaldo/tienda.db'); o.backup(d); assert d.execute('PRAGMA integrity_check').fetchall()==[('ok',)]; d.close(); o.close()"
   docker @foodsave run -T --rm --no-deps --user root -v "${respaldo}:/respaldo" --entrypoint tar api -C /code -cf /respaldo/archivos-foodsave.tar model_artifacts telegram_secrets
   Get-FileHash -Algorithm SHA256 -LiteralPath $dump,(Join-Path $respaldo 'tienda.db'),(Join-Path $respaldo 'archivos-foodsave.tar')
   ```

4. Verificar que estén los dos respaldos de datos y el archivo de volúmenes, y que los comandos de copia y verificación hayan terminado correctamente. Restaurar el dump con `pg_restore --exit-on-error` en PostgreSQL 16 desechable, verificar la revisión y contrastar recuentos de tickets, lotes, movimientos, revisiones y tareas con los registrados durante el corte. El destino de prueba usa una base separada. El respaldo de SQLite debe contener los pagos esperados y pasar `integrity_check`.

## Migrar y verificar

Conservar el respaldo previo y mantener el tráfico y el motor en pausa al aplicar la revisión. Arrancar primero las APIs y los frontends, sin depender de una segunda ejecución del servicio de migraciones.

```powershell
docker @foodsave up --no-deps --no-build --force-recreate --exit-code-from migraciones migraciones
docker @foodsave up -d --no-deps --no-build api
docker @foodsave exec -T api alembic current --check-heads
docker @foodsave exec -T api alembic check
docker @tienda up -d --no-deps --no-build api
docker @foodsave up -d --no-deps --no-build frontend
docker @tienda up -d --no-deps --no-build frontend
```

| Comprobación | Resultado esperado |
|---|---|
| API y webs | Respuesta 200 en `http://localhost:8000/salud`, `http://localhost:8001/salud`, `http://localhost:3100/` y `http://localhost:3101/tienda` |
| Datos | Alembic en `0029_cierre_presencial`, metadatos conformes y conteos estables en tickets, lotes, movimientos y pagos. Las diferencias esperadas son revisiones nuevas de cierre, tareas de evaluación y cambios de estado de modelos |
| FoodSave | Inicio de sesión y lectura de caja, histórico, indicadores y modelos. Comprobar la cobertura de caja y el estado de modelos retirados. Preparar una versión nueva antes de reactivar flujos que dependan de uno retirado |
| Tienda | Catálogo en modo `api`, cotización de lectura de un producto disponible y vista de mis compras con Google si se configuró. La prueba de compra, reserva y salida de inventario se acredita en el E2E sintético |
| Procesos pendientes | Revisar pedidos con envío pendiente, tareas Redis, reservas y pagos por conciliar. La configuración efectiva tiene `MERMA_AUTOMATICA=1` y el conciliador drena la retención pendiente al iniciar |

Con las comprobaciones aprobadas, levantar `comercio` y `conciliador`, comprobar que se recuperen los pendientes y luego habilitar `worker` y `beat` según la revisión anterior. Arrancar un solo Beat. Registrar el momento en que se reabren ventas.

## Reversión

Si falla una comprobación, mantener el tráfico cerrado y detener escritores. Si todavía no hubo operaciones después del corte, conservar una copia del estado fallido, recuperar PostgreSQL y SQLite desde el mismo punto de respaldo y usar las imágenes y configuración anteriores. La migración 0029 puede añadir revisiones y retirar modelos. El retorno de datos usa el respaldo previo de ambos proyectos. Verificar la revisión restaurada, salud y recuentos antes de reabrir.

Si ya hubo ventas, pagos o efectos externos, congelar operaciones y guardar ambos estados. Conciliar los tickets, reservas, pagos y envíos posteriores al corte antes de sustituir datos. Usar los IDs existentes para conservar conciliación e idempotencia.

[Reglas del cierre](api/contrato-caja-presencial.md) · [Contrato Tienda](api/contrato-integracion-tienda.md) · [Estado de la entrega](equipo/avances/cueva.md)
