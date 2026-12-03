"""Carteras administrativas. No crean ingresos ni gastos del presupuesto."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.fechas import hoy as hoy_usuario
from app.models import Cartera, MovimientoCartera, Usuario
from app.schemas.finanzas import (
    CarteraIn,
    CarteraOut,
    CarteraPatch,
    MovimientoCarteraIn,
    MovimientoCarteraOut,
    MovimientoCarteraPatch,
)

_TIPOS = ("entrada", "salida", "transferencia")


def _cartera(db: Session, usuario_id: str, cartera_id: str) -> Cartera:
    fila = db.scalar(select(Cartera).where(Cartera.id == cartera_id, Cartera.usuario_id == usuario_id))
    if fila is None:
        raise NotFoundError("No encontré esa cartera.")
    return fila


def _movimiento(db: Session, usuario_id: str, movimiento_id: str) -> MovimientoCartera:
    fila = db.scalar(
        select(MovimientoCartera).where(
            MovimientoCartera.id == movimiento_id,
            MovimientoCartera.usuario_id == usuario_id,
        )
    )
    if fila is None:
        raise NotFoundError("No encontré ese movimiento.")
    return fila


def _movimientos(db: Session, usuario_id: str) -> list[MovimientoCartera]:
    return list(
        db.scalars(
            select(MovimientoCartera)
            .where(MovimientoCartera.usuario_id == usuario_id)
            .order_by(MovimientoCartera.fecha.desc(), MovimientoCartera.created_at.desc())
        )
    )


def _saldo(cartera: Cartera, movimientos: list[MovimientoCartera]) -> int:
    total = cartera.saldo_inicial
    for fila in movimientos:
        if fila.tipo == "entrada" and fila.cartera_id == cartera.id:
            total += fila.monto
        elif fila.tipo == "salida" and fila.cartera_id == cartera.id:
            total -= fila.monto
        elif fila.tipo == "transferencia" and fila.cartera_id == cartera.id:
            total -= fila.monto
        elif fila.tipo == "transferencia" and fila.destino_id == cartera.id:
            total += fila.monto
    return total


def _salida(cartera: Cartera, movimientos: list[MovimientoCartera]) -> CarteraOut:
    return CarteraOut(
        id=cartera.id,
        nombre=cartera.nombre,
        saldo_inicial=cartera.saldo_inicial,
        saldo=_saldo(cartera, movimientos),
    )


def _salida_mov(fila: MovimientoCartera) -> MovimientoCarteraOut:
    return MovimientoCarteraOut(
        id=fila.id,
        cartera_id=fila.cartera_id,
        destino_id=fila.destino_id,
        tipo=fila.tipo,
        monto=fila.monto,
        descripcion=fila.descripcion,
        fecha=fila.fecha,
    )


def _revisar(
    db: Session,
    usuario_id: str,
    tipo: str,
    cartera_id: str,
    destino_id: str | None,
    fecha,
    descripcion: str,
) -> None:
    if tipo not in _TIPOS:
        raise ValidationError("El movimiento es una entrada, una salida o una transferencia.")
    if not descripcion.strip():
        raise ValidationError("El movimiento necesita una descripción.")
    if fecha > hoy_usuario():
        raise ValidationError("Ese día todavía no llega.")
    _cartera(db, usuario_id, cartera_id)
    if tipo == "transferencia":
        if not destino_id or destino_id == cartera_id:
            raise ValidationError("La transferencia va de una cartera a otra.")
        _cartera(db, usuario_id, destino_id)
    elif destino_id:
        raise ValidationError("Solo una transferencia lleva cartera de destino.")


def listar(db: Session, usuario: Usuario) -> list[CarteraOut]:
    filas = list(
        db.scalars(select(Cartera).where(Cartera.usuario_id == usuario.id).order_by(Cartera.nombre))
    )
    movimientos = _movimientos(db, usuario.id)
    return [_salida(fila, movimientos) for fila in filas]


def listar_movimientos(db: Session, usuario: Usuario) -> list[MovimientoCarteraOut]:
    return [_salida_mov(fila) for fila in _movimientos(db, usuario.id)]


def crear(db: Session, usuario: Usuario, datos: CarteraIn) -> CarteraOut:
    nombre = datos.nombre.strip()
    if not nombre:
        raise ValidationError("La cartera necesita un nombre.")
    fila = Cartera(usuario_id=usuario.id, nombre=nombre, saldo_inicial=datos.saldo_inicial)
    db.add(fila)
    db.flush()
    return _salida(fila, _movimientos(db, usuario.id))


def actualizar(db: Session, usuario: Usuario, cartera_id: str, datos: CarteraPatch) -> CarteraOut:
    fila = _cartera(db, usuario.id, cartera_id)
    if datos.nombre is not None:
        nombre = datos.nombre.strip()
        if not nombre:
            raise ValidationError("La cartera necesita un nombre.")
        fila.nombre = nombre
    if datos.saldo_inicial is not None:
        fila.saldo_inicial = datos.saldo_inicial
    db.flush()
    return _salida(fila, _movimientos(db, usuario.id))


def eliminar(db: Session, usuario: Usuario, cartera_id: str) -> None:
    fila = _cartera(db, usuario.id, cartera_id)
    usado = db.scalar(
        select(MovimientoCartera.id).where(
            MovimientoCartera.usuario_id == usuario.id,
            or_(MovimientoCartera.cartera_id == fila.id, MovimientoCartera.destino_id == fila.id),
        )
    )
    if usado is not None:
        raise ConflictError("Primero borra los movimientos de esta cartera. Así no se pierde el historial.")
    db.delete(fila)
    db.flush()


def anotar(db: Session, usuario: Usuario, datos: MovimientoCarteraIn) -> MovimientoCarteraOut:
    _revisar(db, usuario.id, datos.tipo, datos.cartera_id, datos.destino_id, datos.fecha, datos.descripcion)
    fila = MovimientoCartera(
        usuario_id=usuario.id,
        cartera_id=datos.cartera_id,
        destino_id=datos.destino_id if datos.tipo == "transferencia" else None,
        tipo=datos.tipo,
        monto=datos.monto,
        fecha=datos.fecha,
        descripcion=datos.descripcion.strip(),
    )
    db.add(fila)
    db.flush()
    return _salida_mov(fila)


def corregir(db: Session, usuario: Usuario, movimiento_id: str, datos: MovimientoCarteraPatch) -> MovimientoCarteraOut:
    fila = _movimiento(db, usuario.id, movimiento_id)
    tipo = datos.tipo or fila.tipo
    cartera_id = datos.cartera_id or fila.cartera_id
    destino_id = fila.destino_id if datos.destino_id is None else datos.destino_id
    if tipo != "transferencia":
        destino_id = None
    fecha = datos.fecha or fila.fecha
    descripcion = fila.descripcion if datos.descripcion is None else datos.descripcion
    _revisar(db, usuario.id, tipo, cartera_id, destino_id, fecha, descripcion)
    fila.tipo = tipo
    fila.cartera_id = cartera_id
    fila.destino_id = destino_id
    fila.fecha = fecha
    fila.descripcion = descripcion.strip()
    if datos.monto is not None:
        fila.monto = datos.monto
    db.flush()
    return _salida_mov(fila)


def borrar_movimiento(db: Session, usuario: Usuario, movimiento_id: str) -> None:
    fila = _movimiento(db, usuario.id, movimiento_id)
    db.delete(fila)
    db.flush()
