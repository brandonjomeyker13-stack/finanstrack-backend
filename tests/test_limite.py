from app.core.limite import permitir


def test_el_tope_corta_y_vuelve_a_abrir():
    clave = "prueba-tope-unica"
    assert all(permitir(clave, 3, ahora=1_000, ventana=60) for _ in range(3))
    assert permitir(clave, 3, ahora=1_000, ventana=60) is False
    assert permitir(clave, 3, ahora=1_061, ventana=60) is True
