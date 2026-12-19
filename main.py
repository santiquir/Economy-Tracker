# main.py
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import models  # noqa: F401
from database import engine
from routers import (
    actualizaciones,
    ahorros,
    categorias,
    cuentas,
    divisas,
    ia,
    preferencias,
    presupuestos,
    reportes,
    respaldo,
    transacciones,
    transferencias,
)
from services.migraciones import ejecutar_migraciones
from version import APP_VERSION


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Aplica migraciones Alembic (o adopta una BD legacy existente en revisión inicial)
    ejecutar_migraciones(engine)
    yield


app = FastAPI(
    title="API de Finanzas Personales",
    description="Backend local para seguimiento financiero y análisis con IA",
    version=APP_VERSION,
    lifespan=lifespan,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(cuentas.router)
app.include_router(categorias.router)
app.include_router(transacciones.router)
app.include_router(transferencias.router)
app.include_router(presupuestos.router)
app.include_router(ahorros.router)
app.include_router(reportes.router)
app.include_router(ia.router)
app.include_router(preferencias.router)
app.include_router(respaldo.router)
app.include_router(divisas.router)
app.include_router(actualizaciones.router)


@app.get("/", include_in_schema=False)
def servir_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"status": "ok"}
