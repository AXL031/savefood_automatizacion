"""Merma real: movimiento MERMA y registro auditable de bajas por vencimiento o daño.

Revision ID: 0025_desperdicio_merma
Revises: 0024_comercio_tienda
"""
from alembic import op
import sqlalchemy as sa

revision = '0025_desperdicio_merma'
down_revision = '0024_comercio_tienda'
branch_labels = depends_on = None

TIPOS_ANTERIORES = "tipo in ('APERTURA', 'AJUSTE', 'RECEPCION', 'VENTA', 'ANULA_VENTA', 'ENTRADA', 'PRODUCCION')"
TIPOS = "tipo in ('APERTURA', 'AJUSTE', 'RECEPCION', 'VENTA', 'ANULA_VENTA', 'ENTRADA', 'PRODUCCION', 'MERMA')"
ITEM = ("(tipo_item = 'PRODUCTO' AND lote_producto_id IS NOT NULL AND producto_id IS NOT NULL "
        "AND lote_ingrediente_id IS NULL AND ingrediente_id IS NULL) OR "
        "(tipo_item = 'INGREDIENTE' AND lote_ingrediente_id IS NOT NULL AND ingrediente_id IS NOT NULL "
        "AND lote_producto_id IS NULL AND producto_id IS NULL)")


def upgrade():
    with op.batch_alter_table('movimiento_inventario') as b:
        b.drop_constraint('ck_movimiento_inventario_tipo', type_='check')
        b.create_check_constraint('ck_movimiento_inventario_tipo', TIPOS)
        b.create_check_constraint('ck_movimiento_merma_salida', "tipo <> 'MERMA' OR delta < 0")
    op.create_table(
        'registro_merma',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('clave', sa.String(160), nullable=False, unique=True),
        sa.Column('huella', sa.String(64), nullable=False),
        sa.Column('origen', sa.String(12), nullable=False),
        sa.Column('causa', sa.String(12), nullable=False),
        sa.Column('tipo_item', sa.String(12), nullable=False),
        sa.Column('producto_id', sa.Integer(), sa.ForeignKey('producto.id', ondelete='RESTRICT')),
        sa.Column('ingrediente_id', sa.Integer(), sa.ForeignKey('ingrediente.id', ondelete='RESTRICT')),
        sa.Column('lote_producto_id', sa.Integer(), sa.ForeignKey('lote_producto.id', ondelete='RESTRICT')),
        sa.Column('lote_ingrediente_id', sa.Integer(), sa.ForeignKey('lote_ingrediente.id', ondelete='RESTRICT')),
        sa.Column('cantidad', sa.Numeric(14, 3), nullable=False),
        sa.Column('valor_estimado', sa.Numeric(12, 2)),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimiento_inventario.id', ondelete='RESTRICT'),
                  nullable=False, unique=True),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuario.id', ondelete='RESTRICT')),
        sa.Column('motivo', sa.String(300), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("origen in ('AUTOMATICA', 'MANUAL')", name='ck_registro_merma_origen'),
        sa.CheckConstraint("causa in ('VENCIMIENTO', 'DANO', 'CALIDAD', 'OTRO')", name='ck_registro_merma_causa'),
        sa.CheckConstraint(ITEM, name='ck_registro_merma_item'),
        sa.CheckConstraint('cantidad > 0', name='ck_registro_merma_cantidad'),
        sa.CheckConstraint('valor_estimado IS NULL OR valor_estimado >= 0', name='ck_registro_merma_valor'),
        sa.CheckConstraint('length(trim(motivo)) > 0', name='ck_registro_merma_motivo'),
    )
    op.create_index('ix_registro_merma_fecha', 'registro_merma', ['fecha', 'id'])
    for columna in ('producto_id', 'ingrediente_id', 'lote_producto_id', 'lote_ingrediente_id', 'usuario_id'):
        op.create_index(f'ix_registro_merma_{columna}', 'registro_merma', [columna])


def downgrade():
    c = op.get_bind()
    if c.execute(sa.text('SELECT count(*) FROM registro_merma')).scalar() or \
            c.execute(sa.text("SELECT count(*) FROM movimiento_inventario WHERE tipo = 'MERMA'")).scalar():
        raise RuntimeError('Conservar la merma registrada: no se elimina esta revisión con bajas de stock.')
    op.drop_table('registro_merma')
    with op.batch_alter_table('movimiento_inventario') as b:
        b.drop_constraint('ck_movimiento_merma_salida', type_='check')
        b.drop_constraint('ck_movimiento_inventario_tipo', type_='check')
        b.create_check_constraint('ck_movimiento_inventario_tipo', TIPOS_ANTERIORES)
