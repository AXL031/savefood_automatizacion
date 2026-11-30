"""Estado del simulador de operación continua (instalación de demostración)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Integer, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base


class EstadoSimulacion(Base):
    __tablename__ = "estado_simulacion"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_estado_simulacion_unico"),
        CheckConstraint("intensidad > 0 AND intensidad <= 5", name="ck_estado_simulacion_intensidad"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pausada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Multiplica la demanda simulada del día (1 = la del pronóstico o la historia).
    intensidad: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, default=Decimal("1.00"))
    ultima_actividad: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Último resultado de cada etapa (preparación, relleno, plan, producción y ventas) para la pantalla.
    datos: Mapped[dict] = mapped_column(JSON, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
