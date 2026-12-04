from app.domain.clasificar import clasificar, etiqueta


def test_almuerzo_es_necesario_y_no_un_gusto():
    assert clasificar("me gasté 12 en el almuerzo") == "variable"
    assert etiqueta("variable", "Almuerzo") == "gasto necesario"


def test_la_luz_es_variable_y_la_gasolina_no_es_el_recibo():
    assert clasificar("pagué la luz") == "variable"
    assert etiqueta("variable", "Luz") == "gastos variables"
    assert clasificar("gasolina del bus") == "variable"
    assert etiqueta("variable", "Gasolina") == "gasto necesario"


def test_cine_arriendo_y_deuda_no_se_confunden():
    assert clasificar("cine") == "gustos"
    assert clasificar("arriendo") == "obligatorio"
    assert clasificar("abono de la tarjeta") == "deuda_extra"
    assert clasificar("no sé qué fue") is None
