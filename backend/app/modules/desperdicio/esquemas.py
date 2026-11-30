"""Entradas HTTP de la merma manual."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RegistrarMerma(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clave_idempotencia: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    tipo_item: Literal["PRODUCTO", "INGREDIENTE"]
    lote_id: int = Field(gt=0)
    cantidad: Decimal = Field(gt=0, le=1000000, max_digits=14, decimal_places=3)
    causa: Literal["DANO", "CALIDAD", "VENCIMIENTO", "OTRO"]
    motivo: str = Field(min_length=3, max_length=280)
