# schemas.py
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MES_ANIO_PATTERN = r"^(19\d{2}|2[0-9]\d{2})-(0[1-9]|1[0-2])$"

MONEDAS_CUENTA_VALIDAS = ("ARS", "USD", "EUR", "BRL", "CLP", "UYU")
REFERENCIAS_COTIZACION_VALIDAS = (
    "oficial",
    "blue",
    "bolsa",
    "contadoconliqui",
    "tarjeta",
    "mayorista",
    "cripto",
)
ALIASES_REFERENCIA_COTIZACION = {
    "mep": "bolsa",
    "ccl": "contadoconliqui",
}

MonedaCuentaLiteral = Literal["ARS", "USD", "EUR", "BRL", "CLP", "UYU"]
ReferenciaCotizacionLiteral = Literal[
    "oficial",
    "blue",
    "bolsa",
    "contadoconliqui",
    "tarjeta",
    "mayorista",
    "cripto",
]
OrigenValuacionCuentaLiteral = Literal[
    "nativa", "en_vivo", "cache_fresco", "cache_offline", "sin_datos"
]


def normalizar_referencia_cotizacion(v: str | None) -> str | None:
    if v is None:
        return None
    limpia = str(v).strip().lower()
    if not limpia:
        return None
    return ALIASES_REFERENCIA_COTIZACION.get(limpia, limpia)


def normalizar_moneda_y_referencia(
    moneda: str, referencia: str | None
) -> tuple[str, str | None]:
    moneda_norm = (moneda or "ARS").strip().upper()
    if moneda_norm not in MONEDAS_CUENTA_VALIDAS:
        raise ValueError(f"Moneda de cuenta no soportada: '{moneda}'.")
    ref_norm = normalizar_referencia_cotizacion(referencia)
    if moneda_norm == "ARS":
        return "ARS", None
    if moneda_norm == "USD":
        ref_final = ref_norm or "blue"
        if ref_final not in REFERENCIAS_COTIZACION_VALIDAS:
            raise ValueError(
                f"Referencia de cotización inválida para USD: '{referencia}'."
            )
        return "USD", ref_final
    return moneda_norm, "oficial"


def normalizar_fecha_utc(v: datetime | None) -> datetime | None:
    """Normaliza un datetime a UTC (asumiendo UTC si viene naive)."""
    if v is None:
        return None
    if v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v.astimezone(timezone.utc)


