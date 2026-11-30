import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app.core.base_datos import SessionLocal, engine
from app.core.errores import configurar_errores
from app.modules.autenticacion.rutas import router as autenticacion_router
from app.modules.autenticacion.usuarios import router as usuarios_router
from app.modules.negocios.rutas import router as negocios_router
from app.modules.automatizaciones.rutas import router_programaciones, router_ejecuciones
from app.modules.inicializacion.rutas import router as inicializacion_router
from app.modules.inicializacion.piloto import router as piloto_router
from app.modules.ingredientes.rutas import router as ingredientes_router
from app.modules.inventario.rutas import router as inventario_router
from app.modules.productos.rutas import router as productos_router
from app.modules.pronosticos.rutas import router as pronosticos_router
from app.modules.recetas.rutas import router as recetas_router
from app.modules.ventas.rutas import router as ventas_router
from app.modules.ventas.rutas_caja import router as caja_router
from app.modules.proveedores.rutas import router as proveedores_router
from app.modules.planificacion.rutas import router as planificacion_router
from app.modules.compras.rutas import router as compras_router
from app.modules.informes.rutas import router as informes_router
from app.modules.promociones.rutas import router as promociones_router
from app.modules.automatizaciones.rutas_flujo import router as flujo_router
from app.modules.tienda.rutas import router as tienda_router

from app.modules.operaciones.rutas import router as operaciones_router
from app.modules.comercio.rutas import router as comercio_router
from app.modules.desperdicio.rutas import router as desperdicio_router
from app.modules.excedentes.rutas import router as excedentes_router
from app.modules.produccion.rutas import router as produccion_router
from app.modules.notificaciones.rutas import router as notificaciones_router
from app.modules.simulacion.rutas import router as simulacion_router

@asynccontextmanager
async def _ciclo_vida(_app: FastAPI):
    from app.modules.simulacion.servicio import habilitada

    if habilitada() and not os.getenv("PYTEST_CURRENT_TEST"):
        try:
            from app.modules.autenticacion.modelos import Usuario
            from app.modules.simulacion.servicio import administrador_demo

            with SessionLocal.begin() as sesion:
                hay_admin = sesion.scalar(
                    select(Usuario.id).where(Usuario.rol == "ADMINISTRADOR", Usuario.activo.is_(True)).limit(1)
                )
                if not hay_admin:
                    administrador_demo(sesion)
        except Exception:  # noqa: BLE001 - la API arranca igual; el simulador reintenta al preparar
            logging.getLogger("foodsave.simulacion").exception("No se pudo crear el administrador de demostración")
    yield


# SEC-003: OpenAPI y /docs solo si API_DOCS_HABILITADA != "0" (activos en local; 0 en producción).
_DOCS = os.getenv("API_DOCS_HABILITADA", "1") != "0"
app = FastAPI(title="FoodSave API", version="0.1.0", lifespan=_ciclo_vida,
              docs_url="/docs" if _DOCS else None, redoc_url="/redoc" if _DOCS else None,
              openapi_url="/openapi.json" if _DOCS else None)

configurar_errores(app)


@app.middleware("http")
async def proteger_enlace_proveedor(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/proveedor/pedidos/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response

RUTAS_TIENDA = "/api/v1/tienda/"


class CORSPorRuta:
    """CORS por superficie: el Administrador en toda la API; la tienda solo en /api/v1/tienda/*.

    El navegador de la tienda independiente solo consume la sesión de clientes
    (ADR-010). El resto de la API rechaza ese origen. `tienda-admin` no
    coincide porque el prefijo exige la barra.
    """

    def __init__(self, app):
        comunes = dict(allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"])
        administrador = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
        self.general = CORSMiddleware(app, allow_origins=[administrador], **comunes)
        self.tienda = CORSMiddleware(app, allow_origins=[administrador, os.getenv("TIENDA_ORIGIN", "http://localhost:3101")],
                                     **comunes)

    async def __call__(self, scope, receive, send):
        destino = self.tienda if scope["type"] == "http" and scope["path"].startswith(RUTAS_TIENDA) else self.general
        await destino(scope, receive, send)


app.add_middleware(CORSPorRuta)

app.include_router(autenticacion_router, prefix="/api/v1")
app.include_router(usuarios_router, prefix="/api/v1")
app.include_router(negocios_router, prefix="/api/v1")
app.include_router(router_programaciones, prefix="/api/v1")
app.include_router(router_ejecuciones, prefix="/api/v1")
app.include_router(inicializacion_router, prefix="/api/v1")
app.include_router(piloto_router, prefix="/api/v1")
app.include_router(productos_router, prefix="/api/v1")
app.include_router(caja_router, prefix="/api/v1")
app.include_router(ventas_router, prefix="/api/v1")
app.include_router(pronosticos_router, prefix="/api/v1")
app.include_router(ingredientes_router, prefix="/api/v1")
app.include_router(recetas_router, prefix="/api/v1")
app.include_router(inventario_router, prefix="/api/v1")
app.include_router(proveedores_router, prefix="/api/v1")
app.include_router(planificacion_router, prefix="/api/v1")
app.include_router(compras_router, prefix="/api/v1")
app.include_router(informes_router, prefix="/api/v1")
app.include_router(promociones_router, prefix="/api/v1")
app.include_router(flujo_router, prefix="/api/v1")
app.include_router(tienda_router, prefix="/api/v1")
app.include_router(operaciones_router, prefix="/api/v1")
app.include_router(comercio_router, prefix="/api/v1")
app.include_router(desperdicio_router, prefix="/api/v1")
app.include_router(excedentes_router, prefix="/api/v1")
app.include_router(produccion_router, prefix="/api/v1")
app.include_router(notificaciones_router, prefix="/api/v1")
app.include_router(simulacion_router, prefix="/api/v1")


@app.get("/salud")
def salud():
    with engine.connect() as conexion:
        conexion.execute(text("SELECT 1"))
    return {"estado": "ok"}
