# routers/respaldo.py
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import respaldo as respaldo_service

router = APIRouter(prefix="/respaldo", tags=["Respaldo y Migración"])


async def _leer_json_limitado(request: Request) -> dict:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > respaldo_service.MAX_RESPALDO_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="El archivo de respaldo supera el límite permitido de 10 MB.",
                )
        except ValueError:
            pass

    buffer = bytearray()
    async for chunk in request.stream():
        buffer.extend(chunk)
        if len(buffer) > respaldo_service.MAX_RESPALDO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="El archivo de respaldo supera el límite permitido de 10 MB.",
            )

    if not buffer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo de respaldo está vacío.",
        )
    try:
        data = json.loads(bytes(buffer).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo no contiene un JSON UTF-8 válido.",
        ) from exc
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La raíz del archivo de respaldo debe ser un objeto JSON.",
        )
    return data


def _validar_modelo(cls, data: dict):
    try:
        return cls.model_validate(data)
    except ValidationError as exc:
        errores = [
            {
                "loc": ["body", *err.get("loc", ())],
                "msg": err.get("msg", "Valor inválido"),
            }
            for err in exc.errors(include_url=False, include_input=False)
        ]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=errores,
        ) from exc


@router.get("/exportar")
def exportar_respaldo(
    incluir_preferencias_ui: bool = Query(default=True),
    incluir_configuracion_ia: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    contenido = respaldo_service.generar_respaldo_cuenta(
        db,
        incluir_preferencias_ui=incluir_preferencias_ui,
        incluir_configuracion_ia=incluir_configuracion_ia,
    )
    return JSONResponse(content=contenido)


@router.post("/validar", response_model=schemas.ValidacionRespaldoResponse)
async def validar_respaldo(request: Request):
    data = await _leer_json_limitado(request)
    payload = _validar_modelo(schemas.RespaldoCuentaPayload, data)
    return respaldo_service.validar_integridad_respaldo(payload)


@router.post("/importar", response_model=schemas.ImportacionRespaldoResponse)
async def importar_respaldo(
    request: Request,
    db: Session = Depends(get_db),
):
    data = await _leer_json_limitado(request)
    req = _validar_modelo(schemas.ImportarRespaldoRequest, data)
    return respaldo_service.importar_respaldo_cuenta(db, req)
