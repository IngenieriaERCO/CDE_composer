"""R4: la cuadrícula en una ventana girada (cuadricula_girada.py): líneas oblicuas recortadas al recuadro y
etiquetas horizontales en cada cruce con su borde."""

import math

import pytest

from componedor.cad_a_papel import MatrizCad
from componedor.cuadricula import BANDA_MM, altura_mm, ancho_texto_mm
from componedor.cuadricula_girada import (
    SEPARACION_LADO_MM,
    armar_girada,
    etiqueta_en_borde,
    lado,
    recortar,
)
from componedor.ventana_detalle import poligono_sin_girar, region_sin_girar

# 1 mm de papel por m de CAD (1:1000 en m), Y CAD arriba; la página de 200 × 200 mm en (200, 150).
MATRIZ = MatrizCad(1.0, 0.0, 0.0, -1.0, -1000.0, 2200.0)
PAGINA = (200.0, 150.0, 400.0, 350.0)
RECUADRO = (250.0, 200.0, 350.0, 300.0)
CENTRO = (300.0, 250.0)
MARCO = (12.7, 12.7, 828.3, 581.3)


def test_recortar_y_lado():
    assert recortar((0, 50), (100, 50), (10, 0, 90, 100)) == ((10, 50), (90, 50))
    assert recortar((0, -5), (100, -5), (10, 0, 90, 100)) is None
    a, b = recortar((0, 0), (100, 100), (10, 20, 90, 80))
    assert a == pytest.approx((20, 20)) and b == pytest.approx((80, 80))
    assert [lado(p, RECUADRO) for p in ((250, 230), (350, 230), (270, 200), (270, 300))] == [
        "izquierda", "derecha", "abajo", "arriba"]


def test_region_y_poligono_sin_girar():
    assert region_sin_girar(RECUADRO, CENTRO, 0.0) == pytest.approx(RECUADRO)
    r = region_sin_girar(RECUADRO, CENTRO, math.radians(45))
    media = 50 * math.sqrt(2)
    assert r == pytest.approx((300 - media, 250 - media, 300 + media, 250 + media))
    assert len(poligono_sin_girar(RECUADRO, CENTRO, 0.3)) == 4


def test_etiquetas_junto_al_borde_y_horizontales():
    h, w = altura_mm(), ancho_texto_mm("4705900.000")
    abajo = etiqueta_en_borde("E", "4705900.000", (270, 200), RECUADRO, w, h)
    assert abajo.giro == 0 and abajo.rect_mm == pytest.approx((270 - w / 2, 200 - BANDA_MM / 2 - h / 2,
                                                               270 + w / 2, 200 - BANDA_MM / 2 + h / 2))
    izquierda = etiqueta_en_borde("N", "4705900.000", (250, 230), RECUADRO, w, h)
    assert izquierda.rect_mm == pytest.approx((250 - SEPARACION_LADO_MM - w, 230 - h / 2,
                                               250 - SEPARACION_LADO_MM, 230 + h / 2))
    derecha = etiqueta_en_borde("N", "4705900.000", (350, 230), RECUADRO, w, h)
    assert derecha.rect_mm[0] == pytest.approx(350 + SEPARACION_LADO_MM)
    assert izquierda.base_mm == pytest.approx(izquierda.rect_mm[:2])


@pytest.mark.parametrize("grados", [0.0, 30.0, 59.4, -75.0])
def test_lineas_recortadas_y_sobre_su_coordenada(grados):
    angulo = math.radians(grados)
    c = armar_girada("a", RECUADRO, CENTRO, angulo, PAGINA, MATRIZ, 1000.0, 20.0, limite=MARCO)
    assert c.lineas_mm and len(c.lineas_mm) == len(c.este) + len(c.norte)
    for k, (x0, y0, x1, y1) in enumerate(c.lineas_mm):
        for x, y in ((x0, y0), (x1, y1)):
            assert min(abs(x - 250), abs(x - 350), abs(y - 200), abs(y - 300)) < 1e-6
            # De vuelta al CAD: sin girar, a la página, al CAD.
            dx, dy = x - CENTRO[0], y - CENTRO[1]
            cx, sx = math.cos(-angulo), math.sin(-angulo)
            px, py = CENTRO[0] + cx * dx - sx * dy, CENTRO[1] + sx * dx + cx * dy
            cad = MATRIZ.pagina_a_cad(px - PAGINA[0], PAGINA[3] - py)
            valor, i = (c.este[k], 0) if k < len(c.este) else (c.norte[k - len(c.este)], 1)
            assert cad[i] == pytest.approx(valor, abs=1e-6)
    assert all(et.giro == 0 for et in c.etiquetas)
    assert len(c.etiquetas) + c.omitidas == 2 * len(c.lineas_mm)


def test_las_que_se_salen_del_marco_se_omiten_y_se_avisa():
    pegado = (22.7, 200.0, 122.7, 300.0)  # junto al borde izquierdo del área de dibujo
    c = armar_girada("a", pegado, (72.7, 250.0), math.radians(30), (-27.3, 150.0, 172.7, 350.0), MATRIZ, 1000.0,
                     20.0, limite=MARCO)
    izquierda = [et for et in c.etiquetas if et.rect_mm[2] <= pegado[0]]
    assert izquierda == [] and c.omitidas > 0
    assert any("se omitieron" in a for a in c.avisos)


def test_demasiadas_lineas_o_ninguna():
    c = armar_girada("a", RECUADRO, CENTRO, 0.5, PAGINA, MATRIZ, 1000.0, 0.01)
    assert c.lineas_mm == [] and any("no se dibuja" in a for a in c.avisos)
    c = armar_girada("a", RECUADRO, CENTRO, 0.5, PAGINA, MATRIZ, 1000.0, 5000.0)
    assert c.lineas_mm == [] and any("no cae ninguna" in a for a in c.avisos)
