"""La cuenta de Google marca si todavía falta elegir contraseña.

Quien ya tenía cuenta conserva la suya. Solo las cuentas nuevas de Google
llegan sin contraseña propia y la eligen ya adentro.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_clave_propia"
down_revision = "0003_aporte_unico"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "usuarios" not in inspector.get_table_names():
        return
    columnas = {columna["name"] for columna in inspector.get_columns("usuarios")}
    if "clave_propia" in columnas:
        return
    op.add_column(
        "usuarios",
        sa.Column("clave_propia", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "usuarios" not in inspector.get_table_names():
        return
    columnas = {columna["name"] for columna in inspector.get_columns("usuarios")}
    if "clave_propia" not in columnas:
        return
    op.drop_column("usuarios", "clave_propia")
