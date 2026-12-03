"""Las carteras guardan su fecha aunque la base no tenga valor por defecto."""

import sqlalchemy as sa
from alembic import op

revision = "0006_fechas_carteras"
down_revision = "0005_carteras"
branch_labels = None
depends_on = None


def _poner_defecto(tabla: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if tabla not in inspector.get_table_names():
        return
    for columna in ("created_at", "updated_at"):
        op.alter_column(tabla, columna, server_default=sa.text("now()"))


def upgrade() -> None:
    _poner_defecto("carteras")
    _poner_defecto("movimientos_cartera")


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for tabla in ("movimientos_cartera", "carteras"):
        if tabla not in inspector.get_table_names():
            continue
        for columna in ("created_at", "updated_at"):
            op.alter_column(tabla, columna, server_default=None)
