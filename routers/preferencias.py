# routers/preferencias.py
from fastapi import APIRouter, status
from fastapi.responses import FileResponse

import schemas
from services import preferencias_ui as prefs_service

router = APIRouter(prefix="/preferencias", tags=["Preferencias UI"])


@router.get("/", response_model=schemas.PreferenciasUI)
def obtener_preferencias():
    return prefs_service.obtener_preferencias()


@router.patch("/", response_model=schemas.PreferenciasUI)
def actualizar_preferencias(parcial: schemas.PreferenciasUIUpdate):
    return prefs_service.actualizar_preferencias(parcial)


@router.put("/", response_model=schemas.PreferenciasUI)
def reemplazar_preferencias(nuevas: schemas.PreferenciasUI):
    return prefs_service.reemplazar_preferencias(nuevas)


@router.post("/reset", response_model=schemas.PreferenciasUI)
def restaurar_preferencias():
    return prefs_service.restaurar_preferencias()


@router.post(
    "/imagen",
    response_model=schemas.ImagenSubidaResponse,
    status_code=status.HTTP_201_CREATED,
)
def subir_imagen_ui(req: schemas.ImagenSubidaRequest):
    return prefs_service.guardar_imagen_ui(req)


@router.get("/media/{nombre_archivo}")
def obtener_media_ui(nombre_archivo: str):
    ruta, media_type = prefs_service.obtener_archivo_media(nombre_archivo)
    return FileResponse(
        ruta,
        media_type=media_type,
        headers={
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
