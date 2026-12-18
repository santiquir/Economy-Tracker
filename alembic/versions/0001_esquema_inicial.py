"""Esquema inicial completo de EconomyTracker (Etapa 1-5).

Revision ID: 0001_esquema_inicial
Revises:
Create Date: 2026-12-14 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_esquema_inicial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cuentas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("tipo", sa.String(length=50), nullable=False),
        sa.Column("saldo_actual", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("saldo_actual >= 0", name="check_saldo_no_negativo"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_index(op.f("ix_cuentas_id"), "cuentas", ["id"], unique=False)

    op.create_table(
        "categorias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre", name="uq_categoria_nombre"),
    )
    op.create_index(op.f("ix_categorias_id"), "categorias", ["id"], unique=False)

    op.create_table(
        "configuracion_ia",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False),
        sa.Column("proveedor", sa.String(length=30), nullable=False),
        sa.Column("modelo", sa.String(length=100), nullable=False),
        sa.Column("url_base", sa.String(length=255), nullable=True),
        sa.Column("temperatura", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column("contexto_financiero", sa.Text(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="check_configuracion_ia_singleton"),
        sa.CheckConstraint(
            "max_tokens >= 64 AND max_tokens <= 8192",
            name="check_configuracion_ia_max_tokens",
        ),
        sa.CheckConstraint(
            "proveedor IN ('gemini', 'openai_compatible', 'ollama')",
            name="check_configuracion_ia_proveedor",
        ),
        sa.CheckConstraint(
            "temperatura >= 0 AND temperatura <= 2",
            name="check_configuracion_ia_temperatura",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "presupuestos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("mes_anio", sa.String(length=7), nullable=False),
        sa.Column("monto_limite", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("categoria_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("monto_limite > 0", name="check_presupuesto_positivo"),
        sa.ForeignKeyConstraint(["categoria_id"], ["categorias.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "categoria_id", "mes_anio", name="uq_presupuesto_categoria_mes"
        ),
    )
    op.create_index(
        op.f("ix_presupuestos_categoria_id"),
        "presupuestos",
        ["categoria_id"],
        unique=False,
    )
    op.create_index(op.f("ix_presupuestos_id"), "presupuestos", ["id"], unique=False)
    op.create_index(
        op.f("ix_presupuestos_mes_anio"), "presupuestos", ["mes_anio"], unique=False
    )

    op.create_table(
        "transacciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("monto", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("motivo", sa.String(length=255), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("categoria_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("monto > 0", name="check_transaccion_positiva"),
        sa.CheckConstraint(
            "tipo IN ('INGRESO', 'EGRESO')", name="check_tipo_transaccion"
        ),
        sa.ForeignKeyConstraint(["categoria_id"], ["categorias.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["cuenta_id"], ["cuentas.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_transacciones_categoria_id"),
        "transacciones",
        ["categoria_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transacciones_cuenta_id"), "transacciones", ["cuenta_id"], unique=False
    )
    op.create_index(op.f("ix_transacciones_id"), "transacciones", ["id"], unique=False)

    op.create_table(
        "transferencias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("monto", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("motivo", sa.String(length=255), nullable=False),
        sa.Column("cuenta_origen_id", sa.Integer(), nullable=False),
        sa.Column("cuenta_destino_id", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "cuenta_origen_id != cuenta_destino_id", name="check_cuentas_diferentes"
        ),
        sa.CheckConstraint("monto > 0", name="check_transferencia_positiva"),
        sa.ForeignKeyConstraint(["cuenta_destino_id"], ["cuentas.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["cuenta_origen_id"], ["cuentas.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_transferencias_cuenta_destino_id"),
        "transferencias",
        ["cuenta_destino_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transferencias_cuenta_origen_id"),
        "transferencias",
        ["cuenta_origen_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transferencias_id"), "transferencias", ["id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_transferencias_id"), table_name="transferencias")
    op.drop_index(op.f("ix_transferencias_cuenta_origen_id"), table_name="transferencias")
    op.drop_index(op.f("ix_transferencias_cuenta_destino_id"), table_name="transferencias")
    op.drop_table("transferencias")

    op.drop_index(op.f("ix_transacciones_id"), table_name="transacciones")
    op.drop_index(op.f("ix_transacciones_cuenta_id"), table_name="transacciones")
    op.drop_index(op.f("ix_transacciones_categoria_id"), table_name="transacciones")
    op.drop_table("transacciones")

    op.drop_index(op.f("ix_presupuestos_mes_anio"), table_name="presupuestos")
    op.drop_index(op.f("ix_presupuestos_id"), table_name="presupuestos")
    op.drop_index(op.f("ix_presupuestos_categoria_id"), table_name="presupuestos")
    op.drop_table("presupuestos")

    op.drop_table("configuracion_ia")

    op.drop_index(op.f("ix_categorias_id"), table_name="categorias")
    op.drop_table("categorias")

    op.drop_index(op.f("ix_cuentas_id"), table_name="cuentas")
    op.drop_table("cuentas")
