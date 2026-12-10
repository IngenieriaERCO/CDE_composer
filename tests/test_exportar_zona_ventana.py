"""Exportar un bloque pendiente con ventana (proyecto versión 11, etapa 1) con el trabajador falso:
sin «zona», el servidor exporta la envolvente recta de su recuadro; «cabe» se mide con el recuadro
(la página del paquete puede ser mayor que el área de dibujo)."""

import pytest
from test_exportar_editor import esperar
from test_exportar_zona import ZONA, armar  # noqa: F401 (armar: fixture)

from componedor.aplicacion_editor import ErrorAplicacion
from componedor.ventana_detalle import VentanaPlano, envolvente_cad

K = 1000.0 / 50  # el DXF falso está en metros: a 1:50, 20 mm por unidad
VIA = {"centro_mm": [342.0, 297.0], "tamano_mm": [606.15, 173.4], "centro_cad": [101.0, 200.5],
       "giro_grados": 59.4}


def _envolvente(v):
    return list(envolvente_cad(VentanaPlano(tuple(v["centro_mm"]), tuple(v["tamano_mm"]),
                                            tuple(v["centro_cad"]), v.get("giro_grados", 0.0)), K))


def test_un_pendiente_exporta_la_envolvente_de_su_recuadro(armar):  # noqa: F811
    app = armar()
    zona = _envolvente(VIA)
    # Su página a 1:50 sería mayor que el área (alto ~610 mm de 548,6): sin ventana no se exporta.
    assert (zona[3] - zona[1]) * K > 548.6
    with pytest.raises(ErrorAplicacion, match="no cabe en el área de dibujo a 1:50"):
        app.exportar_zona(zona, escala=50, nombre="Via")
    r = app.exportar_zona(escala=50, nombre="Via", ventana=VIA)
    (trabajo,) = app.canal.tarea(r["tarea"]["id"]).datos["jobs"]
    assert trabajo["zone"] == zona and trabajo["scale"] == "1:50"
    foto = esperar(app, r["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    assert foto["resultado"]["zona"] == zona  # el editor la guarda como la zona del detalle


def test_volver_a_exportar_con_ventana_usa_su_zona(armar):  # noqa: F811
    app = armar()
    r = app.exportar_zona(ZONA, escala=50, nombre="Hecha", ventana=dict(VIA, tamano_mm=[200.0, 100.0]))
    assert app.canal.tarea(r["tarea"]["id"]).datos["jobs"][0]["zone"] == ZONA


def test_con_ventana_lo_que_debe_caber_es_el_recuadro(armar):  # noqa: F811
    app = armar()
    for ventana, texto in ((dict(VIA, tamano_mm=[700.0, 100.0]), "El recuadro de la ventana no cabe"),
                           (dict(VIA, tamano_mm=[0, 100.0]), "ventana.tamano_mm"),
                           ({"centro_mm": [1, 2]}, "ventana.centro_cad"),
                           ("x", "se esperaba")):
        with pytest.raises(ErrorAplicacion, match=texto) as e:
            app.exportar_zona(escala=50, nombre="Via", ventana=ventana)
        assert e.value.estado_http == 400
    with pytest.raises(ErrorAplicacion, match="Falta «escala»"):
        app.exportar_zona(nombre="Via", ventana=VIA)
