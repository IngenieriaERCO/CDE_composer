"""R4 en el editor (editor_ortofoto.js, en Node): la cuadrícula de una ventana girada es la de Python
(cuadricula_girada.armar_girada) y la cobertura del recuadro se cuenta en el recuadro."""

import json
import math

import pytest
from test_editor_ortofoto_js import CARPETA_JS, cerca
from test_editor_ortofoto_js import js as js_orto

from componedor.cad_a_papel import MatrizCad
from componedor.cuadricula_girada import armar_girada
from componedor.ventana_detalle import VentanaPlano, angulo_papel, origen_pagina

MATRIZ = [20.0, 0.0, 0.0, -20.0, -98_000_000.0 + 17.3, 102_000_138.7]  # 1:50 en m, CAD de millones
PAGINA_MM = [260.0, 120.0]
MARCO = [12.7, 12.7, 828.3, 581.3]


def js(codigo, entrada=None):
    return js_orto(f"const VV = require({json.dumps(str(CARPETA_JS / 'editor_ventana.js'))}); " + codigo, entrada)


@pytest.mark.parametrize("giro, intervalo, obstaculos", [
    (30.0, 1.0, []), (59.4, 1.0, [[150, 280, 260, 330]]), (-75.0, 2.0, []), (120.0, 0.5, [])])
def test_la_cuadricula_girada_del_editor_es_la_de_python(giro, intervalo, obstaculos):
    centro_cad = (4_900_006.0, 5_100_004.0)
    v = VentanaPlano((300.0, 300.0), (240.0, 100.0), centro_cad, giro)
    matriz = MatrizCad(*MATRIZ)
    o = origen_pagina(v, matriz, PAGINA_MM[1])
    pagina = (o[0], o[1], o[0] + PAGINA_MM[0], o[1] + PAGINA_MM[1])
    py = armar_girada("a", v.rect, v.centro_mm, angulo_papel(v), pagina, matriz, 1000.0, intervalo,
                      [tuple(x) for x in obstaculos], tuple(MARCO))
    r = js("""
      const v = {centro: [300, 300], tamano: [240, 100], centro_cad: entrada.cad, giro: entrada.giro};
      const d = {cad_a_pagina: entrada.m, tamano_pagina_mm: entrada.pagina};
      const k = 1;  // m por unidad CAD
      const [x0, y0, x1, y1] = VV.rect(v);
      const cajaM = O.cajaDe([[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => VV.papelACad(v, d, x, y)));
      const aPapel = (e, n) => VV.paginaAPapel(v, d, ...VV.cadAPagina(entrada.m, e / k, n / k));
      return O.cuadriculaGirada(VV.rect(v), aPapel, cajaM, entrada.intervalo, entrada.obst, entrada.marco,
                                O.medidorCuadricula(null));""",
           {"cad": list(centro_cad), "giro": giro, "m": MATRIZ, "pagina": PAGINA_MM, "intervalo": intervalo,
            "obst": obstaculos, "marco": MARCO})
    assert r["este"] == pytest.approx(py.este) and r["norte"] == pytest.approx(py.norte)
    assert len(r["lineas"]) == len(py.lineas_mm) > 0
    for a, b in zip(r["lineas"], py.lineas_mm, strict=True):
        assert cerca(a, b, 1e-6)
    assert r["omitidas"] == py.omitidas
    assert [(e["eje"], e["texto"], e["giro"]) for e in r["etiquetas"]] == [
        (e.eje, e.texto, e.giro) for e in py.etiquetas]
    for a, b in zip(r["etiquetas"], py.etiquetas, strict=True):
        assert cerca(a["rect"], b.rect_mm, 1e-6) and cerca(a["base"], b.base_mm, 1e-6)
    assert r["paso_mm"] == pytest.approx(intervalo * 20)


def test_demasiadas_lineas_no_se_arman():
    r = js("""return O.cuadriculaGirada([0, 0, 100, 100], (e, n) => [e, n], [0, 0, 10000, 10000], 1, [], null,
                                        O.medidorCuadricula(null));""")
    assert r["demasiadas"] > 400 and r["lineas"] == []


def test_recortar_y_etiqueta_en_borde():
    r = js("""return {a: O.recortar([0, 50], [100, 50], [10, 0, 90, 100]), b: O.recortar([0, -5], [100, -5], [10, 0, 90, 100]),
                      izq: O.etiquetaEnBorde("N", "1.000", [10, 30], [10, 0, 90, 100], 20, 2.5),
                      abajo: O.etiquetaEnBorde("E", "1.000", [40, 0], [10, 0, 90, 100], 20, 2.5)};""")
    assert r["a"] == [[10, 50], [90, 50]] and r["b"] is None
    assert cerca(r["izq"]["rect"], [10 - 1 - 20, 30 - 1.25, 10 - 1, 30 + 1.25]) and r["izq"]["giro"] == 0
    assert cerca(r["abajo"]["rect"], [30, -5 - 1.25, 50, -5 + 1.25])


def test_fraccion_dentro():
    r = js("return [O.fraccionDentro([[0, 0], [5, 5], [20, 20], [9, 1]], [0, 0, 10, 10]), O.fraccionDentro([], [0, 0, 1, 1])];")
    assert r == [0.75, 0]


def test_el_recuadro_girado_cubre_el_cuadrado_de_la_vista_previa():
    """La vista previa de una ventana girada pide el cuadrado de lado = la diagonal del recuadro: lo cubre
    con cualquier giro (así girar no pide otra)."""
    w, h = 240.0, 100.0
    radio = math.hypot(w, h) / 2
    for grados in range(0, 360, 7):
        a = math.radians(grados)
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            x, y = sx * w / 2, sy * h / 2
            assert max(abs(x * math.cos(a) + y * math.sin(a)), abs(-x * math.sin(a) + y * math.cos(a))) <= radio + 1e-9
