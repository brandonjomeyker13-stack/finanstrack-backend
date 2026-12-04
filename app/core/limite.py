"""Tope de peticiones por IP. En pruebas no corre: el entorno es test."""

import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import settings

_VENTANA = 60.0
_MARCAS: dict[str, deque[float]] = defaultdict(deque)
_AUTH = ("/api/v1/auth/login", "/api/v1/auth/registro", "/api/v1/auth/google")


def permitir(clave: str, cupo: int, ahora: float | None = None, ventana: float = _VENTANA) -> bool:
    momento = time.monotonic() if ahora is None else ahora
    marcas = _MARCAS[clave]
    while marcas and momento - marcas[0] > ventana:
        marcas.popleft()
    if len(marcas) >= cupo:
        return False
    marcas.append(momento)
    return True


def _ip(request: Request) -> str:
    enviado = request.headers.get("x-forwarded-for")
    if enviado:
        return enviado.split(",")[0].strip() or "desconocida"
    if request.client is None:
        return "desconocida"
    return request.client.host or "desconocida"


def rechazo(request: Request) -> JSONResponse | None:
    if settings.ENVIRONMENT == "test":
        return None
    ruta = request.url.path
    if request.method == "OPTIONS" or ruta in ("/health", "/listo", "/"):
        return None
    if ruta.startswith("/api/v1/ia"):
        cupo = 12
        cubo = "ia"
    elif ruta in _AUTH:
        cupo = 20
        cubo = ruta
    else:
        cupo = 180
        cubo = "api"
    if permitir(f"{_ip(request)}:{cubo}", cupo):
        return None
    return JSONResponse(
        status_code=429,
        content={"detail": "Vas muy rápido. Espera un momento y vuelve a intentar."},
    )
