"""Pasa lo que dijo la persona a una propuesta. No escribe en la base."""

import math
from datetime import date

from sqlalchemy.orm import Session

from app.core import gemini_cliente
from app.core.exceptions import ValidationError
from app.core.fechas import hoy as hoy_usuario
from app.domain.bolsas import BOLSAS, NOMBRES
from app.domain.clasificar import clasificar, etiqueta
from app.domain.dinero import pesos
from app.domain.impacto import proyectar
from app.models import Usuario
from app.schemas.finanzas import GastoIn, IngresoIn, MovimientoCarteraIn
from app.services import cartera_service, gasto_service, meta_service, presupuesto_service

def _entera(valor) -> int | None:
    if valor is None or valor is False:
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, str):
        limpio = valor.replace(".", "").replace(",", "").replace("$", "").strip()
        if not limpio.isdigit():
            return None
        valor = int(limpio)
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    if numero <= 0:
        return None
    return numero


def _fecha(valor) -> date | None:
    if not valor or not isinstance(valor, str):
        return None
    try:
        dia = date.fromisoformat(valor[:10])
    except ValueError:
        return None
    if dia > hoy_usuario():
        return None
    return dia


def _nombre(pedido: str | None, opciones: list[str]) -> str | None:
    if not pedido:
        return None
    buscado = pedido.casefold().strip()
    if not buscado:
        return None
    for opcion in opciones:
        propio = opcion.casefold()
        if buscado == propio or buscado in propio or propio in buscado:
            return opcion
    return None


def _hechos_texto(foto, carteras, metas) -> str:
    nombres_c = ", ".join(c.nombre for c in carteras) or "ninguna"
    nombres_m = ", ".join(m.nombre for m in metas) or "ninguna"
    return (
        f"Hoy {hoy_usuario().isoformat()}. "
        f"Disponible {foto.disponible_para_gastar}. Por día {foto.por_dia}. "
        f"Carteras: {nombres_c}. Metas: {nombres_m}."
    )


def _mes_de(gastos, mes: str | None) -> tuple[str, list]:
    elegido = mes if isinstance(mes, str) and len(mes) >= 7 else hoy_usuario().strftime("%Y-%m")
    elegido = elegido[:7]
    return elegido, [g for g in gastos if g.fecha.isoformat().startswith(elegido)]


def frase_resumen(gastos, mes: str | None) -> str:
    elegido, lista = _mes_de(gastos, mes)
    if not lista:
        return f"En {elegido} no hay gastos anotados."
    total = sum(g.monto for g in gastos if g in lista)
    por_cat: dict[str, int] = {}
    por_dia: dict[int, int] = {}
    for gasto in lista:
        por_cat[gasto.categoria] = por_cat.get(gasto.categoria, 0) + gasto.monto
        por_dia[gasto.fecha.day] = por_dia.get(gasto.fecha.day, 0) + gasto.monto
    categoria, monto_cat = max(por_cat.items(), key=lambda par: par[1])
    dia, monto_dia = max(por_dia.items(), key=lambda par: par[1])
    return (
        f"En {elegido} gastaste {pesos(total)}. "
        f"Lo que más pesa es {NOMBRES.get(categoria, categoria)}, {pesos(monto_cat)}. "
        f"El día {dia} fue el más alto, {pesos(monto_dia)}."
    )


def frase_meta(nombre: str, restante: int, aporte: int, disponible: int, por_dia: int, por_dias: bool = False) -> str:
    if aporte <= 0:
        ciclos = "sin un aporte por periodo"
    else:
        veces = math.ceil(restante / aporte) if restante > 0 else 0
        ciclos = f"{veces} periodos apartando {pesos(aporte)}"
    return (
        f"Para {nombre} faltan {pesos(restante)}. {ciclos}. "
        f"Hoy te quedan {pesos(disponible)}"
        + ("" if por_dias else f" y puedes gastar {pesos(por_dia)}")
        + ". "
        "Apartar no mueve la plata: solo dice si cabe."
    )


def _frase_gasto(descripcion: str, monto: int, categoria: str, impacto: str) -> str:
    nombre = etiqueta(categoria, descripcion)
    distinto = " No es un gusto." if nombre == "gasto necesario" else ""
    return f"{descripcion}, {pesos(monto)} en {nombre}.{distinto} {impacto} No se guarda hasta que confirmes."


