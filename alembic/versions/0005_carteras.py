"""Carteras administrativas: saldo inicial, entradas, salidas y transferencias."""

import sqlalchemy as sa
from alembic import op

revision = "0005_carteras"
down_revision = "0004_clave_propia"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tablas = set(inspector.get_table_names())
    if "carteras" not in tablas:
        op.create_table(
            "carteras",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
            sa.Column("nombre", sa.String(length=80), nullable=False),
            sa.Column("saldo_inicial", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_carteras_usuario_id", "carteras", ["usuario_id"])
    if "movimientos_cartera" not in tablas:
        op.create_table(
            "movimientos_cartera",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
            sa.Column("cartera_id", sa.String(length=36), sa.ForeignKey("carteras.id", ondelete="CASCADE"), nullable=False),
            sa.Column("destino_id", sa.String(length=36), sa.ForeignKey("carteras.id", ondelete="CASCADE"), nullable=True),
            sa.Column("tipo", sa.String(length=15), nullable=False),
            sa.Column("monto", sa.BigInteger(), nullable=False),
            sa.Column("fecha", sa.Date(), nullable=False),
            sa.Column("descripcion", sa.String(length=80), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_movimientos_cartera_usuario_id", "movimientos_cartera", ["usuario_id"])
        op.create_index("ix_movimientos_cartera_cartera_id", "movimientos_cartera", ["cartera_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tablas = set(inspector.get_table_names())
    if "movimientos_cartera" in tablas:
        op.drop_table("movimientos_cartera")
    if "carteras" in tablas:
        op.drop_table("carteras")
