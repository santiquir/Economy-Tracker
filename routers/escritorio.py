# routers/escritorio.py
"""Endpoints internos para control de ventana y cierre automático en modo escritorio."""

import asyncio
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse

import rutas
from services import escritorio as escritorio_service
from version import APP_VERSION

router = APIRouter(prefix="/sistema/escritorio", include_in_schema=False)

_HOSTS_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})


def _validar_loopback(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in _HOSTS_LOOPBACK:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este endpoint solo acepta conexiones locales (loopback).",
        )


@router.get("/estado")
def estado_escritorio():
    return {
        "app": "EconomyTracker",
        "version": APP_VERSION,
        "modo_escritorio": escritorio_service.modo_escritorio_activo(),
        "auto_apagado": escritorio_service.auto_apagado_activo(),
        "ejecutable_congelado": rutas.es_ejecutable_congelado(),
    }


@router.get("/sesion")
async def sesion_escritorio(
    request: Request,
    cid: str = Query(default="", max_length=80),
):
    _validar_loopback(request)
    if not escritorio_service.modo_escritorio_activo():
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    client_id = cid.strip() or uuid4().hex
    escritorio_service.registrar_cliente(client_id)

    async def _stream():
        try:
            yield ": conectado\n\n"
            while True:
                if escritorio_service.apagando() or await request.is_disconnected():
                    break
                await asyncio.sleep(0.4)
                if escritorio_service.apagando() or await request.is_disconnected():
                    break
                yield ": ping\n\n"
        except (asyncio.CancelledError, OSError):
            pass
        finally:
            escritorio_service.desregistrar_cliente(client_id)

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/cerrar")
def cerrar_sesion_escritorio(
    request: Request,
    cid: str = Query(default="", max_length=80),
):
    _validar_loopback(request)
    if cid.strip():
        escritorio_service.marcar_cierre_cliente(cid.strip())
    return {"ok": True}
