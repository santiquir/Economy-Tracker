# main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI

import models
from database import engine
from routers import (
    categorias,
    cuentas,
    ia,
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
    version="0.4.0",
    lifespan=lifespan,
)

app.include_router(cuentas.router)
app.include_router(categorias.router)
app.include_router(transacciones.router)
app.include_router(transferencias.router)
app.include_router(presupuestos.router)
app.include_router(reportes.router)
app.include_router(ia.router)


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"status": "ok"}
