"""Ventana de un detalle (versión 10, R1): lectura, geometría del pan y el giro, recorte y la
envoltura del contenido en el PDF."""

import math

import pymupdf
import pytest
from conftest import LIMITES_RECT_PAGINA_MM, MATRIZ_SINTETICA, PAGINA_CAD_MM, RECT_CAD

from componedor.cad_a_papel import MatrizCad
from componedor.unidades import mm_a_pt
from componedor.ventana_detalle import (
    SIGNO_GIRO,
    VentanaPlano,
    angulo_papel,
    cad_a_papel_girado,
    girar,
    leer_ventana,
    origen_pagina,
    pagina_a_papel,
    pagina_cubre_ventana,
    recorte_en_pagina,
    ventana_para_guardar,
)
from componedor.ventana_pdf import (
    envoltura,
    insertar_girado,
    limites_por_puntos,
    puntos_de_trazo,
)

MATRIZ = MatrizCad(*MATRIZ_SINTETICA)
CENTRO_RECT = ((RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2)
ALTO_PAGINA = PAGINA_CAD_MM[1]


def _ventana(giro=0.0, centro=(300.0, 300.0), tamano=(240.0, 100.0), cad=CENTRO_RECT):
    return VentanaPlano(centro, tamano, cad, giro)


def _cerca(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_leer_ventana_valida_y_por_defecto_sin_giro():
    errores = []
    v = leer_ventana({"centro_mm": [300, 200], "tamano_mm": [635, 132], "centro_cad": [1000.5, 2000]},
                     "detalles[0]", errores)
    assert errores == [] and v == VentanaPlano((300.0, 200.0), (635.0, 132.0), (1000.5, 2000.0), 0.0)
    assert v.rect == (300 - 317.5, 200 - 66, 300 + 317.5, 200 + 66) and not v.girada
    assert ventana_para_guardar(v) == {"centro_mm": [300.0, 200.0], "tamano_mm": [635.0, 132.0],
                                       "centro_cad": [1000.5, 2000.0]}
    g = leer_ventana({"centro_mm": [1, 2], "tamano_mm": [3, 4], "centro_cad": [5, 6], "giro_grados": 59.4},
                     "d", errores)
    assert g.girada and ventana_para_guardar(g)["giro_grados"] == 59.4


@pytest.mark.parametrize("valor, texto", [
    ([1, 2], "se esperaba {"),
    ({"centro_mm": [1, 2], "tamano_mm": [3, 4]}, "d.ventana.centro_cad: se esperaba [X, Y]"),
    ({"centro_mm": [1], "tamano_mm": [3, 4], "centro_cad": [0, 0]}, "d.ventana.centro_mm"),
    ({"centro_mm": [1, 2], "tamano_mm": [0, 4], "centro_cad": [0, 0]}, "mayores que 0"),
    ({"centro_mm": [1, 2], "tamano_mm": [3, 4], "centro_cad": [0, 0], "giro_grados": 400}, "giro_grados"),
    ({"centro_mm": [1, 2], "tamano_mm": [3, 4], "centro_cad": [0, 0], "giro_grados": True}, "giro_grados"),
    ({"centro_mm": [1, 2], "tamano_mm": [3, 4], "centro_cad": [0, float("nan")]}, "centro_cad"),
    ({"centro_mm": [1, 2], "tamano_mm": [3, 4], "centro_cad": [0, 0], "zoom": 2}, "ventana.zoom: campo no"),
])
def test_leer_ventana_errores(valor, texto):
    errores = []
    assert leer_ventana(valor, "d", errores) is None
    assert any(texto in e for e in errores), errores


def test_el_pan_lleva_centro_cad_al_centro_del_recuadro():
    for giro in (0.0, 30.0, -59.4, 180.0):
        v = _ventana(giro)
        assert _cerca(cad_a_papel_girado(v, MATRIZ, ALTO_PAGINA, *CENTRO_RECT), v.centro_mm, 1e-6)


def test_el_giro_es_antihorario_con_signo_positivo_y_conserva_la_escala():
    assert SIGNO_GIRO == 1  # se confirma en R5 contra el plano original
    v = _ventana(90.0)
    # 1 unidad CAD al Este del centro = 20 mm (1:50 en m) a la derecha sin giro; con 90° queda ARRIBA.
    p = cad_a_papel_girado(v, MATRIZ, ALTO_PAGINA, CENTRO_RECT[0] + 1, CENTRO_RECT[1])
    assert _cerca(p, (300.0, 320.0), 1e-6)
    assert _cerca(girar((1.0, 0.0), (0.0, 0.0), math.pi / 2), (0.0, 1.0), 1e-12)
    assert angulo_papel(_ventana(59.4)) == pytest.approx(math.radians(59.4))


def test_recorte_sin_giro_es_el_recuadro_dentro_de_la_pagina():
    v = _ventana(0.0, tamano=(100.0, 40.0))
    origen = origen_pagina(v, MATRIZ, ALTO_PAGINA)
    r = recorte_en_pagina(v, origen, PAGINA_CAD_MM)
    # El centro del rectángulo en la página (137,3; 58,7) ± 50 × 20.
    assert _cerca(r, (87.3, 38.7, 187.3, 78.7), 1e-6)
    # Un recuadro más grande que la página: se recorta a la página.
    grande = _ventana(0.0, tamano=(600.0, 400.0))
    assert _cerca(recorte_en_pagina(grande, origen_pagina(grande, MATRIZ, ALTO_PAGINA), PAGINA_CAD_MM),
                  (0.0, 0.0) + PAGINA_CAD_MM, 1e-6)
    # El pan lejos del dibujo: el recuadro no toca la página.
    lejos = _ventana(0.0, cad=(CENTRO_RECT[0] + 100, CENTRO_RECT[1]))
    o = origen_pagina(lejos, MATRIZ, ALTO_PAGINA)
    assert recorte_en_pagina(lejos, o, PAGINA_CAD_MM) is None
    assert not pagina_cubre_ventana(_ventana(45.0, cad=lejos.centro_cad), o, PAGINA_CAD_MM)
    assert pagina_cubre_ventana(_ventana(45.0), origen_pagina(v, MATRIZ, ALTO_PAGINA), PAGINA_CAD_MM)


def test_pagina_a_papel_lleva_los_limites_del_dibujo_girados():
    v = _ventana(90.0)
    t = pagina_a_papel(v, origen_pagina(v, MATRIZ, ALTO_PAGINA), ALTO_PAGINA)
    x0, y0, x1, y1 = LIMITES_RECT_PAGINA_MM
    xs, ys = zip(*(t(x, y) for x in (x0, x1) for y in (y0, y1)))
    # 200 x 80 mm girado 90°: 80 x 200 alrededor de (300, 300).
    assert _cerca((min(xs), min(ys), max(xs), max(ys)), (260.0, 200.0, 340.0, 400.0), 1e-6)


def test_envoltura_recorta_antes_de_girar():
    antes, despues = envoltura((100.0, 50.0), math.radians(90), (90.0, 40.0, 110.0, 60.0))
    texto = antes.decode()
    assert texto.startswith("q\n") and " re W n\n" in texto and texto.index("re W n") < texto.index("cm")
    assert despues == b"\nQ\n"
    # cos 90 = 0, sin 90 = 1: [0 1 -1 0 e f], sin notación científica.
    assert "\n0 1 -1 0 " in texto and "e-" not in texto


def test_insertar_girado_y_los_puntos_de_los_trazos():
    src = pymupdf.open()
    p = src.new_page(width=mm_a_pt(100), height=mm_a_pt(50))
    p.draw_line((mm_a_pt(10), mm_a_pt(10)), (mm_a_pt(90), mm_a_pt(40)))
    p.draw_rect(pymupdf.Rect(0, 0, 10, 10))
    hoja_doc = pymupdf.open()
    hoja = hoja_doc.new_page(width=mm_a_pt(300), height=mm_a_pt(200))
    insertar_girado(hoja, 200, src, (50, 50), (100, 50), (100, 75), math.radians(30), (70, 60, 130, 90))
    insertar_girado(hoja, 200, src, (150, 100), (100, 50), (200, 125), math.radians(-45),
                    (170, 110, 230, 140))
    trazos = hoja.get_drawings()
    # El rectángulo girado llega como 4 líneas: 4 esquinas distintas.
    assert len(trazos) == 4 and len({(round(q.x, 3), round(q.y, 3)) for q in puntos_de_trazo(trazos[1])}) == 4
    # La línea: (10, 10) y (90, 40) de la página → papel (60, 90) y (140, 60), girados 30° en (100, 75).
    a, b = girar((60, 90), (100, 75), math.radians(30)), girar((140, 60), (100, 75), math.radians(30))
    medido = limites_por_puntos(trazos[:1], lambda x, y: (x, 200 - y))
    assert _cerca(medido, (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])), 1e-4)
    # El dibujo del origen va UNA sola vez en el PDF aunque se muestre dos veces.
    con_linea = [x for x in range(1, hoja_doc.xref_length())
                 if hoja_doc.xref_get_key(x, "Subtype")[1] == "/Form" and b" l\n" in hoja_doc.xref_stream(x)]
    assert len(con_linea) == 1
    assert limites_por_puntos([]) is None
