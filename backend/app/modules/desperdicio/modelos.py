"""Registro de merma real: unidades que salieron del stock sin venderse.

Cada registro descuenta stock con un `movimiento_inventario` de tipo MERMA en la
misma transacción. El origen distingue la baja automática por vencimiento (regla
ECA ejecutada por Beat) de la baja manual por daño o calidad.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base

ORIGENES = ("AUTOMATICA", "MANUAL")
CAUSAS = ("VENCIMIENTO", "DANO", "CALIDAD", "OTRO")
TIPOS_ITEM = ("PRODUCTO", "INGREDIENTE")


class RegistroMerma(Base):
    __tablename__ = "registro_merma"
    __table_args__ = (
        CheckConstraint("origen in ('AUTOMATICA', 'MANUAL')", name="ck_registro_merma_origen"),
        CheckConstraint("causa in ('VENCIMIENTO', 'DANO', 'CALIDAD', 'OTRO')", name="ck_registro_merma_causa"),
        CheckConstraint(
            "(tipo_item = 'PRODUCTO' AND lote_producto_id IS NOT NULL AND producto_id IS NOT NULL "
            "AND lote_ingrediente_id IS NULL AND ingrediente_id IS NULL) OR "
            "(tipo_item = 'INGREDIENTE' AND lote_ingrediente_id IS NOT NULL AND ingrediente_id IS NOT NULL "
            "AND lote_producto_id IS NULL AND producto_id IS NULL)",
            name="ck_registro_merma_item",
        ),
        CheckConstraint("cantidad > 0", name="ck_registro_merma_cantidad"),
        CheckConstraint("valor_estimado IS NULL OR valor_estimado >= 0", name="ck_registro_merma_valor"),
        CheckConstraint("length(trim(motivo)) > 0", name="ck_registro_merma_motivo"),
        Index("ix_registro_merma_fecha", "fecha", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    huella: Mapped[str] = mapped_column(String(64), nullable=False)
    origen: Mapped[str] = mapped_column(String(12), nullable=False)
    causa: Mapped[str] = mapped_column(String(12), nullable=False)
    tipo_item: Mapped[str] = mapped_column(String(12), nullable=False)
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("producto.id", ondelete="RESTRICT"), index=True)
    ingrediente_id: Mapped[int | None] = mapped_column(ForeignKey("ingrediente.id", ondelete="RESTRICT"), index=True)
    lote_producto_id: Mapped[int | None] = mapped_column(ForeignKey("lote_producto.id", ondelete="RESTRICT"), index=True)
    lote_ingrediente_id: Mapped[int | None] = mapped_column(ForeignKey("lote_ingrediente.id", ondelete="RESTRICT"), index=True)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    # Precio de venta vigente × unidades; solo productos. Los insumos no tienen costo registrado.
    valor_estimado: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    movimiento_id: Mapped[int] = mapped_column(
        ForeignKey("movimiento_inventario.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"), index=True)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
