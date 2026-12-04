"""Elige la bolsa a partir de lo que la persona dijo. No toca plata."""

import re
import unicodedata

from app.domain.bolsas import BOLSAS

_SERVICIO = ("luz", "energia", "electricidad", "acueducto", "agua", "internet", "wifi", "celular", "telefono", "gas")
_NECESARIO = (
    "almuerzo",
    "desayuno",
    "cena",
    "comida",
    "mercado",
    "supermercado",
    "corrientazo",
    "transporte",
    "bus",
    "taxi",
    "gasolina",
    "uber",
    "farmacia",
    "drogueria",
    "medicina",
    "panaderia",
)
_GUSTO = ("cine", "ropa", "bar", "cerveza", "rumba", "netflix", "juego", "helado", "concierto", "antojo")
_DEUDA = ("prestamo", "deuda", "tarjeta")
_CUENTA = ("arriendo", "arrendamiento", "administracion", "canon")
_COLCHON = ("colchon",)


def _plano(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in base if unicodedata.category(c) != "Mn")


def _tokens(texto: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", _plano(texto)))


def _tiene(texto: str, palabras: tuple[str, ...]) -> bool:
    tokens = _tokens(texto)
    return any(palabra in tokens for palabra in palabras)


def es_servicio(texto: str) -> bool:
    tokens = _tokens(texto)
    if "gasolina" in tokens:
        tokens = tokens - {"gas"}
    return any(palabra in tokens for palabra in _SERVICIO)


def clasificar(texto: str) -> str | None:
    """Devuelve una bolsa si la frase es clara. None si hay que dejar la de Nomi."""
    if _tiene(texto, _COLCHON):
        return "colchon"
    if es_servicio(texto):
        return "variable"
    if _tiene(texto, _DEUDA):
        return "deuda_extra"
    if _tiene(texto, _CUENTA):
        return "obligatorio"
    if _tiene(texto, _NECESARIO):
        return "variable"
    if _tiene(texto, _GUSTO):
        return "gustos"
    return None


def etiqueta(categoria: str, descripcion: str) -> str:
    if categoria not in BOLSAS:
        categoria = "variable"
    if categoria == "variable" and es_servicio(descripcion):
        return "gastos variables"
    if categoria == "variable":
        return "gasto necesario"
    return {
        "obligatorio": "Cuentas",
        "deuda_extra": "Deudas",
        "gustos": "Gustos",
        "colchon": "Colchón",
    }[categoria]
