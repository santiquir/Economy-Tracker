# schemas.py
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MES_ANIO_PATTERN = r"^(19\d{2}|2[0-9]\d{2})-(0[1-9]|1[0-2])$"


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

    model_config = ConfigDict(str_strip_whitespace=True)


class CuentaCreate(CuentaBase):
    # Permitimos definir un saldo inicial mayor o igual a 0 al crear la cuenta
    saldo_actual: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2
    )


class CuentaUpdate(UpdateBaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    tipo: str | None = Field(default=None, min_length=1, max_length=50)


class CuentaResponse(CuentaBase):
    id: int
    saldo_actual: Decimal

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

    @field_validator("fecha")
    @classmethod
    def validar_fecha_utc(cls, v: datetime | None) -> datetime | None:
        return normalizar_fecha_utc(v)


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
    saldo_actual: Decimal
    porcentaje_total: Decimal


class TipoCuentaPatrimonioItem(BaseModel):
    tipo: str
    cantidad_cuentas: int
    saldo_total: Decimal
    porcentaje_total: Decimal


class PatrimonioResponse(BaseModel):
    patrimonio_total: Decimal
    cantidad_cuentas: int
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


class DashboardResponse(BaseModel):
    mes_anio: str
    patrimonio: PatrimonioResponse
    flujo_mensual: FlujoPeriodoResponse
    egresos_por_categoria: DistribucionCategoriasResponse
    presupuestos: ResumenPresupuestosDashboard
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
        default=None, min_length=1, max_length=100, examples=["gemini-2.5-flash"]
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
    logo_icono: str = Field(default="₿", min_length=1, max_length=4)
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
    radio_bordes: int = Field(default=12, ge=0, le=24)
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


class PreferenciasUI(BaseModel):
    preset: Literal["moderno", "tecnologico", "minimalista", "personalizado"] = "moderno"
    modo: Literal["dark", "light"] = "dark"
    marca: MarcaUI
    colores_oscuro: PaletaColoresUI
    colores_claro: PaletaColoresUI
    estilo: EstiloUI
    utilidades: UtilidadesUI

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PreferenciasUIUpdate(BaseModel):
    preset: Literal["moderno", "tecnologico", "minimalista", "personalizado"] | None = None
    modo: Literal["dark", "light"] | None = None
    marca: dict | None = None
    colores_oscuro: dict | None = None
    colores_claro: dict | None = None
    estilo: dict | None = None
    utilidades: dict | None = None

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
