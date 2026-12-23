# models.py
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    Integer,
    String,
    Numeric,
    DateTime,
    Text,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Cuenta(Base):
    __tablename__ = "cuentas"

    __table_args__ = (
        CheckConstraint("saldo_actual >= 0", name="check_saldo_no_negativo"),
        CheckConstraint(
            "moneda IN ('ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU')",
            name="check_cuenta_moneda",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)  # Ej: "Efectivo", "Billetera Virtual", "Banco"
    moneda: Mapped[str] = mapped_column(
        String(10), nullable=False, default="ARS", server_default="ARS"
    )
    referencia_cotizacion: Mapped[str | None] = mapped_column(
        String(30), nullable=True, default=None
    )
    incluir_en_patrimonio: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    saldo_actual: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )

    # Relación 1:N -> Una cuenta tiene muchas transacciones
    transacciones: Mapped[list["Transaccion"]] = relationship(
        back_populates="cuenta",
        passive_deletes=True,
    )

    # Relaciones 1:N -> Transferencias salientes y entrantes
    transferencias_enviadas: Mapped[list["Transferencia"]] = relationship(
        back_populates="cuenta_origen",
        foreign_keys="Transferencia.cuenta_origen_id",
        passive_deletes=True,
    )
    transferencias_recibidas: Mapped[list["Transferencia"]] = relationship(
        back_populates="cuenta_destino",
        foreign_keys="Transferencia.cuenta_destino_id",
        passive_deletes=True,
    )


class Categoria(Base):
    __tablename__ = "categorias"

    __table_args__ = (
        UniqueConstraint("nombre", name="uq_categoria_nombre"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)

    # Una categoría puede clasificar muchas transacciones.
    transacciones: Mapped[list["Transaccion"]] = relationship(
        back_populates="categoria",
        passive_deletes=True,
    )

    # Una categoría puede tener presupuestos en distintos meses.
    presupuestos: Mapped[list["Presupuesto"]] = relationship(
        back_populates="categoria",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Transaccion(Base):
    __tablename__ = "transacciones"

    __table_args__ = (
        CheckConstraint(
            "tipo IN ('INGRESO', 'EGRESO')",
            name="check_tipo_transaccion"
        ),
        CheckConstraint(
            "monto > 0",
            name="check_transaccion_positiva"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # El monto siempre es positivo.
    monto: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    motivo: Mapped[str] = mapped_column(String(255), nullable=False)

    # El tipo determina si el movimiento suma o resta saldo.
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)

    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    categoria_id: Mapped[int] = mapped_column(
        ForeignKey("categorias.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    cuenta: Mapped["Cuenta"] = relationship(
        back_populates="transacciones"
    )

    categoria: Mapped["Categoria"] = relationship(
        back_populates="transacciones"
    )


class Presupuesto(Base):
    __tablename__ = "presupuestos"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    mes_anio: Mapped[str] = mapped_column(
        String(7), nullable=False, index=True
    )  # Formato estándar ISO "YYYY-MM", ej: "2026-10"
    monto_limite: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    __table_args__ = (
        UniqueConstraint(
            "categoria_id",
            "mes_anio",
            name="uq_presupuesto_categoria_mes"
        ),
        CheckConstraint(
            "monto_limite > 0",
            name="check_presupuesto_positivo"
        ),
    )
    # Clave Foránea hacia Categoría
    categoria_id: Mapped[int] = mapped_column(
        ForeignKey("categorias.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Relación ORM
    categoria: Mapped["Categoria"] = relationship(back_populates="presupuestos")


class ConfiguracionIA(Base):
    __tablename__ = "configuracion_ia"

    __table_args__ = (
        CheckConstraint("id = 1", name="check_configuracion_ia_singleton"),
        CheckConstraint(
            "proveedor IN ('gemini', 'openai_compatible', 'ollama')",
            name="check_configuracion_ia_proveedor",
        ),
        CheckConstraint(
            "temperatura >= 0 AND temperatura <= 2",
            name="check_configuracion_ia_temperatura",
        ),
        CheckConstraint(
            "max_tokens >= 64 AND max_tokens <= 8192",
            name="check_configuracion_ia_max_tokens",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    proveedor: Mapped[str] = mapped_column(
        String(30), nullable=False, default="gemini"
    )
    modelo: Mapped[str] = mapped_column(
        String(100), nullable=False, default="gemini-3.5-flash-lite"
    )
    url_base: Mapped[str | None] = mapped_column(
        String(255), nullable=True, default=None
    )
    temperatura: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0.30")
    )
    max_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1024
    )
    contexto_financiero: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class Transferencia(Base):
    __tablename__ = "transferencias"

    __table_args__ = (
        CheckConstraint(
            "monto > 0",
            name="check_transferencia_positiva"
        ),
        CheckConstraint(
            "cuenta_origen_id != cuenta_destino_id",
            name="check_cuentas_diferentes"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    monto: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    motivo: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    cuenta_origen_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    cuenta_destino_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    cuenta_origen: Mapped["Cuenta"] = relationship(
        back_populates="transferencias_enviadas",
        foreign_keys=[cuenta_origen_id],
    )

    cuenta_destino: Mapped["Cuenta"] = relationship(
        back_populates="transferencias_recibidas",
        foreign_keys=[cuenta_destino_id],
    )


class Ahorro(Base):
    __tablename__ = "ahorros"

    __table_args__ = (
        UniqueConstraint("nombre", name="uq_ahorro_nombre"),
        CheckConstraint("monto_actual >= 0", name="check_ahorro_monto_no_negativo"),
        CheckConstraint(
            "monto_objetivo IS NULL OR monto_objetivo > 0",
            name="check_ahorro_objetivo_positivo",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    icono: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#22a06b")
    monto_objetivo: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True, default=None
    )
    monto_actual: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    hitos: Mapped[list["HitoAhorro"]] = relationship(
        back_populates="ahorro",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    movimientos: Mapped[list["MovimientoAhorro"]] = relationship(
        back_populates="ahorro",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class HitoAhorro(Base):
    __tablename__ = "hitos_ahorro"

    __table_args__ = (
        CheckConstraint("monto_hito > 0", name="check_hito_monto_positivo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    ahorro_id: Mapped[int] = mapped_column(
        ForeignKey("ahorros.id", ondelete="CASCADE"), nullable=False, index=True
    )
    titulo: Mapped[str] = mapped_column(String(100), nullable=False)
    monto_hito: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    alcanzado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    ahorro: Mapped["Ahorro"] = relationship(back_populates="hitos")


class MovimientoAhorro(Base):
    __tablename__ = "movimientos_ahorro"

    __table_args__ = (
        CheckConstraint(
            "tipo IN ('DEPOSITO', 'RETIRO', 'USO_GASTO')",
            name="check_movimiento_ahorro_tipo",
        ),
        CheckConstraint("monto > 0", name="check_movimiento_ahorro_positivo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    ahorro_id: Mapped[int] = mapped_column(
        ForeignKey("ahorros.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    motivo: Mapped[str] = mapped_column(String(255), nullable=False)

    ahorro: Mapped["Ahorro"] = relationship(back_populates="movimientos")
