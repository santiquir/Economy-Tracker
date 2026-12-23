"""Cuentas multimoneda y exclusión opcional del patrimonio.

Revision ID: 0003_cuentas_multimoneda
Revises: 0002_modulo_ahorros
Create Date: 2026-12-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_cuentas_multimoneda"
down_revision: Union[str, Sequence[str], None] = "0002_modulo_ahorros"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columnas_cuentas() -> set[str]:
    return {col["name"] for col in sa.inspect(op.get_bind()).get_columns("cuentas")}


def upgrade() -> None:
    cols = _columnas_cuentas()
    if "moneda" not in cols:
        op.add_column(
            "cuentas",
            sa.Column(
                "moneda",
                sa.String(length=10),
                sa.CheckConstraint(
                    "moneda IN ('ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU')",
                    name="check_cuenta_moneda",
                ),
                nullable=False,
                server_default="ARS",
            ),
        )
    if "referencia_cotizacion" not in cols:
        op.add_column(
            "cuentas",
            sa.Column("referencia_cotizacion", sa.String(length=30), nullable=True),
        )
    if "incluir_en_patrimonio" not in cols:
        op.add_column(
            "cuentas",
            sa.Column(
                "incluir_en_patrimonio",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("1"),
            ),
        )


def downgrade() -> None:
    cols = _columnas_cuentas()
    for col in ("incluir_en_patrimonio", "referencia_cotizacion", "moneda"):
        if col in cols:
            op.drop_column("cuentas", col)
