"""Salida durable de avisos críticos hacia el administrador por Telegram o correo."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, BigInteger, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base

CANALES = ("TELEGRAM", "CORREO")
ESTADOS = ("PENDIENTE", "ENVIANDO", "ENVIADA", "FALLIDA", "PENDIENTE_VERIFICACION")


class ConfiguracionNotificacion(Base):
    __tablename__ = "configuracion_notificacion"
    __table_args__ = (CheckConstraint("id = 1", name="ck_configuracion_notificacion_unica"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_habilitado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    correo_habilitado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    correo_destino: Mapped[str | None] = mapped_column(String(254))
    # Prefijos de clave de aviso que se reenvían (ver servicio.TIPOS).
    tipos: Mapped[list] = mapped_column(JSON, nullable=False)
    # Solo se reenvían avisos posteriores a este id: activar no inunda con el historial.
    desde_aviso_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class NotificacionExterna(Base):
    __tablename__ = "notificacion_externa"
    __table_args__ = (
        UniqueConstraint("aviso_id", "canal", name="uq_notificacion_aviso_canal"),
        CheckConstraint("canal in ('TELEGRAM', 'CORREO')", name="ck_notificacion_canal"),
        CheckConstraint("estado in ('PENDIENTE', 'ENVIANDO', 'ENVIADA', 'FALLIDA', 'PENDIENTE_VERIFICACION')",
                        name="ck_notificacion_estado"),
        CheckConstraint("intentos >= 0", name="ck_notificacion_intentos"),
        Index("ix_notificacion_pendiente", "estado", "proximo_intento"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    aviso_id: Mapped[int] = mapped_column(ForeignKey("aviso_operacion.id", ondelete="RESTRICT"), nullable=False, index=True)
    canal: Mapped[str] = mapped_column(String(12), nullable=False)
    destino: Mapped[str] = mapped_column(String(254), nullable=False)
    texto: Mapped[str] = mapped_column(String(4000), nullable=False)
    estado: Mapped[str] = mapped_column(String(24), nullable=False)
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    proximo_intento: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    ultimo_error: Mapped[str | None] = mapped_column(String(300))
    detalle: Mapped[dict] = mapped_column(JSON, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
