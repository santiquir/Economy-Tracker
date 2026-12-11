# main.py
from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

import models as models
import schemas as schemas
from database import engine, get_db

# Crea las tablas físicas en finanzas.db si aún no existen
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="API de Finanzas Personales",
    description="Backend local para seguimiento financiero y análisis con IA",
    version="0.1.0",
)


# ==========================================
# ENDPOINTS: CUENTAS
# ==========================================
@app.post(
    "/cuentas/",
    response_model=schemas.CuentaResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Cuentas"],
)
def crear_cuenta(cuenta_in: schemas.CuentaCreate, db: Session = Depends(get_db)):
    nueva_cuenta = models.Cuenta(**cuenta_in.model_dump())
    db.add(nueva_cuenta)
    try:
        db.commit()
        db.refresh(nueva_cuenta)  # Recupera el ID autogenerado por SQLite
        return nueva_cuenta
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta con ese nombre.",
        )


@app.get(
    "/cuentas/",
    response_model=list[schemas.CuentaResponse],
    tags=["Cuentas"],
)
def listar_cuentas(db: Session = Depends(get_db)):
    return db.query(models.Cuenta).all()


# ==========================================
# ENDPOINTS: CATEGORÍAS
# ==========================================
@app.post(
    "/categorias/",
    response_model=schemas.CategoriaResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Categorías"],
)
def crear_categoria(categoria_in: schemas.CategoriaCreate, db: Session = Depends(get_db)):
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


@app.get(
    "/categorias/",
    response_model=list[schemas.CategoriaResponse],
    tags=["Categorías"],
)
def listar_categorias(db: Session = Depends(get_db)):
    return db.query(models.Categoria).all()


# ==========================================
# ENDPOINTS: TRANSACCIONES (Lógica de Negocio)
# ==========================================
@app.post(
    "/transacciones/",
    response_model=schemas.TransaccionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Transacciones"],
)
def registrar_transaccion(
    transaccion_in: schemas.TransaccionCreate,
    db: Session = Depends(get_db)
):
    # 1. Verificar que la cuenta exista.
    cuenta = db.get(models.Cuenta, transaccion_in.cuenta_id)

    if not cuenta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La cuenta con ID {transaccion_in.cuenta_id} no existe."
        )

    # 2. Verificar que la categoría exista.
    categoria = db.get(models.Categoria, transaccion_in.categoria_id)

    if not categoria:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La categoría con ID {transaccion_in.categoria_id} no existe."
        )

    # 3. Modificar el saldo según el tipo de transacción.
    if transaccion_in.tipo == "INGRESO":
        cuenta.saldo_actual += transaccion_in.monto

    elif transaccion_in.tipo == "EGRESO":
        cuenta.saldo_actual -= transaccion_in.monto

    # 4. Crear la transacción.
    datos_transaccion = transaccion_in.model_dump(exclude_none=True)

    nueva_transaccion = models.Transaccion(**datos_transaccion)

    db.add(nueva_transaccion)

    # 5. Guardar el movimiento y el nuevo saldo.
    try:
        db.commit()
        db.refresh(nueva_transaccion)

    except Exception:
        db.rollback()
        raise

    return nueva_transaccion


# ==========================================
# ENDPOINTS: TRANSFERENCIAS
# ==========================================

@app.post(
    "/transferencias/",
    response_model=schemas.TransferenciaResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Transferencias"],
)
def crear_transferencia(
    transferencia_in: schemas.TransferenciaCreate,
    db: Session = Depends(get_db)
):
    # 1. Buscar cuenta de origen
    origen = db.get(
        models.Cuenta,
        transferencia_in.cuenta_origen_id
    )

    if not origen:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de origen no existe."
        )

    # 2. Buscar cuenta de destino
    destino = db.get(
        models.Cuenta,
        transferencia_in.cuenta_destino_id
    )

    if not destino:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La cuenta de destino no existe."
        )

    # 3. Preparar la transferencia
    datos = transferencia_in.model_dump(exclude_none=True)

    nueva_transferencia = models.Transferencia(**datos)

    # 4. Actualizar los saldos
    origen.saldo_actual -= transferencia_in.monto
    destino.saldo_actual += transferencia_in.monto

    # 5. Guardar todo en una misma transacción
    db.add(nueva_transferencia)

    try:
        db.commit()
        db.refresh(nueva_transferencia)

    except Exception:
        db.rollback()
        raise

    return nueva_transferencia


@app.get(
    "/transferencias/",
    response_model=list[schemas.TransferenciaResponse],
    tags=["Transferencias"],
)
def listar_transferencias(db: Session = Depends(get_db)):
    return db.query(models.Transferencia).all()