class UpdateBaseModel(BaseModel):
    """Base común para esquemas PATCH: exige al menos un campo no nulo."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @model_validator(mode="after")
    def validar_campos_actualizacion(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


# ==========================================
# ESQUEMAS PARA CUENTA
# ==========================================
class CuentaBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100, examples=["Mercado Pago"])
    tipo: str = Field(min_length=1, max_length=50, examples=["Billetera Virtual"])
    moneda: MonedaCuentaLiteral = "ARS"
    referencia_cotizacion: ReferenciaCotizacionLiteral | None = None
    incluir_en_patrimonio: bool = True

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("moneda", mode="before")
    @classmethod
    def normalizar_moneda(cls, v):
        if v is None or str(v).strip() == "":
            return "ARS"
        return str(v).strip().upper()

    @field_validator("referencia_cotizacion", mode="before")
    @classmethod
    def normalizar_ref(cls, v):
        if v is None:
            return None
        return normalizar_referencia_cotizacion(v)


class CuentaCreate(CuentaBase):
    # Permitimos definir un saldo inicial mayor o igual a 0 al crear la cuenta
    saldo_actual: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2
    )

    @model_validator(mode="after")
    def validar_moneda_referencia(self):
        moneda_norm, ref_norm = normalizar_moneda_y_referencia(
            self.moneda, self.referencia_cotizacion
        )
        self.moneda = moneda_norm  # type: ignore[assignment]
        self.referencia_cotizacion = ref_norm  # type: ignore[assignment]
        return self


class CuentaUpdate(UpdateBaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    tipo: str | None = Field(default=None, min_length=1, max_length=50)
    moneda: MonedaCuentaLiteral | None = None
    referencia_cotizacion: ReferenciaCotizacionLiteral | None = None
    incluir_en_patrimonio: bool | None = None
    saldo_actual: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )

    @field_validator("moneda", mode="before")
    @classmethod
    def normalizar_moneda(cls, v):
        if v is None:
            return None
        return str(v).strip().upper()

    @field_validator("referencia_cotizacion", mode="before")
    @classmethod
    def normalizar_ref(cls, v):
        if v is None:
            return None
        return normalizar_referencia_cotizacion(v)

    @model_validator(mode="after")
    def validar_campos_actualizacion(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if campo != "referencia_cotizacion" and getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class CuentaResponse(CuentaBase):
    id: int
    saldo_actual: Decimal
    tasa_ars: Decimal | None = None
    saldo_equivalente_ars: Decimal | None = None
    origen_cotizacion: OrigenValuacionCuentaLiteral = "nativa"

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# ESQUEMAS PARA CATEGORÍA
# ==========================================
class CategoriaBase(BaseModel):
    nombre: str = Field(min_length=1, max_length=100, examples=["Supermercado"])

    model_config = ConfigDict(str_strip_whitespace=True)


class CategoriaCreate(CategoriaBase):
    pass


class CategoriaUpdate(UpdateBaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)


class CategoriaResponse(CategoriaBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# ESQUEMAS PARA TRANSACCIÓN
# ==========================================
class TransaccionCreate(BaseModel):
    # Regla de negocio: el monto siempre es positivo (estrictamente mayor a 0)
    monto: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, examples=[Decimal("15000.50")]
    )
    motivo: str = Field(min_length=1, max_length=255, examples=["Compra semanal"])
    tipo: Literal["INGRESO", "EGRESO"]
    cuenta_id: int = Field(gt=0)
    categoria_id: int = Field(gt=0)
    # Fecha opcional: si no se envía, el modelo asigna la fecha/hora actual en UTC
    fecha: datetime | None = None
    confirmar_uso_ahorros: bool = False
    ahorro_origen_id: int | None = Field(default=None, gt=0)

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class TransaccionUpdate(UpdateBaseModel):
    monto: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    motivo: str | None = Field(default=None, min_length=1, max_length=255)
    tipo: Literal["INGRESO", "EGRESO"] | None = None
    cuenta_id: int | None = Field(default=None, gt=0)
    categoria_id: int | None = Field(default=None, gt=0)
    fecha: datetime | None = None
    confirmar_uso_ahorros: bool | None = None
    ahorro_origen_id: int | None = Field(default=None, gt=0)

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)

    @model_validator(mode="after")
    def validar_campos_actualizacion(self):
        campos_reales = {
            "monto",
            "motivo",
            "tipo",
            "cuenta_id",
            "categoria_id",
            "fecha",
        }
        if not (campos_reales & self.model_fields_set):
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if campo != "ahorro_origen_id" and getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class TransaccionResponse(BaseModel):
    id: int
    fecha: datetime
    monto: Decimal
    motivo: str
    tipo: Literal["INGRESO", "EGRESO"]
    cuenta_id: int
    categoria_id: int

    model_config = ConfigDict(from_attributes=True)

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


# ==========================================
# ESQUEMAS PARA TRANSFERENCIAS
# ==========================================
class TransferenciaCreate(BaseModel):
    monto: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        examples=[Decimal("20000.00")],
    )
    motivo: str = Field(
        min_length=1,
        max_length=255,
        examples=["Transferencia a Mercado Pago"],
    )
    cuenta_origen_id: int = Field(gt=0)
    cuenta_destino_id: int = Field(gt=0)
    fecha: datetime | None = None

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)

    @model_validator(mode="after")
    def validar_cuentas(self):
        if self.cuenta_origen_id == self.cuenta_destino_id:
            raise ValueError("La cuenta de origen y destino deben ser diferentes.")
        return self


class TransferenciaUpdate(UpdateBaseModel):
    monto: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    motivo: str | None = Field(default=None, min_length=1, max_length=255)
    cuenta_origen_id: int | None = Field(default=None, gt=0)
    cuenta_destino_id: int | None = Field(default=None, gt=0)
    fecha: datetime | None = None

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)

    @model_validator(mode="after")
    def validar_cuentas(self):
        if (
            self.cuenta_origen_id is not None
            and self.cuenta_destino_id is not None
            and self.cuenta_origen_id == self.cuenta_destino_id
        ):
            raise ValueError("La cuenta de origen y destino deben ser diferentes.")
        return self


class TransferenciaResponse(BaseModel):
    id: int
    fecha: datetime
    monto: Decimal
    motivo: str
    cuenta_origen_id: int
    cuenta_destino_id: int

    model_config = ConfigDict(from_attributes=True)

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


# ==========================================
# ESQUEMAS PARA PRESUPUESTOS
# ==========================================
class PresupuestoCreate(BaseModel):
    mes_anio: str = Field(
        min_length=7, max_length=7, pattern=MES_ANIO_PATTERN, examples=["2026-12"]
    )
    monto_limite: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, examples=[Decimal("150000.00")]
    )
    categoria_id: int = Field(gt=0)

    model_config = ConfigDict(str_strip_whitespace=True)


class PresupuestoUpdate(UpdateBaseModel):
    mes_anio: str | None = Field(
        default=None, min_length=7, max_length=7, pattern=MES_ANIO_PATTERN
    )
    monto_limite: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    categoria_id: int | None = Field(default=None, gt=0)


class PresupuestoResponse(BaseModel):
    id: int
    mes_anio: str
    monto_limite: Decimal
    categoria_id: int

    model_config = ConfigDict(from_attributes=True)


class PresupuestoEstadoResponse(BaseModel):
    presupuesto_id: int
    categoria_id: int
    categoria_nombre: str
    mes_anio: str
    monto_limite: Decimal
    monto_gastado: Decimal
    monto_disponible: Decimal
    porcentaje_consumido: Decimal
    excedido: bool


# ==========================================
# ESQUEMAS PARA REPORTES Y DASHBOARD
# ==========================================
class CuentaPatrimonioItem(BaseModel):
    id: int
    nombre: str
    tipo: str
    moneda: MonedaCuentaLiteral = "ARS"
    referencia_cotizacion: ReferenciaCotizacionLiteral | None = None
    incluir_en_patrimonio: bool = True
    saldo_actual: Decimal
    tasa_ars: Decimal | None = None
    saldo_equivalente_ars: Decimal | None = None
    origen_cotizacion: OrigenValuacionCuentaLiteral = "nativa"
    porcentaje_total: Decimal


class TipoCuentaPatrimonioItem(BaseModel):
    tipo: str
    cantidad_cuentas: int
    saldo_total: Decimal
    porcentaje_total: Decimal


class PatrimonioResponse(BaseModel):
    patrimonio_total: Decimal
    cantidad_cuentas: int
    cantidad_cuentas_incluidas: int = 0
    cantidad_cuentas_excluidas: int = 0
    total_excluido_ars: Decimal = Decimal("0.00")
    cotizacion_pendiente: bool = False
    cuentas: list[CuentaPatrimonioItem]
    por_tipo: list[TipoCuentaPatrimonioItem]


class ComparacionMensualResponse(BaseModel):
    mes_anterior: str
    ingresos_mes_anterior: Decimal
    egresos_mes_anterior: Decimal
    balance_mes_anterior: Decimal
    diferencia_ingresos: Decimal
    diferencia_egresos: Decimal
    diferencia_balance: Decimal
    variacion_ingresos_porcentaje: Decimal | None
    variacion_egresos_porcentaje: Decimal | None
    variacion_balance_porcentaje: Decimal | None
    diferencia_tasa_ahorro_puntos: Decimal | None


class FlujoPeriodoResponse(BaseModel):
    mes_anio: str | None
    fecha_inicio: datetime
    fecha_fin: datetime
    cuenta_id: int | None
    ingresos_totales: Decimal
    egresos_totales: Decimal
    balance_neto: Decimal
    cantidad_ingresos: int
    cantidad_egresos: int
    tasa_ahorro_porcentaje: Decimal | None
    comparacion_mes_anterior: ComparacionMensualResponse | None

    @field_validator("fecha_inicio", "fecha_fin")
    @classmethod
    def asegurar_fechas_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class CategoriaDistribucionItem(BaseModel):
    categoria_id: int
    categoria_nombre: str
    monto_total: Decimal
    cantidad_transacciones: int
    porcentaje_total: Decimal


class DistribucionCategoriasResponse(BaseModel):
    mes_anio: str | None
    fecha_inicio: datetime
    fecha_fin: datetime
    tipo: Literal["EGRESO", "INGRESO"]
    cuenta_id: int | None
    total_periodo: Decimal
    cantidad_transacciones: int
    categorias: list[CategoriaDistribucionItem]

    @field_validator("fecha_inicio", "fecha_fin")
    @classmethod
    def asegurar_fechas_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class EvolucionMensualItem(BaseModel):
    mes_anio: str
    ingresos: Decimal
    egresos: Decimal
    balance_neto: Decimal
    tasa_ahorro_porcentaje: Decimal | None


class EvolucionMensualResponse(BaseModel):
    mes_desde: str
    mes_hasta: str
    cantidad_meses: int
    cuenta_id: int | None
    ingresos_acumulados: Decimal
    egresos_acumulados: Decimal
    balance_acumulado: Decimal
    promedio_ingresos: Decimal
    promedio_egresos: Decimal
    serie: list[EvolucionMensualItem]


class ResumenPresupuestosDashboard(BaseModel):
    cantidad_presupuestos: int
    cantidad_excedidos: int
    total_presupuestado: Decimal
    total_gastado_presupuestado: Decimal
    detalle: list[PresupuestoEstadoResponse]


# ==========================================
# ESQUEMAS PARA MÓDULO DE AHORROS Y HITOS
# ==========================================
class HitoAhorroInput(BaseModel):
    titulo: str = Field(min_length=1, max_length=100, examples=["Primer 25%"])
    monto_hito: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, examples=[Decimal("50000.00")]
    )

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class HitoAhorroUpdate(BaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=100)
    monto_hito: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @model_validator(mode="after")
    def validar_campos(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class HitoAhorroResponse(BaseModel):
    id: int
    ahorro_id: int
    titulo: str
    monto_hito: Decimal
    alcanzado: bool
    alcanzado_en: datetime | None

    @field_validator("alcanzado_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class AhorroCreate(BaseModel):
    nombre: str = Field(min_length=1, max_length=100, examples=["Fondo de Emergencia"])
    descripcion: str = Field(default="", max_length=255)
    icono: str = Field(default="", max_length=16)
    color: str = Field(default="#22a06b", pattern=r"^#[0-9a-fA-F]{6}$")
    monto_objetivo: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    deposito_inicial: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2
    )
    generar_hitos_automaticos: bool = False
    hitos: list[HitoAhorroInput] = Field(default_factory=list, max_length=30)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class AhorroUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    descripcion: str | None = Field(default=None, max_length=255)
    icono: str | None = Field(default=None, max_length=16)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    monto_objetivo: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    quitar_meta: bool | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @model_validator(mode="after")
    def validar_campos(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if campo != "monto_objetivo" and getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class MovimientoAhorroCreate(BaseModel):
    tipo: Literal["DEPOSITO", "RETIRO"]
    monto: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, examples=[Decimal("25000.00")]
    )
    motivo: str = Field(
        min_length=1, max_length=255, examples=["Aporte mensual de sueldo"]
    )
    fecha: datetime | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class MovimientoAhorroResponse(BaseModel):
    id: int
    ahorro_id: int
    fecha: datetime
    tipo: Literal["DEPOSITO", "RETIRO", "USO_GASTO"]
    monto: Decimal
    motivo: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class AhorroResumenItem(BaseModel):
    id: int
    nombre: str
    descripcion: str
    icono: str
    color: str
    tiene_meta: bool
    monto_actual: Decimal
    monto_objetivo: Decimal | None
    porcentaje_progreso: Decimal | None
    monto_faltante_meta: Decimal | None
    completado: bool
    hitos_totales: int
    hitos_alcanzados: int
    proximo_hito_titulo: str | None
    proximo_hito_monto: Decimal | None
    monto_faltante_proximo_hito: Decimal | None
    porcentaje_proximo_hito: Decimal | None
    creado_en: datetime

    @field_validator("creado_en")
    @classmethod
    def asegurar_creado_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class AhorroDetalleResponse(AhorroResumenItem):
    hitos: list[HitoAhorroResponse]


class OperacionAhorroResponse(BaseModel):
    ahorro: AhorroDetalleResponse
    movimiento: MovimientoAhorroResponse
    hitos_recien_alcanzados: list[str]
    saldo_libre_disponible: Decimal


class ResumenAhorrosDashboard(BaseModel):
    patrimonio_total: Decimal
    total_ahorrado: Decimal
    saldo_libre_disponible: Decimal
    porcentaje_patrimonio_ahorrado: Decimal
    cantidad_ahorros: int
    cantidad_con_meta: int
    cantidad_sin_meta: int
    cantidad_metas_completadas: int
    depositado_mes_periodo: Decimal
    retirado_mes_periodo: Decimal
    usado_por_gastos_mes_periodo: Decimal
    cantidad_alertas_uso_ahorro_mes: int
    detalle: list[AhorroResumenItem]


class DashboardResponse(BaseModel):
    mes_anio: str
    patrimonio: PatrimonioResponse
    flujo_mensual: FlujoPeriodoResponse
    egresos_por_categoria: DistribucionCategoriasResponse
    presupuestos: ResumenPresupuestosDashboard
    ahorros: ResumenAhorrosDashboard
    evolucion_mensual: EvolucionMensualResponse
    ultimas_transacciones: list[TransaccionResponse]


# ==========================================
# ESQUEMAS PARA INTELIGENCIA ARTIFICIAL
# ==========================================
ProveedorIALiteral = Literal["gemini", "openai_compatible", "ollama"]


def validar_url_http_opcional(v: str | None) -> str | None:
    """Valida que una URL opcional use exclusivamente http:// o https://."""
    if v is None:
        return None
    limpia = v.strip()
    if limpia == "":
        return None
    parsed = urlparse(limpia)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            "La URL base debe comenzar con http:// o https:// y contener un host válido."
        )
    if parsed.query or parsed.fragment or parsed.params:
        raise ValueError(
            "La URL base no debe incluir parámetros de consulta ni fragmentos."
        )
    return limpia.rstrip("/")