def proponer(db: Session, usuario: Usuario, crudo: dict):
    from app.schemas.ia import IaOut

    foto = presupuesto_service.ver(db, usuario)
    carteras = cartera_service.listar(db, usuario)
    metas = meta_service.listar(db, usuario)
    gastos = gasto_service.listar(db, usuario, todos=True)
    intencion = str(crudo.get("intencion") or "no_entendi")
    monto = _entera(crudo.get("monto"))
    descripcion = str(crudo.get("descripcion") or "").strip()[:80]
    categoria = crudo.get("categoria") if crudo.get("categoria") in BOLSAS else "variable"
    sugerida = clasificar(descripcion)
    if sugerida:
        categoria = sugerida
    dia = _fecha(crudo.get("fecha"))

    if intencion == "fuera":
        return IaOut(
            intencion="respuesta",
            frase="Solo te ayudo con tus finanzas: gastos, ingresos, carteras y cómo va el mes.",
            se_puede_guardar=False,
        )

    if intencion == "resumen":
        return IaOut(intencion="respuesta", frase=frase_resumen(gastos, crudo.get("mes")), se_puede_guardar=False)

    if intencion == "pregunta":
        meta_nombre = _nombre(crudo.get("meta"), [m.nombre for m in metas])
        meta = next((m for m in metas if m.nombre == meta_nombre), None)
        if meta is None:
            return IaOut(
                intencion="respuesta",
                frase=(
                    f"Te quedan {pesos(foto.disponible_para_gastar)}."
                    if foto.ciclo.frecuencia == "por_dias"
                    else (
                        f"Hoy puedes gastar {pesos(foto.por_dia)}. "
                        f"En total te quedan {pesos(foto.disponible_para_gastar)}."
                    )
                ),
                se_puede_guardar=False,
            )
        aporte = _entera(crudo.get("aporte")) or meta.aporte_por_ciclo
        return IaOut(
            intencion="respuesta",
            frase=frase_meta(
                meta.nombre,
                meta.restante,
                aporte,
                foto.disponible_para_gastar,
                foto.por_dia,
                por_dias=foto.ciclo.frecuencia == "por_dias",
            ),
            se_puede_guardar=False,
        )

    if intencion == "ingreso" and monto and descripcion:
        return IaOut(
            intencion="ingreso",
            frase=f"Anotar un ingreso de {pesos(monto)}: {descripcion}. No se guarda hasta que confirmes.",
            se_puede_guardar=True,
            ingreso=IngresoIn(monto=monto, descripcion=descripcion, fecha=dia, confirmado=True),
        )

    if intencion == "cartera" and monto:
        origen = _nombre(crudo.get("cartera"), [c.nombre for c in carteras])
        if origen is None:
            return IaOut(
                intencion="respuesta",
                frase="No tengo esa cartera. Créala en Carteras y vuelve a decirlo.",
                se_puede_guardar=False,
            )
        tipo = crudo.get("tipo") if crudo.get("tipo") in ("entrada", "salida", "transferencia") else "entrada"
        destino_nombre = _nombre(crudo.get("destino"), [c.nombre for c in carteras])
        cartera = next(c for c in carteras if c.nombre == origen)
        destino = next((c for c in carteras if c.nombre == destino_nombre), None)
        if tipo == "transferencia" and (destino is None or destino.id == cartera.id):
            return IaOut(
                intencion="respuesta",
                frase="Para pasar plata dime de cuál cartera a cuál.",
                se_puede_guardar=False,
            )
        nota = descripcion or ("Recibí" if tipo == "entrada" else "Saqué" if tipo == "salida" else "Pasé")
        return IaOut(
            intencion="cartera",
            frase=f"{nota} {pesos(monto)} en {origen}. No cambia lo que puedes gastar. Confirma para anotarlo.",
            se_puede_guardar=True,
            movimiento=MovimientoCarteraIn(
                tipo=tipo,
                monto=monto,
                fecha=dia or hoy_usuario(),
                descripcion=nota,
                cartera_id=cartera.id,
                destino_id=destino.id if destino and tipo == "transferencia" else None,
            ),
        )

    if intencion == "gasto" and monto and descripcion:
        visto = proyectar(presupuesto_service.preparar(db, usuario), monto, categoria)
        return IaOut(
            intencion="gasto",
            frase=_frase_gasto(descripcion, monto, categoria, visto.frase),
            se_puede_guardar=True,
            nivel=visto.nivel,
            gasto=GastoIn(monto=monto, descripcion=descripcion, categoria=categoria, fecha=dia),
        )

    return IaOut(
        intencion="respuesta",
        frase="No entendí el monto o en qué se fue. Prueba con «almuerzo 18 mil» o «me consignaron 200 mil en Nequi».",
        se_puede_guardar=False,
    )


def desde_texto(db: Session, usuario: Usuario, texto: str):
    limpio = texto.strip()
    if len(limpio) < 2:
        raise ValidationError("Dime el gasto, el ingreso o la pregunta.")
    foto = presupuesto_service.ver(db, usuario)
    carteras = cartera_service.listar(db, usuario)
    metas = meta_service.listar(db, usuario)
    crudo = gemini_cliente.entender_texto(limpio[:500], _hechos_texto(foto, carteras, metas))
    return proponer(db, usuario, crudo)


def desde_audio(db: Session, usuario: Usuario, audio: bytes, mime: str):
    foto = presupuesto_service.ver(db, usuario)
    carteras = cartera_service.listar(db, usuario)
    metas = meta_service.listar(db, usuario)
    crudo = gemini_cliente.entender_audio(audio, mime, _hechos_texto(foto, carteras, metas))
    return proponer(db, usuario, crudo)
