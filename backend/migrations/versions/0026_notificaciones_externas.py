"""Avisos externos al administrador: configuración y salida durable de envíos.

Revision ID: 0026_notificaciones_externas
Revises: 0025_desperdicio_merma
"""
from alembic import op
import sqlalchemy as sa

revision = '0026_notificaciones_externas'
down_revision = '0025_desperdicio_merma'
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        'configuracion_notificacion',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('telegram_habilitado', sa.Boolean(), nullable=False),
        sa.Column('telegram_chat_id', sa.String(64)),
        sa.Column('correo_habilitado', sa.Boolean(), nullable=False),
        sa.Column('correo_destino', sa.String(254)),
        sa.Column('tipos', sa.JSON(), nullable=False),
        sa.Column('desde_aviso_id', sa.Integer(), nullable=False),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_configuracion_notificacion_unica'),
    )
    op.create_table(
        'notificacion_externa',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('aviso_id', sa.Integer(), sa.ForeignKey('aviso_operacion.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('canal', sa.String(12), nullable=False),
        sa.Column('destino', sa.String(254), nullable=False),
        sa.Column('texto', sa.String(4000), nullable=False),
        sa.Column('estado', sa.String(24), nullable=False),
        sa.Column('intentos', sa.Integer(), nullable=False),
        sa.Column('proximo_intento', sa.DateTime(timezone=True), nullable=False),
        sa.Column('message_id', sa.BigInteger()),
        sa.Column('ultimo_error', sa.String(300)),
        sa.Column('detalle', sa.JSON(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('enviado_en', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('aviso_id', 'canal', name='uq_notificacion_aviso_canal'),
        sa.CheckConstraint("canal in ('TELEGRAM', 'CORREO')", name='ck_notificacion_canal'),
        sa.CheckConstraint("estado in ('PENDIENTE', 'ENVIANDO', 'ENVIADA', 'FALLIDA', 'PENDIENTE_VERIFICACION')",
                           name='ck_notificacion_estado'),
        sa.CheckConstraint('intentos >= 0', name='ck_notificacion_intentos'),
    )
    op.create_index('ix_notificacion_externa_aviso_id', 'notificacion_externa', ['aviso_id'])
    op.create_index('ix_notificacion_pendiente', 'notificacion_externa', ['estado', 'proximo_intento'])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT count(*) FROM notificacion_externa WHERE estado <> 'PENDIENTE'")).scalar():
        raise RuntimeError('Conservar la evidencia de envíos externos: no se elimina esta revisión con envíos realizados.')
    op.drop_table('notificacion_externa')
    op.drop_table('configuracion_notificacion')
