# main.py
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import models
from database import engine
from routers import (
    categorias,
    cuentas,
    ia,
    preferencias,
    presupuestos,
    reportes,
    transacciones,
    transferencias,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Crea las tablas físicas en la base configurada si aún no existen
    models.Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="API de Finanzas Personales",
    description="Backend local para seguimiento financiero y análisis con IA",
    version="1.1.0",
    lifespan=lifespan,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(cuentas.router)
app.include_router(categorias.router)
app.include_router(transacciones.router)
app.include_router(transferencias.router)
app.include_router(presupuestos.router)
app.include_router(reportes.router)
app.include_router(ia.router)
app.include_router(preferencias.router)


@app.get("/", include_in_schema=False)
def servir_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"status": "ok"}
