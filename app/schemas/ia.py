from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.finanzas import GastoIn, IngresoIn, MovimientoCarteraIn


class IaTextoIn(BaseModel):
    texto: str = Field(min_length=2, max_length=500)


class IaOut(BaseModel):
    intencion: Literal["gasto", "ingreso", "cartera", "respuesta"]
    frase: str
    se_puede_guardar: bool
    nivel: str | None = None
    gasto: GastoIn | None = None
    ingreso: IngresoIn | None = None
    movimiento: MovimientoCarteraIn | None = None
