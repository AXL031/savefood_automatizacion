"""Estado del simulador de operación continua para la instalación de demostración.

Revision ID: 0027_simulacion_demo
Revises: 0026_notificaciones_externas
"""
from alembic import op
import sqlalchemy as sa

revision = "0027_simulacion_demo"
down_revision = "0026_notificaciones_externas"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "estado_simulacion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pausada", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("intensidad", sa.Numeric(4, 2), nullable=False, server_default=sa.text("1.00")),
        sa.Column("ultima_actividad", sa.DateTime(timezone=True)),
        sa.Column("datos", sa.JSON(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_estado_simulacion_unico"),
        sa.CheckConstraint("intensidad > 0 AND intensidad <= 5", name="ck_estado_simulacion_intensidad"),
    )
    op.execute(
        sa.text(
            "INSERT INTO estado_simulacion (id, pausada, intensidad, datos) "
            "VALUES (1, false, 1.00, '{}')"
        )
    )


def downgrade():
    op.drop_table("estado_simulacion")
