# Estado verificado de desarrollo — versión final · 29-11-2026

## Corte vigente · 29-11-2026 · rama `cierre-final`

Rama creada desde `main` (`491963d`, PR #24). Implementa los módulos que quedaban en custodia y la evidencia cuantitativa para la entrega final. El corte del 23-11-2026 se conserva abajo como historia.

### Estado por flujo

| Flujo | Estado | Dónde |
|---|---|---|
| F01–F08 | Implementados (sin cambios de comportamiento en este corte) | Ver [flujos](../automatizacion/flujos-implementados.md) |
| Cierre del día, control por desviación y aviso de fallo (V3) | Implementados | `ventas/cierre.py`, `pronosticos/control_desviacion.py`, `automatizaciones/avisos.py` |
| **F09 Merma por vencimiento** | Implementado: baja automática cada 10 min y manual; movimiento `MERMA`; valor estimado; aviso | `desperdicio/` · migración `0025` |
| **F10 Riesgo de excedente** | Implementado: simulación FEFO frente a la demanda esperada; aviso de riesgo alto | `excedentes/` |
| **Producción frente al plan** | Implementado: cumplimiento, venta y merma de lo producido | `produccion/` |
| **F11 Avisos externos** | Implementado: Telegram o correo con salida durable, reintentos y conciliación | `notificaciones/` · migración `0026` |
| **Indicadores AS-IS / TO-BE** | Implementado: API y pantalla `/indicadores`; línea base histórica | `informes/indicadores.py`, `foodsave-ml/linea_base.py` |
| **Escenarios A y B** | Pruebas de punta a punta y comprobación previa de la instalación | `test_escenarios_demo.py`, `scripts/verificar-demo.py` |

### Verificación del corte

- Suite completa del backend sobre PostgreSQL 16, Redis 7 y CatBoost reales: **367 pruebas correctas, 0 fallidas, 0 omitidas** y 6 subpruebas (29-11-2026). Registro: [evidencias/suite-backend-final-2026-11-29.log](evidencias/suite-backend-final-2026-11-29.log).
- Pruebas nuevas: merma (4), excedentes (3), producción (1), avisos externos (4), indicadores (1) y escenarios A/B (3); `test_necesidades_m03.py` retira también las migraciones nuevas.
- Complementarias: foodsave-ml 63, tienda backend 39, tienda frontend 13, siete verificaciones React con jsdom, `tsc` y `next build` (30 páginas). Registro: [evidencias/pruebas-complementarias-final-2026-11-29.log](evidencias/pruebas-complementarias-final-2026-11-29.log).
- Migraciones: `upgrade head` hasta `0026`, `alembic check` sin diferencias, `downgrade 0024` y `upgrade head` correctos sobre PostgreSQL vacío.
- Línea base: `comparar_linea_base.py` reproduce exactamente las cifras del modelo vigente (4 047 pares, WAPE 24,20 %, 6 840 faltantes, 11 161 sobrantes) y las compara con tres reglas manuales. [Resultados](../indicadores/linea-base.md).

### Configuración nueva

`MERMA_AUTOMATICA` (worker, 1 por defecto) y `SMTP_HOST`, `SMTP_PUERTO`, `SMTP_USUARIO`, `SMTP_CLAVE`, `SMTP_REMITENTE`, `SMTP_TLS` (opcionales). Ya están en `compose.yaml` y `.env.example`.

### Pendiente

- **Para la sustentación:** ejecutar `scripts/verificar-demo.py` en la instalación del grupo, correr los escenarios A y B del [guion](guion-sustentacion-final.md) y conservar capturas e IDs; registrar el ejercicio cronometrado de [medición de tiempos](../indicadores/medicion-tiempos.md).
- **Operativo:** aplicar las migraciones `0025` y `0026` en la instalación habitual (`docker compose up --build`); repetir en la PC de respaldo.
- **Fuera de alcance:** pagos reales, reembolsos, reentrenamiento sin aprobación humana, simuladores, WhatsApp y varias sucursales.

## Corte histórico · 23-11-2026 · rama `v3-control`

Rama creada desde `main` (`da1398c`, PR #21). Informe de la entrega: [entregables/FoodSave-informe-V3.pdf](../../entregables/FoodSave-informe-V3.pdf) (y `.docx`). Los cortes anteriores, desde «Corte histórico · 01-10-2026», se conservan solo como historia y **no describen el estado actual**.

### Estado por flujo

| Flujo | Estado | Dónde |
|---|---|---|
| F01 Carga inicial y preparación del modelo | Implementado | `inicializacion/`, `pronosticos/entrenamiento.py` |
| F02 Evaluación histórica del modelo | Implementado | `pronosticos/evaluacion.py` |
| F03 Planificación y compras programadas | Implementado (Beat → pronóstico → plan → necesidades → pedidos) | `planificacion/manejadores.py`, `compras/` |
| F04 Evaluación del pronóstico frente a la venta real | Implementado; desde V3 también se dispara al cerrar el día | `pronosticos/evaluacion.py`, `ventas/cierre.py` |
| F05 Promoción sugerida por ajuste de stock | Implementado | `promociones/`, `operaciones/monitoreo.py` |
| F06 Aprobación y envío por Telegram | Implementado (outbox, PENDIENTE_VERIFICACION sin reenvío ciego) | `compras/envios.py` |
| Caja presencial y tienda por HTTP | Implementado; Payme solo preproducción (pagos simulados) | `ventas/caja.py`, `ventas/tienda.py`, `comercio/`, `tienda/` |
| **Cierre del día (V3)** | Implementado: tickets CONFIRMADOS de caja (PRESENCIAL) → revisión `CIERRE` en `venta_diaria`; los tickets TIENDA quedan fuera del historial/ML (ADR-009 §5, corrección 30-11-2026); automático (Beat, cada 10 min, día anterior) o manual (Ventas → Caja e historial → Cierre del día) | `ventas/cierre.py`, `POST/GET /ventas/cierres` |
| **Control por desviación (V3)** | Implementado: WAPE de la corrida > `DESVIACION_WAPE_UMBRAL` (35 %) con ≥ `DESVIACION_MIN_PARES` (5) productos → aviso «Desviación del pronóstico» con enlace a Entrenar nueva versión; una evaluación posterior dentro del umbral lo resuelve sola | `pronosticos/control_desviacion.py` |
| **Aviso de fallo definitivo (V3)** | Implementado: ejecución `FALLIDA` → aviso en la bandeja en la misma transacción; los reintentos no avisan | `automatizaciones/avisos.py`, `workers/motor.py` |

### Verificación del corte

- Suite completa del backend sobre PostgreSQL 16, Redis 7 y CatBoost reales: **351 pruebas correctas, 0 fallidas, 0 omitidas** y 6 subpruebas (23-11-2026). Registro: [evidencias/suite-backend-v3-2026-11-23.log](evidencias/suite-backend-v3-2026-11-23.log).
- Pruebas nuevas: `test_cierre_dia.py` (4), `test_control_desviacion.py` (2), `test_aviso_tarea_fallida.py` (1) y aserciones de avisos en `test_motor_a03.py`.
- Frontend: `tsc --noEmit` y `next build` correctos.
- Verificación visual local con datos ficticios: cierre del día, aviso de fallo y aviso de desviación (capturas en el Anexo C del informe V3).
- Sin migraciones nuevas: el cierre usa `importacion_venta` con origen `CIERRE_OPERATIVO` y los avisos, `aviso_operacion`.

### Configuración nueva

`DESVIACION_WAPE_UMBRAL=35` y `DESVIACION_MIN_PARES=5` en `.env` (los lee el worker; ya están en `compose.yaml` y `.env.example`). La tarea Beat `foodsave.cerrar_jornada_anterior` no requiere configuración.

### Pendiente y fuera de alcance

- **Pendiente para la sustentación:** ejecutar en vivo los escenarios A (normal) y B (falla) en la instalación del grupo y conservar capturas e IDs; medir los indicadores con la misma carga (tiempo manual frente a automático).
- **Pendiente operativo:** levantar el sistema completo (API, web, worker, Beat, PostgreSQL, Redis) en otra PC o en un servidor como plan B de la exposición.
- **Fuera de alcance (declarado en el informe):** pagos reales, reembolsos y resolución administrativa de pagos duplicados; reentrenamiento sin aprobación humana; simuladores de jornada; calibración del umbral con operación real.

## Corte histórico · 01-10-2026


Consultar [plan de cierre del prototipo](plan-cierre-prototipo.md) y resúmenes recientes de [Cueva](avances/cueva.md)/[Aguirre](avances/aguirre.md)/[Sanchez](avances/sanchez.md). Pasos 1–6 implementados; 7 automático, conciliación humana y nuevo intento explícito conectados. Migración 0014 aplicada; 57 pruebas PostgreSQL de compras/recuperación y 7 de migraciones correctas. Falta demostración automática Telegram real autorizada; promociones y demostración conjunta/reproducción en otra PC siguen pendientes. El corte visual previo entregó navegación persistente, paginación y paneles de detalle. Los diagnósticos siguientes son cortes históricos.

Corte funcional: `main` / `origin/main` en `902f0e6` (PR #10). Auditoría de Codex para coordinación de Axel Cueva. Se contrastaron responsabilidades, registros, código, rutas registradas, migraciones, pantallas y pruebas. El [reparto](responsabilidades.md) y el [alcance](../guia-inicio-desarrollo.md) siguen vigentes.

La base de datos, la carga, ML, recetas e inventario tienen implementación real. La demo completa aún no termina el recorrido carga → modelo → plan → faltantes → pedidos → Telegram y ajuste → promoción. Una carpeta documental o un tipo de ejecución admitido no acredita su implementación.


## Estado local después de usuarios y paso 4

A01 amplía cuentas/roles/activación administrativa. Pasos 1–4 implementados en cueva: carga→entrenamiento→pronóstico→plan→faltantes→pedidos borrador, con evaluación y trazas. UI /usuarios, /proveedores y /compras disponibles en código; 159 pruebas y 6 subpruebas Docker correctas, más una verificación adicional de recompra. Migración 0011 y frontend correctos. Sin publicación remota ni envío externo. Siguen pendientes aprobación/Telegram/conciliación L03–L04, promociones V03 y reproducción de la demo final en otra PC. Las tablas y auditorías siguientes describen cortes históricos de main; los resúmenes recientes de los registros personales prevalecen para el avance local.
## Seguimiento del paso 2 (local, sin publicación)

**Paso 2 local · 30-09-2026:** M02 agrega plan con snapshots de corrida, receta
y stock, cantidades nullable/motivos, recálculo que conserva el anterior y API/UI
de trazas. GENERAR_PROPUESTA enlaza inferencia → plan → evaluación histórica en
la transacción del motor. Docker: 140 pruebas + 6 subpruebas correctas sin
omisiones; concurrencia, rollback y CatBoost/Beat reales. Migración 0009 y
frontend correctos. Cambios sin commit ni publicación; remoto no modificado.
M03 quedó implementado en el paso 3 local; siguiente desarrollo: compras (paso 4), sujeto a autorización.

## Seguimiento del paso 1 (cueva, pendiente de revisión/merge)

E03→ML queda implementado: carga reserva entrenamiento, ENTRENANDO visible, modelo/backtest enlazados, reintento sin archivos ni duplicados y dashboard. Prueba PostgreSQL/Redis/CatBoost/Beat con recuperación de evaluación fallida y un único modelo. Suite 128 pruebas y 6 subpruebas correctas; frontend y migración 0008 correctos. La tabla siguiente conserva el diagnóstico del corte main 902f0e6; sus pendientes E03→ML quedan resueltos al incorporar este paso 1. Plan, compras/Telegram y promociones siguen pendientes.

## Qué existe y qué falta

«Disponible» identifica código utilizable y evidencia del corte; no declara cumplidos todos los criterios de demo o el consumo por módulos todavía ausentes.

| Responsable / tareas | Disponible | Falta desarrollar o verificar |
|---|---|---|
| Axel · A01–A04 | Identidad/roles, negocio/modo de aprobación, errores comunes; programación durable, Beat, lease, reintentos, trazas y pantallas; Compose, CI, runtime ML y volumen de modelos. | Conectar adaptadores de los dominios pendientes; prueba de toda la demo y reproducción del arranque en otra PC. El motor no sustituye la lógica de plan, compra o promoción. |
| Edu · E01–E04 | Productos/SKU, ventas agregadas y revisiones; ausencia distinta de cero; XLSX/CSV, validación, vista previa, carga atómica de productos/ventas/ingredientes/recetas/lotes y estado DATOS_CARGADOS; UI y componentes comunes. Piloto CSV sí agenda PREPARAR_MODELO. | E03 parcial: el asistente completo no agenda entrenamiento ni consume sus transiciones ENTRENANDO/MODELO_LISTO/fallo. Probar la confirmación completa HTTP contra PostgreSQL y el reintento ML sin reimportar. |
| Kevin · K01–K04 | CatBoost ejecutable sin notebook, CBM/metadatos/versiones, 13 características sin historia del objetivo, inferencia persistida, cobertura/motivos de ausencia, backtest, métricas y páginas pronósticos/panel. Adaptadores PREPARAR_MODELO, EVALUAR_MODELO y EVALUAR_PRONOSTICO registrados. | Integración con el estado de E03 y consumidor M02; evaluación posterior a la propuesta real. El backtest existente no prueba un flujo plan/pedido. |
| Vera · V01–V04 | Lotes, apertura compartida, cero explícito, caducidad/disponibilidad por fecha, ajustes idempotentes y bloqueo contra saldo negativo; UI de inventario y movimientos. V01/V02 entregados por Max por encargo de Vera. Regla pura de promoción con pruebas unitarias. | V03 y parte de V04: persistir/versionar reglas y evaluaciones, agendar EVALUAR_PROMOCION tras ajuste en la misma transacción, registrar manejador y API, mostrar sugerencia/rechazo con trazas. No hay publicación de descuentos en este alcance. |
| Aguirre · L01–L04 | L01 parcial: proveedor/ofertas, conversiones/mínimos/múltiplos, preferida única activa, permisos, migración 0007 y consulta pública para compras. Vinculación de chat y bloqueo de destino no verificado. | Adaptador Telegram real y UI de proveedores. L02–L04: modelos/migraciones/API/servicios/UI de pedido, líneas y envío; agrupación por proveedor, snapshot del modo, aprobación, message_id, conciliación y estado incierto. Cerrar recompra entre planes de la misma fecha con Max antes del automático. |
| Max · M01–M04 | M01: ingredientes/unidades, recetas versionadas y formularios; servicio de carga en sesión compartida. Lecturas públicas de receta y stock ya disponibles. | M02–M04: plan persistido y versionado, max(0, pronóstico−stock), snapshots de corrida/receta/stock, necesidades agregadas y faltantes en unidad base, API/UI de trazas e idempotencia. No descontar stock al planificar. |

## Evidencia y límites

- [Inicialización](../../backend/app/modules/inicializacion/rutas.py) conecta ServicioRecetasM01 y ServicioInventarioV01. [Servicio](../../backend/app/modules/inicializacion/servicio.py) termina en DATOS_CARGADOS y define transiciones de ML que hoy no consume código de producción. [Piloto](../../backend/app/modules/inicializacion/piloto.py) sí reserva preparación.
- [Registro de tareas](../../backend/app/workers/tasks/manejadores.py): solo los tres adaptadores de ML. GENERAR_PROPUESTA y EVALUAR_PROMOCION admiten programación, pero sin adaptador entregado finalizan con error de servicio pendiente de integración. El formulario de automatización no acredita un plan generado.
- [Inferencia](../../backend/app/modules/pronosticos/servicio.py) publica generar_corrida/obtener_pronosticos. [Planificación](../../backend/app/modules/planificacion/README.md) y [compras](../../backend/app/modules/compras/README.md) solo tienen documentación; no hay modelos, migraciones ni pantallas implementadas de esos dominios.
- [Proveedores](../../backend/app/modules/proveedores/servicio.py) declara un protocolo de Telegram, pero su dependencia real no inyecta adaptador. Verificar destino responde «Adaptador Telegram no configurado»; no acredita un mensaje real.
- [Promociones](../../backend/app/modules/promociones/reglas.py) contiene una regla pura; no tiene persistencia/API/página/manejador de evaluación.
- Verificación previa de esta sesión para el mismo árbol funcional: Docker con PostgreSQL/Redis, **122 pruebas y 6 subpruebas correctas**, sin omisiones. Migraciones hasta 0007, downgrade a 0004, reaplicación y alembic check correctos. Frontend typecheck/build y dos checks del PR #10 correctos. En esta auditoría no se repitieron pruebas: solo se inspeccionaron código y documentación. Las fronteras HTTP de la carga completa se probaron en SQLite, aunque el proceso pytest corriera dentro de Docker; falta su flujo completo en PostgreSQL.
- Los registros personales y dependencias conservan textos antiguos «LISTO_PARA_INTEGRAR», «faltan M01/V01» o «PostgreSQL pendiente». La entrada reciente de coordinación y este diagnóstico separan integración Git de finalización funcional. Los dueños deben ajustar sus resúmenes al próximo corte; no se inventan nuevas entregas suyas.

## Orden para cerrar la demo

1. **Edu + Kevin, coordinación de Axel:** carga completa → reserva única de entrenamiento → ENTRENANDO → MODELO_LISTO o fallo recuperable, backtest y UI. Probar transacción, repetición y reintento sin recarga en PostgreSQL.
2. **Max:** M02/M03 sobre contratos ya disponibles de Kevin/Vera/M01; conservar versiones y cantidades nulas con motivo. Entregar plan/necesidades y probar consumidor, no esperar código adicional de Axel para el dominio.
3. **Max + Aguirre:** definir identidad del escenario y política de recompra por fecha antes de pedidos automáticos. Implementar L02 con necesidades reales, conversión, agrupación y trazas.
4. **Aguirre:** terminar UI/adaptador L01 y L03/L04, aprobación manual/automática y envío al chat propio autorizado, sin reenvío ciego ante timeout. Etiquetar el mensaje histórico DEMOSTRACIÓN — NO SURTIR.
5. **Vera, en paralelo:** V03 y UI restante V04, ajuste → regla versionada → evaluación persistida → sugerencia o rechazo explicado.
6. **Todos:** registrar adaptadores y verificar Beat → pronóstico → plan → necesidades → pedido → aprobación/envío, evaluación posterior/dashboard y ajuste/promoción. Repetir con duplicados, reinicio, errores y otro integrante/PC.

Producción física, pagos, recepción, activación real de descuentos e informes de impacto están fuera del prototipo: su ausencia no cuenta como deuda de esta demo. Ver [criterio de demo completa](../guia-inicio-desarrollo.md#criterio-de-demo-completa).

## Paso 3 local · M03 · 30-09-2026

Necesidades y faltantes implementados en la transacción del plan. API/UI conservan aportes, unidades, lotes y lectura de stock; decimales como cadenas, agregación antes de redondear a tres decimales. Producción o stock ausente deja estado INCOMPLETAS y motivo; no se inventan ceros ni se modifica inventario. Migración aditiva 0010_m03_necesidades sobre 0009; planes antiguos quedan PENDIENTE_M03 y el administrador puede completarlos una vez. Servicio público obtener_necesidades y contrato M03 en docs/api/contratos.md. Compras y Telegram siguen pendientes. Cambios locales por Codex para Axel, sin commit ni cambios remotos.

## Paso 4 local · L01/L02 · 30-09-2026

Codex para Axel implementa compras bajo responsabilidad de Aguirre, consumiendo M03 de Max y modo de negocio de Axel por interfaces públicas. Migración aditiva 0011_l02_compras sobre 0010: propuesta_compra, pedido_compra y linea_pedido. Snapshots de necesidades, proveedor/oferta, factor, mínimo, múltiplo y modo; cálculo Decimal exacto. Una propuesta activa por fecha; cancelación administrativa motivada libera la fecha y conserva historial. Idempotencia por plan y bloqueo global ante datos/proveedor/destino incompletos. Sin faltantes no se crean pedidos ni se reserva fecha. No hay envíos ni cambios de stock.

API: POST /pedidos/generar {plan_id}, GET /pedidos y /pedidos/{id}, GET /compras/propuestas y /compras/propuestas/{id}, POST /compras/propuestas/{id}/cancelar {motivo}. UI /proveedores y /compras, enlace desde /planificacion; Operador consulta, Administrador modifica. GENERAR_PROPUESTA genera pedidos en su transacción y comunica RECOMPRA_FECHA sin perder el nuevo plan ni su evaluación. Servicios sin commit. Contrato actualizado en docs/api/contrato-pedidos.md; pruebas test_compras_l02.py y flujo real test_inicializacion_ml.py. Aprobación/envío siguen pendientes en L03 y nunca se declaran realizados por un borrador.

## Dashboard y Reportes · 01-10-2026

Inicio incluye gráficos reales y Reportes ofrece fechas/versiones, tablas, detalles y CSV de ventas, evaluación y estados de pedidos. [Entrega K04](avances/bohorquez.md#dashboard-en-inicio-y-reportes--01-10-2026). API/UI activas, 34 pruebas correctas y build/typecheck correctos; revisión visual aislada bloqueada en 3001. Sin mensajes nuevos, stock alterado ni migración adicional. Indicadores económicos/impacto continúan fuera de alcance.
