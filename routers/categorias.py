# routers/categorias.py
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

import schemas
from database import get_db
from services import categorias as categorias_service

router = APIRouter(prefix="/categorias", tags=["Categorías"])


@router.post(
    "/",
    response_model=schemas.CategoriaResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_categoria(
    categoria_in: schemas.CategoriaCreate, db: Session = Depends(get_db)
):
    return categorias_service.crear_categoria(db, categoria_in)


@router.get(
    "/",
    response_model=list[schemas.CategoriaResponse],
)
def listar_categorias(db: Session = Depends(get_db)):
    return categorias_service.listar_categorias(db)


@router.get(
    "/{categoria_id}",
    response_model=schemas.CategoriaResponse,
)
def obtener_categoria(categoria_id: int, db: Session = Depends(get_db)):
    return categorias_service.obtener_categoria(db, categoria_id)


@router.patch(
    "/{categoria_id}",
    response_model=schemas.CategoriaResponse,
)
def actualizar_categoria(
    categoria_id: int,
    categoria_in: schemas.CategoriaUpdate,
    db: Session = Depends(get_db),
):
    return categorias_service.actualizar_categoria(db, categoria_id, categoria_in)


@router.delete(
    "/{categoria_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def eliminar_categoria(categoria_id: int, db: Session = Depends(get_db)):
    categorias_service.eliminar_categoria(db, categoria_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
