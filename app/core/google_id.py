"""Confirma el ID token que entrega el botón de Google en el front.

No usa el client secret: el token se firma con las claves públicas de Google
y aquí solo se comprueba la firma, la audiencia y que el correo esté verificado.
El Client ID vale con o sin `.apps.googleusercontent.com`.
"""

import json
from functools import lru_cache
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

import jwt
from jwt import PyJWKClient
from jwt.exceptions import ExpiredSignatureError, InvalidAudienceError, PyJWKClientError, PyJWTError

from app.core.exceptions import UnauthorizedError

_CERTS = "https://www.googleapis.com/oauth2/v3/certs"
_SUFIJO = ".apps.googleusercontent.com"
_TOKENINFO = "https://oauth2.googleapis.com/tokeninfo?id_token="


@lru_cache
def _claves() -> PyJWKClient:
    return PyJWKClient(_CERTS)


def normalizar_client_id(valor: str) -> str:
    limpio = valor.strip().strip('"').strip("'")
    if not limpio or limpio.endswith(_SUFIJO):
        return limpio
    if limpio.count("-") == 1 and " " not in limpio and "/" not in limpio:
        return limpio + _SUFIJO
    return limpio


def _audiencias(client_id: str) -> list[str]:
    crudo = client_id.strip().strip('"').strip("'")
    completo = normalizar_client_id(crudo)
    lista: list[str] = []
    for item in (completo, crudo):
        if item and item not in lista:
            lista.append(item)
    return lista


def _correo_verificado(datos: dict) -> bool:
    marca = datos.get("email_verified")
    return marca is True or marca == "true"


def _exigir_correo(datos: dict) -> dict:
    email = datos.get("email")
    sub = datos.get("sub")
    if not isinstance(email, str) or not email.strip() or not isinstance(sub, str) or not sub:
        raise UnauthorizedError("Google no entregó el correo.")
    if not _correo_verificado(datos):
        raise UnauthorizedError("Ese correo de Google no está verificado.")
    return datos


def _decodificar(token: str, audiencia: str) -> dict:
    firma = _claves().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        firma.key,
        algorithms=["RS256"],
        audience=audiencia,
        issuer=["accounts.google.com", "https://accounts.google.com"],
        leeway=30,
    )


def _por_tokeninfo(token: str, esperado: str) -> dict:
    url = _TOKENINFO + quote(token, safe="")
    try:
        with urlopen(url, timeout=8) as respuesta:
            datos = json.loads(respuesta.read().decode())
    except (OSError, URLError, ValueError, json.JSONDecodeError):
        raise UnauthorizedError("Google no reconoció esa sesión.") from None
    if not isinstance(datos, dict):
        raise UnauthorizedError("Google no reconoció esa sesión.")
    aud = str(datos.get("aud") or "")
    if normalizar_client_id(aud) != esperado:
        raise UnauthorizedError("El Client ID del servidor no es el mismo del botón de Google.")
    return datos


def verificar_id_token(token: str, client_id: str) -> dict:
    esperado = normalizar_client_id(client_id)
    audiencia_distinta = False
    for audiencia in _audiencias(client_id):
        try:
            return _exigir_correo(_decodificar(token, audiencia))
        except InvalidAudienceError:
            audiencia_distinta = True
        except ExpiredSignatureError:
            raise UnauthorizedError("La sesión de Google venció. Vuelve a pulsar el botón.") from None
        except (PyJWKClientError, PyJWTError, OSError):
            return _exigir_correo(_por_tokeninfo(token, esperado))
        except UnauthorizedError:
            raise
        except Exception:
            return _exigir_correo(_por_tokeninfo(token, esperado))
    if audiencia_distinta:
        raise UnauthorizedError("El Client ID del servidor no es el mismo del botón de Google.")
    raise UnauthorizedError("Google no reconoció esa sesión.")