class ConfiguracionIAUpdate(BaseModel):
    activa: bool | None = Field(default=None, examples=[True])
    proveedor: ProveedorIALiteral | None = Field(default=None, examples=["gemini"])
    modelo: str | None = Field(
        default=None, min_length=1, max_length=100, examples=["gemini-3.5-flash-lite"]
    )
    url_base: str | None = Field(default=None, max_length=255, examples=[None])
    temperatura: Decimal | None = Field(
        default=None,
        ge=0,
        le=2,
        max_digits=3,
        decimal_places=2,
        examples=[Decimal("0.30")],
    )
    max_tokens: int | None = Field(
        default=None, ge=64, le=8192, examples=[2048]
    )
    contexto_financiero: str | None = Field(
        default=None,
        max_length=10000,
        examples=["Cobro a principio de mes y quiero ahorrar un 20%."],
    )

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("url_base")
    @classmethod
    def validar_url_base(cls, v: str | None) -> str | None:
        return validar_url_http_opcional(v)

    @model_validator(mode="after")
    def validar_campos_actualizacion(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if campo != "url_base" and getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class ConfiguracionIAResponse(BaseModel):
    activa: bool
    proveedor: ProveedorIALiteral
    modelo: str
    url_base: str | None
    temperatura: Decimal
    max_tokens: int
    contexto_financiero: str
    api_key_configurada: bool
    actualizado_en: datetime | None

    @field_validator("actualizado_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class EstadoIAResponse(BaseModel):
    habilitada_entorno: bool
    activa: bool
    disponible: bool
    estado: Literal["bloqueada_entorno", "desactivada", "sin_configurar", "lista"]
    proveedor: ProveedorIALiteral
    modelo: str
    api_key_requerida: bool
    api_key_configurada: bool
    prompt_base_cargado: bool
    ruta_prompt_base: str
    detalle: str


class AnalisisIARequest(BaseModel):
    mes_anio: str | None = Field(
        default=None, min_length=7, max_length=7, pattern=MES_ANIO_PATTERN
    )
    consulta: str | None = Field(default=None, min_length=1, max_length=2000)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class AnalisisIAResponse(BaseModel):
    mes_anio: str
    proveedor: ProveedorIALiteral
    modelo: str
    consulta: str | None
    analisis: str
    prompt_base_personalizado: bool
    generado_en: datetime

    @field_validator("generado_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


# ==========================================
# ESQUEMAS PARA PREFERENCIAS Y PERSONALIZACIÓN UI
# ==========================================
HEX_COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"
MEDIA_INTERNA_PATTERN = re.compile(
    r"^/preferencias/media/(logo|fondo)\.(png|jpg|webp|gif)(\?v=\d+)?$"
)


def validar_url_media_ui(v: str | None) -> str | None:
    """Valida rutas internas de /preferencias/media o URLs http/https seguras para CSS."""
    if v is None:
        return None
    limpia = v.strip()
    if limpia == "":
        return None
    if MEDIA_INTERNA_PATTERN.fullmatch(limpia):
        return limpia
    if any(c in limpia for c in ("'", '"', "(", ")", ";", "\\", "{", "}", " ", "\n", "\r", "\t")):
        raise ValueError("La URL contiene caracteres no permitidos.")
    parsed = urlparse(limpia)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            "La URL de imagen debe comenzar con http://, https:// o usar una imagen subida."
        )
    return limpia


class MarcaUI(BaseModel):
    titulo: str = Field(default="EconomyTracker", min_length=1, max_length=40)
    subtitulo: str = Field(default="Finanzas Personales", max_length=60)
    logo_tipo: Literal["icono", "imagen"] = "icono"
    logo_icono: str = Field(default="ET", min_length=1, max_length=4)
    logo_imagen_url: str | None = Field(default=None, max_length=300)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("logo_imagen_url")
    @classmethod
    def validar_logo_url(cls, v: str | None) -> str | None:
        return validar_url_media_ui(v)


class PaletaColoresUI(BaseModel):
    bg_app: str = Field(pattern=HEX_COLOR_PATTERN)
    bg_sidebar: str = Field(pattern=HEX_COLOR_PATTERN)
    bg_surface: str = Field(pattern=HEX_COLOR_PATTERN)
    bg_elevated: str = Field(pattern=HEX_COLOR_PATTERN)
    border: str = Field(pattern=HEX_COLOR_PATTERN)
    text_primary: str = Field(pattern=HEX_COLOR_PATTERN)
    text_secondary: str = Field(pattern=HEX_COLOR_PATTERN)
    accent: str = Field(pattern=HEX_COLOR_PATTERN)
    btn_secondary_bg: str = Field(pattern=HEX_COLOR_PATTERN)
    btn_secondary_text: str = Field(pattern=HEX_COLOR_PATTERN)
    ingreso: str = Field(pattern=HEX_COLOR_PATTERN)
    egreso: str = Field(pattern=HEX_COLOR_PATTERN)
    alerta: str = Field(pattern=HEX_COLOR_PATTERN)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class EstiloUI(BaseModel):
    fondo_imagen_url: str | None = Field(default=None, max_length=300)
    fondo_velo_opacidad: int = Field(default=65, ge=0, le=95)
    tarjetas_opacidad: int = Field(default=100, ge=55, le=100)
    tarjetas_blur: int = Field(default=0, ge=0, le=24)
    sombras: Literal["ninguna", "suave", "profunda", "glow"] = "suave"
    radio_bordes: int = Field(default=8, ge=0, le=24)
    fuente: Literal["moderna", "tecnologica", "editorial", "geometrica"] = "moderna"
    tamano_fuente: int = Field(default=14, ge=12, le=17)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("fondo_imagen_url")
    @classmethod
    def validar_fondo_url(cls, v: str | None) -> str | None:
        return validar_url_media_ui(v)


class UtilidadesUI(BaseModel):
    moneda: Literal["ARS", "USD", "EUR"] = "ARS"
    modo_privacidad: bool = False
    atajos_teclado: bool = True
    cuenta_predeterminada_id: int | None = Field(default=None, ge=1)
    categoria_predeterminada_id: int | None = Field(default=None, ge=1)

    model_config = ConfigDict(extra="forbid")


TamanoWidgetLiteral = Literal["sm", "md", "lg", "xl", "full"]
WIDGET_ID_PATTERN = r"^[a-z0-9_-]{2,48}$"
WIDGET_TIPO_PATTERN = r"^[a-z0-9_]{2,40}$"
WIDGET_CONFIG_KEY_RE = re.compile(r"^[a-zA-Z0-9_]{1,40}$")
MES_ANIO_RE = re.compile(MES_ANIO_PATTERN)


class WidgetChecklistItem(BaseModel):
    id: str = Field(min_length=1, max_length=48)
    texto: str = Field(min_length=1, max_length=160)
    hecho: bool = False

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class WidgetVencimientoItem(BaseModel):
    id: str = Field(min_length=1, max_length=48)
    titulo: str = Field(min_length=1, max_length=100)
    dia_mes: int = Field(ge=1, le=31)
    monto: float = Field(ge=0, le=9_999_999_999.99)
    meses_pagados: list[str] = Field(default_factory=list, max_length=36)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("meses_pagados")
    @classmethod
    def validar_meses_pagados(cls, v: list[str]) -> list[str]:
        limpios: list[str] = []
        for mes in v:
            if not isinstance(mes, str) or not MES_ANIO_RE.fullmatch(mes):
                raise ValueError(f"Mes inválido en meses_pagados: '{mes}'.")
            if mes not in limpios:
                limpios.append(mes)
        return limpios


class WidgetTableroItem(BaseModel):
    id: str = Field(pattern=WIDGET_ID_PATTERN)
    tipo: str = Field(pattern=WIDGET_TIPO_PATTERN)
    ancho: TamanoWidgetLiteral = "md"
    config: dict[str, str | int | float | bool | list | None] = Field(
        default_factory=dict
    )

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("config")
    @classmethod
    def validar_config_widget(cls, v: dict) -> dict:
        if len(v) > 24:
            raise ValueError("La configuración del widget admite como máximo 24 claves.")
        limpio: dict = {}
        for k, val in v.items():
            if not isinstance(k, str) or not WIDGET_CONFIG_KEY_RE.fullmatch(k):
                raise ValueError(f"Clave de configuración inválida: '{k}'.")
            if k == "items":
                if not isinstance(val, list):
                    raise ValueError("El campo 'items' debe ser una lista.")
                if len(val) > 60:
                    raise ValueError("La lista admite como máximo 60 elementos.")
                limpio[k] = [
                    WidgetChecklistItem.model_validate(item).model_dump(mode="json")
                    for item in val
                ]
            elif k == "vencimientos":
                if not isinstance(val, list):
                    raise ValueError("El campo 'vencimientos' debe ser una lista.")
                if len(val) > 40:
                    raise ValueError("La lista admite como máximo 40 vencimientos.")
                limpio[k] = [
                    WidgetVencimientoItem.model_validate(item).model_dump(mode="json")
                    for item in val
                ]
            elif isinstance(val, (dict, list)):
                raise ValueError(
                    f"La clave '{k}' no admite objetos o listas arbitrarias."
                )
            elif isinstance(val, str):
                if k == "nota":
                    normalizada = val.replace("\r\n", "\n").replace("\r", "\n")
                    if len(normalizada) > 4000:
                        raise ValueError("La nota supera los 4000 caracteres.")
                    limpio[k] = normalizada
                elif k == "titulo_custom":
                    recortado = val.strip()
                    if len(recortado) > 60:
                        raise ValueError("El título personalizado supera los 60 caracteres.")
                    limpio[k] = recortado
                elif k == "icono_custom":
                    recortado = val.strip()
                    if len(recortado) > 8:
                        raise ValueError("El icono personalizado supera los 8 caracteres.")
                    limpio[k] = recortado
                else:
                    if len(val) > 200:
                        raise ValueError(f"El valor de '{k}' supera los 200 caracteres.")
                    limpio[k] = val.strip()
            else:
                limpio[k] = val
        return limpio


def tablero_dashboard_por_defecto() -> "DashboardTableroUI":
    return DashboardTableroUI(
        compacto=True,
        widgets=[
            WidgetTableroItem(id="w_kpi_patrimonio", tipo="kpi_patrimonio", ancho="sm"),
            WidgetTableroItem(id="w_kpi_ingresos", tipo="kpi_ingresos", ancho="sm"),
            WidgetTableroItem(id="w_kpi_egresos", tipo="kpi_egresos", ancho="sm"),
            WidgetTableroItem(id="w_kpi_balance", tipo="kpi_balance", ancho="sm"),
            WidgetTableroItem(
                id="w_grafico_evolucion",
                tipo="grafico_evolucion",
                ancho="xl",
                config={"meses": 6},
            ),
            WidgetTableroItem(
                id="w_grafico_categorias",
                tipo="grafico_categorias",
                ancho="md",
                config={"tipo": "EGRESO"},
            ),
            WidgetTableroItem(id="w_lista_cuentas", tipo="lista_cuentas", ancho="md"),
            WidgetTableroItem(id="w_presupuestos_mes", tipo="presupuestos_mes", ancho="md"),
            WidgetTableroItem(id="w_ultimos_movimientos", tipo="ultimos_movimientos", ancho="md"),
        ],
    )


class DashboardTableroUI(BaseModel):
    compacto: bool = True
    widgets: list[WidgetTableroItem] = Field(
        default_factory=lambda: tablero_dashboard_por_defecto().widgets,
        max_length=40,
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validar_ids_unicos(self):
        vistos: set[str] = set()
        for w in self.widgets:
            if w.id in vistos:
                raise ValueError(f"ID de widget duplicado en el tablero: '{w.id}'.")
            vistos.add(w.id)
        return self


class PreferenciasUI(BaseModel):
    preset: Literal["moderno", "tecnologico", "minimalista", "personalizado"] = "moderno"
    modo: Literal["dark", "light"] = "dark"
    marca: MarcaUI
    colores_oscuro: PaletaColoresUI
    colores_claro: PaletaColoresUI
    estilo: EstiloUI
    utilidades: UtilidadesUI
    dashboard: DashboardTableroUI = Field(default_factory=tablero_dashboard_por_defecto)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PreferenciasUIUpdate(BaseModel):
    preset: Literal["moderno", "tecnologico", "minimalista", "personalizado"] | None = None
    modo: Literal["dark", "light"] | None = None
    marca: dict | None = None
    colores_oscuro: dict | None = None
    colores_claro: dict | None = None
    estilo: dict | None = None
    utilidades: dict | None = None
    dashboard: dict | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @model_validator(mode="after")
    def validar_campos(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class ImagenSubidaRequest(BaseModel):
    destino: Literal["logo", "fondo"]
    contenido_base64: str = Field(min_length=16, max_length=7_500_000)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ImagenSubidaResponse(BaseModel):
    destino: Literal["logo", "fondo"]
    url: str


# ==========================================
# ESQUEMAS PARA RESPALDO Y RESTAURACIÓN DE CUENTA
# ==========================================
MAX_SQLITE_ID = 9_223_372_036_854_775_807


class CuentaRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    nombre: str = Field(min_length=1, max_length=100)
    tipo: str = Field(min_length=1, max_length=50)
    moneda: MonedaCuentaLiteral = "ARS"
    referencia_cotizacion: ReferenciaCotizacionLiteral | None = None
    incluir_en_patrimonio: bool = True
    saldo_actual: Decimal = Field(
        ge=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("moneda", mode="before")
    @classmethod
    def normalizar_moneda(cls, v):
        if v is None or str(v).strip() == "":
            return "ARS"
        return str(v).strip().upper()

    @field_validator("referencia_cotizacion", mode="before")
    @classmethod
    def normalizar_ref(cls, v):
        if v is None:
            return None
        return normalizar_referencia_cotizacion(v)


class CategoriaRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    nombre: str = Field(min_length=1, max_length=100)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class TransaccionRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    fecha: datetime
    monto: Decimal = Field(
        gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    motivo: str = Field(min_length=1, max_length=255)
    tipo: Literal["INGRESO", "EGRESO"]
    cuenta_id: int = Field(ge=1, le=MAX_SQLITE_ID)
    categoria_id: int = Field(ge=1, le=MAX_SQLITE_ID)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class TransferenciaRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    fecha: datetime
    monto: Decimal = Field(
        gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    motivo: str = Field(min_length=1, max_length=255)
    cuenta_origen_id: int = Field(ge=1, le=MAX_SQLITE_ID)
    cuenta_destino_id: int = Field(ge=1, le=MAX_SQLITE_ID)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)

    @model_validator(mode="after")
    def validar_cuentas_distintas(self):
        if self.cuenta_origen_id == self.cuenta_destino_id:
            raise ValueError("La cuenta de origen y destino deben ser diferentes.")
        return self


class PresupuestoRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    mes_anio: str = Field(min_length=7, max_length=7, pattern=MES_ANIO_PATTERN)
    monto_limite: Decimal = Field(
        gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    categoria_id: int = Field(ge=1, le=MAX_SQLITE_ID)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class AhorroRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    nombre: str = Field(min_length=1, max_length=100)
    descripcion: str = Field(default="", max_length=255)
    icono: str = Field(default="", max_length=16)
    color: str = Field(default="#22a06b", pattern=HEX_COLOR_PATTERN)
    monto_objetivo: Decimal | None = Field(
        default=None, gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    monto_actual: Decimal = Field(
        ge=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    creado_en: datetime

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("creado_en")
    @classmethod
    def asegurar_creado_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class HitoAhorroRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    ahorro_id: int = Field(ge=1, le=MAX_SQLITE_ID)
    titulo: str = Field(min_length=1, max_length=100)
    monto_hito: Decimal = Field(
        gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    alcanzado_en: datetime | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("alcanzado_en")
    @classmethod
    def asegurar_alcanzado_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class MovimientoAhorroRespaldoItem(BaseModel):
    id: int = Field(ge=1, le=MAX_SQLITE_ID)
    ahorro_id: int = Field(ge=1, le=MAX_SQLITE_ID)
    fecha: datetime
    tipo: Literal["DEPOSITO", "RETIRO", "USO_GASTO"]
    monto: Decimal = Field(
        gt=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    motivo: str = Field(min_length=1, max_length=255)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class ConfiguracionIARespaldoItem(BaseModel):
    activa: bool
    proveedor: ProveedorIALiteral
    modelo: str = Field(min_length=1, max_length=100)
    url_base: str | None = Field(default=None, max_length=255)
    temperatura: Decimal = Field(ge=0, le=2, max_digits=3, decimal_places=2)
    max_tokens: int = Field(ge=64, le=8192)
    contexto_financiero: str = Field(default="", max_length=10000)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("url_base")
    @classmethod
    def validar_url_base(cls, v: str | None) -> str | None:
        return validar_url_http_opcional(v)


class ConteoRespaldo(BaseModel):
    cuentas: int = Field(ge=0)
    categorias: int = Field(ge=0)
    transacciones: int = Field(ge=0)
    transferencias: int = Field(ge=0)
    presupuestos: int = Field(ge=0)
    ahorros: int = Field(default=0, ge=0)

    model_config = ConfigDict(extra="forbid")


class MetadataRespaldo(BaseModel):
    formato: Literal["economytracker-backup"] = "economytracker-backup"
    version_esquema: Literal[1, 2, 3] = 3
    alembic_revision: str | None = Field(default=None, max_length=64)
    exportado_en: datetime
    incluye_configuracion_ia: bool
    incluye_preferencias_ui: bool
    checksum_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    conteo: ConteoRespaldo

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("exportado_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class DatosRespaldo(BaseModel):
    cuentas: list[CuentaRespaldoItem]
    categorias: list[CategoriaRespaldoItem]
    transacciones: list[TransaccionRespaldoItem]
    transferencias: list[TransferenciaRespaldoItem]
    presupuestos: list[PresupuestoRespaldoItem]
    ahorros: list[AhorroRespaldoItem] = Field(default_factory=list)
    hitos_ahorro: list[HitoAhorroRespaldoItem] = Field(default_factory=list)
    movimientos_ahorro: list[MovimientoAhorroRespaldoItem] = Field(default_factory=list)
    configuracion_ia: ConfiguracionIARespaldoItem | None = None
    preferencias_ui: PreferenciasUI | None = None

    model_config = ConfigDict(extra="forbid")


class RespaldoCuentaPayload(BaseModel):
    metadata: MetadataRespaldo
    datos: DatosRespaldo

    model_config = ConfigDict(extra="forbid")


class ImportarRespaldoRequest(BaseModel):
    respaldo: RespaldoCuentaPayload
    aplicar_configuracion_ia: bool = True
    aplicar_preferencias_ui: bool = True

    model_config = ConfigDict(extra="forbid")


class ValidacionRespaldoResponse(BaseModel):
    valido: bool
    version_esquema: int
    alembic_revision: str | None
    exportado_en: datetime
    checksum_verificado: bool
    incluye_configuracion_ia: bool
    incluye_preferencias_ui: bool
    conteo: ConteoRespaldo
    patrimonio_total_respaldo: Decimal

    @field_validator("exportado_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime) -> datetime:
        return normalizar_fecha_utc(v)


class ImportacionRespaldoResponse(BaseModel):
    restaurado: bool
    conteo: ConteoRespaldo
    configuracion_ia_aplicada: bool
    preferencias_ui_aplicadas: bool
    respaldo_previo_archivo: str


# ==========================================
# ESQUEMAS PARA DIVISAS Y COTIZACIONES (DOLARAPI)
# ==========================================
OrigenCotizacionLiteral = Literal[
    "en_vivo", "cache_fresco", "cache_offline", "sin_datos"
]


class CotizacionDivisaItem(BaseModel):
    codigo: str = Field(min_length=1, max_length=40)
    casa: str = Field(min_length=1, max_length=40)
    nombre: str = Field(min_length=1, max_length=80)
    moneda: str = Field(min_length=1, max_length=12)
    compra: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    venta: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    brecha_oficial_porcentaje: Decimal | None = None
    fecha_actualizacion: datetime | None = None

    @field_validator("fecha_actualizacion")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class CotizacionIndividualResponse(BaseModel):
    en_linea: bool
    desactualizado: bool
    origen: OrigenCotizacionLiteral
    ultimo_exito_en: datetime | None = None
    detalle_estado: str
    cotizacion: CotizacionDivisaItem

    @field_validator("ultimo_exito_en")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class CotizacionesDivisasResponse(BaseModel):
    disponible: bool
    en_linea: bool
    desactualizado: bool
    origen: OrigenCotizacionLiteral
    consultado_en: datetime
    ultimo_exito_en: datetime | None = None
    detalle_estado: str
    dolares: list[CotizacionDivisaItem]
    monedas: list[CotizacionDivisaItem]

    @field_validator("consultado_en", "ultimo_exito_en")
    @classmethod
    def asegurar_fechas_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


# ==========================================
# ESQUEMAS PARA ACTUALIZACIONES DESDE GITHUB
# ==========================================
REPO_GITHUB_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
RAMA_GIT_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")
COMMIT_SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{7,40}$")


def normalizar_repo_github(v: str) -> str:
    """Valida y normaliza 'owner/repo' o una URL https://github.com/owner/repo(/tree/...)."""
    if not isinstance(v, str):
        raise ValueError("El repositorio debe ser texto.")
    limpio = v.strip()
    if not limpio:
        raise ValueError("El repositorio no puede estar vacío.")

    if "://" in limpio:
        parsed = urlparse(limpio)
        if parsed.scheme != "https" or parsed.netloc.lower() not in (
            "github.com",
            "www.github.com",
        ):
            raise ValueError(
                "Solo se permiten URLs HTTPS de github.com o formato 'owner/repo'."
            )
        if parsed.query or parsed.fragment or parsed.params:
            raise ValueError("La URL de GitHub no debe incluir parámetros ni fragmentos.")
        partes = [p for p in parsed.path.split("/") if p]
        if len(partes) < 2:
            raise ValueError("La URL de GitHub debe incluir usuario y repositorio.")
        owner, repo = partes[0], partes[1]
    else:
        partes = limpio.split("/")
        if len(partes) != 2:
            raise ValueError("Usá el formato 'usuario/repositorio' o una URL de GitHub.")
        owner, repo = partes[0], partes[1]

    if repo.lower().endswith(".git"):
        repo = repo[:-4]

    if owner in (".", "..") or repo in (".", "..") or not owner or not repo:
        raise ValueError("Nombre de usuario o repositorio inválido.")
    if owner.startswith("-") or repo.startswith("-"):
        raise ValueError("Nombre de usuario o repositorio inválido.")

    slug = f"{owner}/{repo}"
    if not REPO_GITHUB_PATTERN.fullmatch(slug):
        raise ValueError("El repositorio contiene caracteres no permitidos.")
    return slug


def validar_rama_git(v: str) -> str:
    """Valida un nombre de rama Git seguro (sin inyección de flags ni traversal)."""
    if not isinstance(v, str):
        raise ValueError("La rama debe ser texto.")
    limpia = v.strip()
    if not limpia:
        raise ValueError("La rama no puede estar vacía.")
    if limpia == "@" or limpia.startswith("-") or limpia.startswith("/") or limpia.endswith("/") or limpia.endswith("."):
        raise ValueError("Nombre de rama Git inválido.")
    if (
        ".." in limpia
        or "//" in limpia
        or "/." in limpia
        or "@{" in limpia
        or "\\" in limpia
        or limpia.endswith(".lock")
    ):
        raise ValueError("Nombre de rama Git inválido.")
    if not RAMA_GIT_PATTERN.fullmatch(limpia):
        raise ValueError("La rama contiene caracteres no permitidos.")
    return limpia


def validar_commit_sha_opcional(v: str | None) -> str | None:
    if v is None:
        return None
    limpio = v.strip().lower()
    if limpio == "":
        return None
    if not COMMIT_SHA_PATTERN.fullmatch(limpio):
        raise ValueError("El hash de commit debe ser hexadecimal de 7 a 40 caracteres.")
    return limpio


class ConfiguracionActualizacion(BaseModel):
    repo: str = "santiquir/Economy-Tracker"
    rama: str = "main"
    chequeo_automatico: bool = True
    intervalo_minutos: int = Field(default=30, ge=5, le=1440)
    commit_omitido: str | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("repo")
    @classmethod
    def _val_repo(cls, v: str) -> str:
        return normalizar_repo_github(v)

    @field_validator("rama")
    @classmethod
    def _val_rama(cls, v: str) -> str:
        return validar_rama_git(v)

    @field_validator("commit_omitido")
    @classmethod
    def _val_commit(cls, v: str | None) -> str | None:
        return validar_commit_sha_opcional(v)


class ConfiguracionActualizacionUpdate(BaseModel):
    repo: str | None = None
    rama: str | None = None
    chequeo_automatico: bool | None = None
    intervalo_minutos: int | None = Field(default=None, ge=5, le=1440)
    commit_omitido: str | None = None

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("repo")
    @classmethod
    def _val_repo(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalizar_repo_github(v)

    @field_validator("rama")
    @classmethod
    def _val_rama(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validar_rama_git(v)

    @field_validator("commit_omitido")
    @classmethod
    def _val_commit(cls, v: str | None) -> str | None:
        return validar_commit_sha_opcional(v)

    @model_validator(mode="after")
    def validar_campos(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        for campo in self.model_fields_set:
            if campo != "commit_omitido" and getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self


class CommitPendienteItem(BaseModel):
    sha: str
    fecha: datetime | None = None
    autor: str
    mensaje: str

    @field_validator("fecha")
    @classmethod
    def asegurar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


EstadoActualizacionLiteral = Literal[
    "actualizado",
    "actualizacion_disponible",
    "requiere_autenticacion",
    "sin_conexion",
    "rama_no_encontrada",
    "entorno_no_git",
    "desactivado",
]


class EstadoActualizacionResponse(BaseModel):
    version_actual: str
    version_remota: str | None = None
    repo: str
    rama: str
    chequeo_automatico: bool
    intervalo_minutos: int
    es_repositorio_git: bool
    token_github_configurado: bool
    cambios_locales_detectados: bool
    archivos_locales_modificados: list[str]
    commit_local: str | None = None
    commit_local_corto: str | None = None
    commit_local_fecha: datetime | None = None
    commit_local_mensaje: str | None = None
    commit_remoto: str | None = None
    commit_remoto_corto: str | None = None
    commit_remoto_fecha: datetime | None = None
    commit_remoto_mensaje: str | None = None
    commits_pendientes: int = 0
    commits_locales_adelantados: int = 0
    actualizacion_disponible: bool = False
    aviso_activo: bool = False
    commit_omitido: str | None = None
    puede_actualizar_automaticamente: bool = False
    estado: EstadoActualizacionLiteral
    detalle: str
    ultima_verificacion: datetime | None = None
    historial_pendiente: list[CommitPendienteItem] = Field(default_factory=list)

    @field_validator("commit_local_fecha", "commit_remoto_fecha", "ultima_verificacion")
    @classmethod
    def asegurar_fechas_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


class AplicarActualizacionRequest(BaseModel):
    guardar_cambios_locales_en_stash: bool = False
    instalar_dependencias: bool = True
    reiniciar_servidor: bool = True

    model_config = ConfigDict(extra="forbid")


class AplicarActualizacionResponse(BaseModel):
    actualizado: bool
    ya_estaba_actualizado: bool
    version_anterior: str
    version_nueva: str
    commit_anterior: str | None = None
    commit_nuevo: str | None = None
    commits_aplicados: int = 0
    respaldo_previo_archivo: str | None = None
    stash_creado: bool = False
    dependencias_actualizadas: bool = False
    migraciones_aplicadas: str | None = None
    reinicio_programado: bool = False
    detalle: str
