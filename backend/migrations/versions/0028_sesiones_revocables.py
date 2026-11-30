"""Revocación de sesiones en servidor para administradores y clientes de la tienda (FUN-007).

Un token cuyo `iat` es anterior a `sesiones_validas_desde` deja de ser aceptado. Cerrar sesión
fija esa marca. Aditiva y nullable: las filas existentes conservan sus sesiones.

Revision ID: 0028_sesiones_revocables
Revises: 0027_simulacion_demo
"""
from alembic import op
import sqlalchemy as sa

revision = "0028_sesiones_revocables"
down_revision = "0027_simulacion_demo"
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table("usuario") as tabla:
        tabla.add_column(sa.Column("sesiones_validas_desde", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("cliente") as tabla:
        tabla.add_column(sa.Column("sesiones_validas_desde", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table("cliente") as tabla:
        tabla.drop_column("sesiones_validas_desde")
    with op.batch_alter_table("usuario") as tabla:
        tabla.drop_column("sesiones_validas_desde")
