from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.gemini_cliente import _json_de
from app.db.base import Base
from app.db.session import engine
from app.main import app
from app.services.ia_service import frase_meta, frase_resumen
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


def test_el_resumen_sale_de_los_gastos_reales():
    gastos = [
        SimpleNamespace(monto=50_000, categoria="variable", fecha=date(2026, 10, 2)),
        SimpleNamespace(monto=80_000, categoria="gustos", fecha=date(2026, 10, 15)),
        SimpleNamespace(monto=10_000, categoria="variable", fecha=date(2026, 11, 1)),
    ]
    frase = frase_resumen(gastos, "2026-10")
    assert "130.000" in frase
    assert "Gustos" in frase
    assert "15" in frase
    assert "10.000" not in frase


def test_la_meta_se_cuenta_en_periodos_sin_inventar_plata():
    frase = frase_meta("Viaje", 1_150_000, 80_000, 900_000, 30_000)
    assert "1.150.000" in frase
    assert "15 periodos" in frase
    assert "900.000" in frase
    assert "30.000" in frase


def test_gemini_vacio_no_se_acepta():
    with pytest.raises(Exception, match="usable"):
        _json_de({"candidates": [{"content": {"parts": [{"text": "no es json"}]}}]})


def test_decir_un_gasto_no_lo_guarda(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_texto",
        lambda texto, hechos: {
            "intencion": "gasto",
            "monto": 18_000,
            "descripcion": "Almuerzo",
            "categoria": "variable",
        },
    )
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "almuerzo 18 mil"}, headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["se_puede_guardar"] is True
    assert cuerpo["gasto"]["monto"] == 18_000
    assert cuerpo["gasto"]["descripcion"] == "Almuerzo"
    foto = cliente.get("/api/v1/presupuesto", headers=headers).json()
    assert foto["disponible_para_gastar"] == 2_250_000


def test_una_pregunta_de_meta_no_mueve_el_disponible(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    creada = cliente.post(
        "/api/v1/metas",
        json={"nombre": "Viaje", "monto_objetivo": 1_150_000, "aporte_por_ciclo": 80_000},
        headers=headers,
    )
    assert creada.status_code == 201, creada.text
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_texto",
        lambda texto, hechos: {"intencion": "pregunta", "meta": "viaje", "aporte": 80_000},
    )
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "me alcanza el viaje"}, headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["se_puede_guardar"] is False
    assert "15 periodos" in respuesta.json()["frase"]
    foto = cliente.get("/api/v1/presupuesto", headers=headers).json()
    assert foto["disponible_para_gastar"] == 2_250_000


def test_el_audio_se_queda_en_propuesta(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    cartera = cliente.post("/api/v1/carteras", json={"nombre": "Nequi", "saldo_inicial": 0}, headers=headers)
    assert cartera.status_code == 201, cartera.text
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_audio",
        lambda audio, mime, hechos: {
            "intencion": "cartera",
            "monto": 200_000,
            "descripcion": "Consignación",
            "cartera": "Nequi",
            "tipo": "entrada",
        },
    )
    respuesta = cliente.post(
        "/api/v1/ia/audio",
        files={"archivo": ("frase.webm", b"audio", "audio/webm")},
        headers=headers,
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["intencion"] == "cartera"
    assert cuerpo["movimiento"]["cartera_id"] == cartera.json()["id"]
    assert cuerpo["movimiento"]["monto"] == 200_000
    movimientos = cliente.get("/api/v1/carteras/movimientos", headers=headers).json()
    assert movimientos == []


def test_lo_que_no_es_plata_recibe_el_aviso_fijo(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_texto",
        lambda texto, hechos: {"intencion": "fuera"},
    )
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "cuentame un chiste"}, headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["se_puede_guardar"] is False
    assert cuerpo["frase"] == "Solo te ayudo con tus finanzas: gastos, ingresos, carteras y cómo va el mes."
    foto = cliente.get("/api/v1/presupuesto", headers=headers).json()
    assert foto["disponible_para_gastar"] == 2_250_000


def test_el_almuerzo_es_necesario_aunque_el_modelo_diga_gusto(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_texto",
        lambda texto, hechos: {
            "intencion": "gasto",
            "monto": 12_000,
            "descripcion": "Almuerzo",
            "categoria": "gustos",
        },
    )
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "me gaste 12 en almuerzo"}, headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["gasto"]["categoria"] == "variable"
    assert "gasto necesario" in cuerpo["frase"]
    assert "No es un gusto" in cuerpo["frase"]


def test_la_luz_va_a_gastos_variables(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    monkeypatch.setattr(
        "app.services.ia_service.gemini_cliente.entender_texto",
        lambda texto, hechos: {
            "intencion": "gasto",
            "monto": 80_000,
            "descripcion": "Luz",
            "categoria": "obligatorio",
        },
    )
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "pague la luz"}, headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["gasto"]["categoria"] == "variable"
    assert "gastos variables" in cuerpo["frase"]


def test_sin_clave_avisa_y_no_llama(cliente, monkeypatch):
    headers = _entrar(cliente)
    _empezar(cliente, headers)
    monkeypatch.setattr("app.core.gemini_cliente.settings.GEMINI_API_KEY", "")
    respuesta = cliente.post("/api/v1/ia/texto", json={"texto": "almuerzo 18 mil"}, headers=headers)
    assert respuesta.status_code == 422
    assert "Nomi" in respuesta.json()["detail"]
