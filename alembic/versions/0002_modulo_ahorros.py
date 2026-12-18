"""Módulo de ahorros (metas, hitos y movimientos de ahorro).

Revision ID: 0002_modulo_ahorros
Revises: 0001_esquema_inicial
Create Date: 2026-12-14 16:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_modulo_ahorros"
down_revision: Union[str, Sequence[str], None] = "0001_esquema_inicial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ahorros",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("descripcion", sa.String(length=255), nullable=False),
        sa.Column("icono", sa.String(length=16), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("monto_objetivo", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("monto_actual", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("monto_actual >= 0", name="check_ahorro_monto_no_negativo"),
        sa.CheckConstraint(
            "monto_objetivo IS NULL OR monto_objetivo > 0",
            name="check_ahorro_objetivo_positivo",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre", name="uq_ahorro_nombre"),
    )
    op.create_index(op.f("ix_ahorros_id"), "ahorros", ["id"], unique=False)

    op.create_table(
        "hitos_ahorro",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ahorro_id", sa.Integer(), nullable=False),
        sa.Column("titulo", sa.String(length=100), nullable=False),
        sa.Column("monto_hito", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("alcanzado_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("monto_hito > 0", name="check_hito_monto_positivo"),
        sa.ForeignKeyConstraint(["ahorro_id"], ["ahorros.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_hitos_ahorro_ahorro_id"),
        "hitos_ahorro",
        ["ahorro_id"],
        unique=False,
    )
    op.create_index(op.f("ix_hitos_ahorro_id"), "hitos_ahorro", ["id"], unique=False)

    op.create_table(
        "movimientos_ahorro",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ahorro_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("monto", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("motivo", sa.String(length=255), nullable=False),
        sa.CheckConstraint("monto > 0", name="check_movimiento_ahorro_positivo"),
        sa.CheckConstraint(
            "tipo IN ('DEPOSITO', 'RETIRO', 'USO_GASTO')",
            name="check_movimiento_ahorro_tipo",
        ),
        sa.ForeignKeyConstraint(["ahorro_id"], ["ahorros.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_movimientos_ahorro_ahorro_id"),
        "movimientos_ahorro",
        ["ahorro_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_movimientos_ahorro_id"),
        "movimientos_ahorro",
        ["id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_movimientos_ahorro_id"), table_name="movimientos_ahorro")
    op.drop_index(
        op.f("ix_movimientos_ahorro_ahorro_id"), table_name="movimientos_ahorro"
    )
    op.drop_table("movimientos_ahorro")

    op.drop_index(op.f("ix_hitos_ahorro_id"), table_name="hitos_ahorro")
    op.drop_index(op.f("ix_hitos_ahorro_ahorro_id"), table_name="hitos_ahorro")
    op.drop_table("hitos_ahorro")

    op.drop_index(op.f("ix_ahorros_id"), table_name="ahorros")
    op.drop_table("ahorros")
