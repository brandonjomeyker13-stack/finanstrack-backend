from jwt.exceptions import ExpiredSignatureError, InvalidAudienceError

from app.core.exceptions import UnauthorizedError
from app.core.google_id import verificar_id_token


def _firma_falsa(monkeypatch, error: Exception) -> None:
    class Claves:
        def get_signing_key_from_jwt(self, token: str):
            return type("Firma", (), {"key": "clave"})()

    monkeypatch.setattr("app.core.google_id._claves", lambda: Claves())

    def decode(*_args, **_kwargs):
        raise error

    monkeypatch.setattr("app.core.google_id.jwt.decode", decode)


def test_client_id_distinto_se_dice_claro(monkeypatch):
    _firma_falsa(monkeypatch, InvalidAudienceError("aud"))
    try:
        verificar_id_token("aaa.bbb.ccc", "cliente-de-prueba")
    except UnauthorizedError as exc:
        assert "Client ID" in exc.message
    else:
        raise AssertionError("tenía que rechazar el token")


def test_acepta_el_client_id_sin_sufijo_y_el_correo_en_texto(monkeypatch):
    class Claves:
        def get_signing_key_from_jwt(self, token: str):
            return type("Firma", (), {"key": "clave"})()

    monkeypatch.setattr("app.core.google_id._claves", lambda: Claves())

    def decode(*_args, audience, **_kwargs):
        if not str(audience).endswith(".apps.googleusercontent.com"):
            raise InvalidAudienceError("aud")
        return {"email": "ana@gmail.com", "sub": "google-1", "email_verified": "true"}

    monkeypatch.setattr("app.core.google_id.jwt.decode", decode)
    datos = verificar_id_token("aaa.bbb.ccc", "60220068-abc")
    assert datos["email"] == "ana@gmail.com"


def test_token_vencido_pide_pulsar_otra_vez(monkeypatch):
    _firma_falsa(monkeypatch, ExpiredSignatureError("exp"))
    try:
        verificar_id_token("aaa.bbb.ccc", "cliente-de-prueba")
    except UnauthorizedError as exc:
        assert "venció" in exc.message
    else:
        raise AssertionError("tenía que rechazar el token")
