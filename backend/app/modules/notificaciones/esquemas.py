"""Entradas HTTP de la configuración de avisos externos."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ConfigurarNotificaciones(BaseModel):
    model_config = ConfigDict(extra="forbid")

    telegram_habilitado: bool
    telegram_chat_id: str | None = Field(None, max_length=64)
    correo_habilitado: bool
    correo_destino: str | None = Field(None, max_length=254)
    tipos: list[str] = Field(max_length=20)


class ProbarCanal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    canal: Literal["TELEGRAM", "CORREO"]


class ConciliarEnvio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entregado: bool
