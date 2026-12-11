"""`recortar-simbolo` con líneas rectas en el borde del dibujo: una línea horizontal o vertical tiene
alto o ancho 0 y la unión de rectángulos de PyMuPDF (`Rect |=`) se la salta. La caja del símbolo debe
medirse con mínimos y máximos, como la mide `componer` al verificarlo en su casilla."""

import pymupdf

from componedor.simbolo_dxf import PT_POR_MM, _caja_tinta, armar_pdf
from componedor.simbolos import (
    MARGEN_MM,
    Biblioteca,
    Simbolo,
    colocar_simbolo,
    dibujar_simbolos,
    verificar_simbolos,
)

CASILLA = (672.4, 249.4, 693.8, 259.9)


def _paquete(ruta):
    """Un cuadro de 20 x 10 pt y una línea horizontal que sobresale 30 pt a cada lado."""
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.draw_rect(pymupdf.Rect(100, 80, 120, 90), color=(0, 0, 0), width=0.2)
    page.draw_line((70, 100), (150, 100), color=(0, 0, 0), width=0.2)
    doc.save(ruta)
    return ruta


def test_la_caja_cuenta_las_lineas_rectas(tmp_path):
    with pymupdf.open(_paquete(tmp_path / "p.pdf")) as doc:
        caja = _caja_tinta(doc[0].get_drawings())
    assert tuple(caja) == (70, 80, 150, 100)


def test_el_simbolo_con_una_linea_recta_en_el_borde_se_verifica_en_su_casilla(tmp_path):
    pdf = _paquete(tmp_path / "p.pdf")
    with pymupdf.open(pdf) as doc:
        caja = _caja_tinta(doc[0].get_drawings())
    tamano, trazos = armar_pdf(pdf, caja, tmp_path / "s.pdf")
    assert trazos == 2
    assert tamano == (80 / PT_POR_MM, 20 / PT_POR_MM)
    simbolo = Simbolo("s", "", 0, 1, (0.0, 0.0, *tamano), trazos, 1.0, tmp_path / "s.pdf", MARGEN_MM)
    colocado = colocar_simbolo(simbolo, 1, CASILLA, 0.6, MARGEN_MM)
    with pymupdf.open() as hoja:
        page = hoja.new_page(width=841 * PT_POR_MM, height=594 * PT_POR_MM)
        dibujar_simbolos(page, [colocado], Biblioteca(tmp_path, tmp_path, MARGEN_MM, {"s": simbolo}), 594)
        assert verificar_simbolos(page, [colocado], 594) == []
