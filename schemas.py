# schemas.py
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import model_validator
from pydantic import BaseModel, ConfigDict, Field, model_validator


# ==========================================
# ESQUEMAS PARA CUENTA
# ==========================================
class CuentaBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100, examples=["Mercado Pago"])
    tipo: str = Field(min_length=1, max_length=50, examples=["Billetera Virtual"])


class CuentaCreate(CuentaBase):
    # Permitimos definir un saldo inicial mayor o igual a 0 al crear la cuenta
    saldo_actual: Decimal = Field(default=Decimal("0.00"), ge=0)


class CuentaResponse(CuentaBase):
    id: int
    saldo_actual: Decimal

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# ESQUEMAS PARA CATEGORÍA
# ==========================================
class CategoriaBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100, examples=["Supermercado"])
    # Restricción estricta: solo acepta exactamente "INGRESO" o "EGRESO"


class CategoriaCreate(CategoriaBase):
    pass


class CategoriaResponse(CategoriaBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# ESQUEMAS PARA TRANSACCIÓN
# ==========================================
class TransaccionCreate(BaseModel):
    # Regla de negocio: el monto siempre es positivo (estrictamente mayor a 0)
    monto: Decimal = Field(gt=0, examples=[Decimal("15000.50")])
    motivo: str = Field(min_length=1, max_length=255, examples=["Compra semanal"])
    tipo: Literal["INGRESO", "EGRESO"]
    cuenta_id: int
    categoria_id: int
    # Fecha opcional: si no se envía, el modelo asigna la fecha/hora actual en UTC
    fecha: datetime | None = None


class TransaccionResponse(BaseModel):
    id: int
    fecha: datetime
    monto: Decimal
    motivo: str
    tipo: Literal["INGRESO", "EGRESO"]
    cuenta_id: int
    categoria_id: int

    model_config = ConfigDict(from_attributes=True)

# ==========================================
# ESQUEMAS PARA TRANSFERENCIAS
# ==========================================

class TransferenciaCreate(BaseModel):

    monto: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        examples=[Decimal("20000.00")]
    )

    motivo: str = Field(
        min_length=1,
        max_length=255,
        examples=["Transferencia a Mercado pago"]
    )

    cuenta_origen_id: int = Field(gt=0)
    cuenta_destino_id: int = Field(gt=0)

    fecha: datetime | None = None

    @model_validator(mode="after")
    def validar_cuentas(self):
        if self.cuenta_origen_id == self.cuenta_destino_id:
            raise ValueError(
                "La cuenta de origen y destino deben ser diferentes."
            )

        return self


class TransferenciaResponse(BaseModel):

    id: int
    fecha: datetime
    monto: Decimal
    motivo: str
    cuenta_origen_id: int
    cuenta_destino_id: int

    model_config = ConfigDict(from_attributes=True)