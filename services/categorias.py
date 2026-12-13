# services/categorias.py
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models
import schemas


def crear_categoria(
    db: Session, categoria_in: schemas.CategoriaCreate
) -> models.Categoria:
    nueva_categoria = models.Categoria(**categoria_in.model_dump())
    db.add(nueva_categoria)
    try:
        db.commit()
        db.refresh(nueva_categoria)
        return nueva_categoria
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una categoría con ese nombre.",
        )


def listar_categorias(db: Session) -> list[models.Categoria]:
    stmt = select(models.Categoria).order_by(models.Categoria.id.asc())
    return list(db.scalars(stmt).all())


def obtener_categoria(db: Session, categoria_id: int) -> models.Categoria:
    categoria = db.get(models.Categoria, categoria_id)
    if not categoria:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {categoria_id} no existe.",
        )
    return categoria


def actualizar_categoria(
    db: Session, categoria_id: int, categoria_in: schemas.CategoriaUpdate
) -> models.Categoria:
    categoria = obtener_categoria(db, categoria_id)
    datos = categoria_in.model_dump(exclude_unset=True)
    for campo, valor in datos.items():
        setattr(categoria, campo, valor)

    try:
        db.commit()
        db.refresh(categoria)
        return categoria
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una categoría con ese nombre.",
        )


def eliminar_categoria(db: Session, categoria_id: int) -> None:
    categoria = obtener_categoria(db, categoria_id)
    db.delete(categoria)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar la categoría porque tiene "
                "transacciones asociadas."
            ),
        )
