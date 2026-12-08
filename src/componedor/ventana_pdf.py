"""Detalle GIRADO dentro de su ventana, en el PDF (subfase R1; la ventana: ventana_detalle.py).

Cómo se dibuja, sin rasterizar:
  1. `show_pdf_page` pone la página del paquete SIN girar, en su sitio con el pan (escala 1). Eso
     agrega a la hoja un contenido corto «q /fzFrmN Do Q»; el dibujo del paquete queda en un Form
     XObject que PyMuPDF guarda UNA sola vez por documento aunque se muestre varias veces (varias
     ventanas del mismo paquete no lo repiten).
  2. Ese contenido corto se envuelve: recorte al recuadro de la ventana («re W n») y giro alrededor
     del centro del recuadro («cm»). El dibujo sigue siendo vector.

En el contenido del PDF las coordenadas son las del papel en puntos (origen abajo a la izquierda,
Y arriba): la hoja que arma `componer` no tiene /Rotate ni origen corrido (se comprueba).

Verificación: `get_drawings()` da los trazos sin recortar, ya girados. Se comparan los PUNTOS de
cada trazo (no su caja: la caja de un trazo girado no es la caja girada) con los de la página del
paquete llevados por la misma transformación (`limites_por_puntos`).
"""

import math

import pymupdf

from componedor.formato import RectMM
from componedor.transformaciones import PuntoMM, rect_papel_a_pdf
from componedor.unidades import mm_a_pt, pt_a_mm


class HojaNoApta(ValueError):
    """La hoja tiene /Rotate u origen corrido: el giro en el contenido no caería donde se espera."""


def insertar_girado(hoja: pymupdf.Page, alto_hoja_mm: float, doc: pymupdf.Document,
                    origen_mm: PuntoMM, tamano_pagina_mm: tuple[float, float], centro_mm: PuntoMM,
                    angulo: float, ventana_mm: RectMM) -> None:
    """Pone la página 0 de `doc` con su esquina inferior izquierda en `origen_mm` (sin girar), la gira
    `angulo` radianes (antihorario positivo) alrededor de `centro_mm` y la recorta a `ventana_mm`."""
    caja = hoja.mediabox
    if hoja.rotation != 0 or abs(caja.x0) > 1e-6 or abs(caja.y0) > 1e-6:
        raise HojaNoApta("la hoja tiene /Rotate u origen corrido: no se puede girar un detalle en ella")
    ancho, alto = tamano_pagina_mm
    x, y = origen_mm
    # Si el contenido de la hoja no está entre q/Q (p. ej. tras `apply_redactions`, al ocultar la rosa del
    # rótulo), `show_pdf_page` lo envuelve primero con dos contenidos más («q» y «Q»). Se envuelve aquí,
    # antes: así `show_pdf_page` deja solo el suyo y es ése el que se gira.
    if not hoja.is_wrapped:
        hoja.wrap_contents()
    antes = set(hoja.get_contents())
    hoja.show_pdf_page(rect_papel_a_pdf((x, y, x + ancho, y + alto), alto_hoja_mm), doc, 0)
    nuevos = [xref for xref in hoja.get_contents() if xref not in antes]
    if len(nuevos) != 1:
        raise RuntimeError(f"show_pdf_page dejó {len(nuevos)} contenidos nuevos (se esperaba 1)")
    xref = nuevos[0]
    documento = hoja.parent
    antes_txt, despues_txt = envoltura(centro_mm, angulo, ventana_mm)
    documento.update_stream(xref, antes_txt + documento.xref_stream(xref) + despues_txt)


def envoltura(centro_mm: PuntoMM, angulo: float, ventana_mm: RectMM) -> tuple[bytes, bytes]:
    """(antes, después) del contenido: recorte al recuadro y giro alrededor del centro (puntos PDF,
    Y arriba). El recorte va ANTES del giro: el recuadro no gira."""
    x0, y0, x1, y1 = (mm_a_pt(v) for v in ventana_mm)
    cx, cy = mm_a_pt(centro_mm[0]), mm_a_pt(centro_mm[1])
    c, s = math.cos(angulo), math.sin(angulo)
    e, f = cx - c * cx + s * cy, cy - s * cx - c * cy
    antes = (f"q\n{_n(x0)} {_n(y0)} {_n(x1 - x0)} {_n(y1 - y0)} re W n\n"
             f"{_n(c)} {_n(s)} {_n(-s)} {_n(c)} {_n(e)} {_n(f)} cm\n")
    return antes.encode("ascii"), b"\nQ\n"


def puntos_de_trazo(trazo: dict) -> list[pymupdf.Point]:
    """Los puntos de un trazo de `get_drawings()` (extremos, puntos de control, esquinas)."""
    puntos = []
    for item in trazo["items"]:
        tipo = item[0]
        if tipo == "l":
            puntos += [item[1], item[2]]
        elif tipo == "c":
            puntos += [item[1], item[2], item[3], item[4]]
        elif tipo == "re":
            r = item[1]
            puntos += [r.tl, r.tr, r.br, r.bl]
        elif tipo == "qu":
            q = item[1]
            puntos += [q.ul, q.ur, q.lr, q.ll]
    return puntos


def limites_por_puntos(trazos: list[dict], transformar=None) -> RectMM | None:
    """Caja (mm, Y como venga) de los puntos de los trazos. `transformar(x_mm, y_mm)` lleva cada punto
    (pasado a mm) a otro sistema; sin ella, queda en mm del mismo sistema. None si no hay puntos."""
    xs, ys = [], []
    for t in trazos:
        for p in puntos_de_trazo(t):
            x, y = pt_a_mm(p.x), pt_a_mm(p.y)
            if transformar is not None:
                x, y = transformar(x, y)
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _n(v: float) -> str:
    """Número para el contenido del PDF: sin notación científica."""
    texto = f"{v:.9f}".rstrip("0").rstrip(".")
    return "0" if texto in ("-0", "") else texto
