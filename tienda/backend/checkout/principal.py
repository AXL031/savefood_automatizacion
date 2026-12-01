import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .base_datos import preparar
from .errores import configurar_errores
from .rutas_pagos import router
from .rutas_catalogo import router as catalogo_router
from .integracion import router as integracion_router

@asynccontextmanager
async def vida(app):
    preparar()
    yield

# SEC-003: OpenAPI y /docs solo si TIENDA_DOCS_HABILITADA != "0" (activos en local; 0 en producción).
_DOCS = os.getenv("TIENDA_DOCS_HABILITADA", "1") != "0"
app = FastAPI(title="Tienda · Payme preproducción", lifespan=vida,
              docs_url="/docs" if _DOCS else None, redoc_url="/redoc" if _DOCS else None,
              openapi_url="/openapi.json" if _DOCS else None)
app.add_middleware(CORSMiddleware,
    allow_origins=[os.getenv("TIENDA_ORIGIN", "http://localhost:3101")],
    allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization", "X-Sesion-Cliente"],
    allow_credentials=False)
configurar_errores(app)
app.include_router(router, prefix="/api/v1")
app.include_router(catalogo_router, prefix="/api/v1")
app.include_router(integracion_router, prefix="/api/v1")

@app.get("/salud")
def salud():
    return {"estado": "ok", "proyecto": "tienda", "ambiente": "pruebas"}
