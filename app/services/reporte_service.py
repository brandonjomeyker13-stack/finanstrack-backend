"""Reporte de un mes calendario. Las cifras salen de lo anotado, no de un modelo."""

import re
from calendar import monthrange
from datetime import date

from sqlalchemy.orm import Session

from app.core.exceptions import ValidationError
from app.domain.bolsas import NOMBRES
from app.domain.dinero import pesos
from app.models import Usuario
from app.repositories import consultas as repo
from app.schemas.finanzas import LineaReporte, ReporteOut

_MESES = (
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _rango(mes: str) -> tuple[date, date, str]:
    if not re.fullmatch(r"\d{4}-\d{2}", mes or ""):
        raise ValidationError("El mes tiene que ser como 2026-12.")
    anio, numero = int(mes[:4]), int(mes[5:7])
    if not 1 <= numero <= 12:
        raise ValidationError("Ese mes no existe.")
    ultimo = monthrange(anio, numero)[1]
    return date(anio, numero, 1), date(anio, numero, ultimo), f"{_MESES[numero].capitalize()} {anio}"


def consejos_mes(
    ganado: int,
    gastado: int,
    dia: int | None,
    monto_dia: int,
    categoria: str | None,
    monto_categoria: int,
) -> list[str]:
    if ganado == 0 and gastado == 0:
        return ["Este mes no hay ingresos ni gastos anotados."]
    frases: list[str] = []
    if ganado == 0:
        frases.append("Hay gastos y ningún ingreso confirmado. Si entró plata, anótala para ver el mes completo.")
    elif gastado > ganado:
        frases.append(f"Saliste {pesos(gastado - ganado)} por encima de lo que entró.")
    else:
        frases.append(f"Lo que entró alcanzó para los gastos y quedaron {pesos(ganado - gastado)}.")
    if categoria == "Gustos" and gastado > 0 and monto_categoria * 100 // gastado >= 20:
        frases.append("Gustos se llevó una parte grande. Si quieres aflojar, empieza por ahí.")
    elif categoria and monto_categoria > 0:
        frases.append(f"La bolsa que más pesa es {categoria}.")
    if dia and gastado > 0 and monto_dia * 100 // gastado >= 40:
        frases.append(f"El día {dia} concentra buena parte del mes. Mira si fue un solo pago grande.")
    return frases[:3]


def armar(db: Session, usuario: Usuario, mes: str) -> ReporteOut:
    inicio, fin, titulo = _rango(mes)
    ingresos = [f for f in repo.ingresos_entre(db, usuario.id, inicio, fin) if f.estado == "confirmado"]
    gastos = repo.gastos_entre(db, usuario.id, inicio, fin)
    ganado = sum(f.monto for f in ingresos)
    gastado = sum(f.monto for f in gastos)
    por_cat: dict[str, int] = {nombre: 0 for nombre in NOMBRES.values()}
    por_dia: dict[int, int] = {}
    for gasto in gastos:
        por_cat[NOMBRES.get(gasto.categoria, gasto.categoria)] = (
            por_cat.get(NOMBRES.get(gasto.categoria, gasto.categoria), 0) + gasto.monto
        )
        por_dia[gasto.fecha.day] = por_dia.get(gasto.fecha.day, 0) + gasto.monto
    categorias = [LineaReporte(nombre=nombre, monto=monto) for nombre, monto in por_cat.items() if monto > 0]
    categorias.sort(key=lambda linea: linea.monto, reverse=True)
    if por_dia:
        dia, monto_dia = max(por_dia.items(), key=lambda par: par[1])
    else:
        dia, monto_dia = None, 0
    categoria = categorias[0].nombre if categorias else None
    monto_categoria = categorias[0].monto if categorias else 0
    return ReporteOut(
        mes=mes,
        titulo=titulo,
        ganado=ganado,
        gastado=gastado,
        diferencia=ganado - gastado,
        dia_mayor=dia,
        monto_dia=monto_dia,
        categoria_mayor=categoria,
        monto_categoria=monto_categoria,
        categorias=categorias,
        consejos=consejos_mes(ganado, gastado, dia, monto_dia, categoria, monto_categoria),
    )
