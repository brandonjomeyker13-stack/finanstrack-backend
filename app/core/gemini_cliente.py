"""Llama a Gemini para Nomi y le pide un JSON. No guarda plata ni inventa cifras."""

import base64
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings
from app.core.exceptions import ValidationError

_PROMPT = """Eres Nomi, el oído de Finanstrack, una app de plata en pesos colombianos.
Devuelve SOLO un JSON, sin markdown, con estas claves:
intencion, monto, descripcion, categoria, fecha, cartera, destino, tipo, meta, aporte, mes.
intencion es una de: gasto, ingreso, cartera, resumen, pregunta, no_entendi, fuera.
categoria, si es gasto, es una de: obligatorio, deuda_extra, variable, gustos, colchon.
  variable = gasto necesario del día a día (almuerzo, comida, mercado, bus, transporte). No es un gusto.
  variable también si el recibo cambia: luz, agua, gas, internet. Eso es un gasto variable, no el arriendo.
  gustos = cine, ropa, bar, salidas, antojos. Nunca comida del día.
  obligatorio = solo lo fijo: arriendo o administración.
  deuda_extra = cuota o abono de una deuda o tarjeta.
  colchon = guardar en el colchón.
tipo, si es cartera, es entrada, salida o transferencia.
monto y aporte son enteros en pesos, sin puntos ni centavos. null si no hay número.
fecha y mes son YYYY-MM-DD y YYYY-MM, o null.
cartera y destino son nombres de la lista de carteras, o null.
meta es un nombre de la lista de metas, o null.
No calcules si alcanza ni cuánto queda: eso lo hace la app.
Si es una pregunta sobre el mes, el plan o una meta, intencion es pregunta o resumen.
Si es de plata pero falta el monto o no se entiende, intencion es no_entendi.
Si no es de plata (chistes, clima, tareas, noticias, recetas u otra cosa), intencion es fuera.
No contestes ese tema.
"""


def _url() -> str:
    modelo = settings.GEMINI_MODEL.strip() or "gemini-3.5-flash-lite"
    return (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{modelo}:generateContent?key={settings.GEMINI_API_KEY.strip()}"
    )


def _pedir(partes: list[dict]) -> dict:
    if not settings.GEMINI_API_KEY.strip():
        raise ValidationError("Nomi todavía no está configurada en el servidor.")
    cuerpo = {
        "contents": [{"role": "user", "parts": [{"text": _PROMPT}, *partes]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    solicitud = Request(
        _url(),
        data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(solicitud, timeout=25) as respuesta:
            payload = json.loads(respuesta.read().decode())
    except HTTPError as error:
        raise ValidationError("Nomi no pudo entender eso. Inténtalo otra vez.") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise ValidationError("No pude hablar con Nomi. Inténtalo en un momento.") from error
    return _json_de(payload)


def entender_texto(texto: str, hechos: str) -> dict:
    return _pedir([{"text": f"Datos de la persona, solo para nombrar:\n{hechos}\n\nDijo: {texto}"}])


def entender_audio(audio: bytes, mime: str, hechos: str) -> dict:
    if not audio:
        raise ValidationError("No llegó el audio.")
    if len(audio) > 4_000_000:
        raise ValidationError("El audio es muy largo. Di una frase corta.")
    return _pedir(
        [
            {"text": f"Datos de la persona, solo para nombrar:\n{hechos}\n\nEscucha el audio y clasifícalo."},
            {"inline_data": {"mime_type": mime or "audio/webm", "data": base64.b64encode(audio).decode()}},
        ]
    )


def _json_de(payload: dict) -> dict:
    try:
        partes = payload["candidates"][0]["content"]["parts"]
        texto = "".join(parte.get("text", "") for parte in partes).strip()
    except (KeyError, IndexError, TypeError) as error:
        raise ValidationError("Nomi no devolvió una respuesta usable.") from error
    if texto.startswith("```"):
        texto = texto.strip("`")
        texto = texto.removeprefix("json").strip()
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValidationError("Nomi no devolvió una respuesta usable.") from error
    if not isinstance(datos, dict):
        raise ValidationError("Nomi no devolvió una respuesta usable.")
    return datos
