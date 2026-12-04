from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.fechas import hoy
from app.db.base import Base
from app.db.session import engine
from app.main import app
from tests.test_api import _empezar, _entrar


@pytest.fixture(autouse=True)
def _base_limpia():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def cliente():
    with TestClient(app) as cliente:
        yield cliente


def _mes_pasado() -> str:
    dia = hoy()
    anio, mes = (dia.year - 1, 12) if dia.month == 1 else (dia.year, dia.month - 1)
    return f"{anio:04d}-{mes:02d}"


def test_el_reporte_cuenta_lo_anotado_en_ese_mes(cliente):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    mes = _mes_pasado()
    ingreso = cliente.post(
        "/api/v1/ingresos",
        json={"monto": 100_000, "descripcion": "Venta", "fecha": f"{mes}-02", "confirmado": True},
        headers=headers,
    )
    assert ingreso.status_code == 201, ingreso.text
    mercado = cliente.post(
        "/api/v1/gastos",
        json={
            "monto": 40_000,
            "descripcion": "Mercado",
            "categoria": "variable",
            "fecha": f"{mes}-03",
            "explicacion": "Salio de la venta",
            "origen": "ingreso_extra",
        },
        headers=headers,
    )
    cine = cliente.post(
        "/api/v1/gastos",
        json={
            "monto": 70_000,
            "descripcion": "Cine",
            "categoria": "gustos",
            "fecha": f"{mes}-15",
            "explicacion": "Salio de un ahorro",
            "origen": "ahorro",
        },
        headers=headers,
    )
    assert mercado.status_code == 201, mercado.text
    assert cine.status_code == 201, cine.text
    respuesta = cliente.get(f"/api/v1/reporte?mes={mes}", headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["ganado"] == 100_000
    assert cuerpo["gastado"] == 110_000
    assert cuerpo["diferencia"] == -10_000
    assert cuerpo["dia_mayor"] == 15
    assert cuerpo["monto_dia"] == 70_000
    assert cuerpo["categoria_mayor"] == "Gustos"
    assert any("por encima" in frase for frase in cuerpo["consejos"])
    assert date.fromisoformat(f"{mes}-01").year == int(mes[:4])


def test_un_mes_vacio_no_inventa_cifras(cliente):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    respuesta = cliente.get("/api/v1/reporte?mes=2020-01", headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["ganado"] == 0
    assert cuerpo["gastado"] == 0
    assert cuerpo["dia_mayor"] is None
    assert cuerpo["consejos"] == ["Este mes no hay ingresos ni gastos anotados."]
