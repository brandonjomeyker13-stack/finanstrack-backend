"""Confirma el ID token que entrega el botón de Google en el front.

No usa el client secret: el token se firma con las claves públicas de Google
y aquí solo se comprueba la firma, la audiencia y que el correo esté verificado.
"""

from functools import lru_cache

import jwt
from jwt import PyJWKClient
from jwt.exceptions import ExpiredSignatureError, InvalidAudienceError, PyJWKClientError, PyJWTError

from app.core.exceptions import UnauthorizedError

_CERTS = "https://www.googleapis.com/oauth2/v3/certs"


@lru_cache
def _claves() -> PyJWKClient:
    return PyJWKClient(_CERTS)


def verificar_id_token(token: str, client_id: str) -> dict:
    try:
        firma = _claves().get_signing_key_from_jwt(token)
        datos = jwt.decode(
            token,
            firma.key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=["accounts.google.com", "https://accounts.google.com"],
            leeway=30,
        )
    except InvalidAudienceError:
        raise UnauthorizedError(
            "El Client ID del servidor no es el mismo del botón de Google."
        ) from None
    except ExpiredSignatureError:
        raise UnauthorizedError("La sesión de Google venció. Vuelve a pulsar el botón.") from None
    except PyJWKClientError:
        raise UnauthorizedError("No pude confirmar la cuenta de Google.") from None
    except PyJWTError:
        raise UnauthorizedError("Google no reconoció esa sesión.") from None
    except Exception:
        raise UnauthorizedError("No pude confirmar la cuenta de Google.") from None

    email = datos.get("email")
    sub = datos.get("sub")
    if not isinstance(email, str) or not email.strip() or not isinstance(sub, str) or not sub:
        raise UnauthorizedError("Google no entregó el correo.")
    if datos.get("email_verified") is not True:
        raise UnauthorizedError("Ese correo de Google no está verificado.")
    return datos
