"""El recorte de un detalle en la hoja: el dibujo más un margen, no la página entera.

El Exportador entrega cada detalle en una página con un borde blanco alrededor del dibujo
(`margin_mm` de la carga, 5 mm). Ese borde ocupaba espacio del A1. Al componer, la página se
recorta a

    recorte = page_bounds_mm agrandado `margen_mm` por lado, sin salirse de la página

(mm de la página del detalle, origen arriba a la izquierda, Y hacia abajo, como el manifiesto).
El recorte se hace con `show_pdf_page(clip=…)`: el detalle sigue siendo vector, solo se ve
menos página. Con 0 mm el corte cae justo en el borde del dibujo (la mitad del grosor de una
línea del borde puede quedar fuera).

`posicion_mm` del plano sigue siendo la esquina inferior izquierda de la PÁGINA entera del
paquete: el dibujo no se mueve al cambiar el margen, solo cambia lo que se ve. Lo visible en la
hoja es `visible_en_papel`; eso es lo que debe quedar dentro del área de dibujo.

Un bloque CON ortofoto (paquete con `selection.window`) se recorta también a su recuadro más el
margen (`recorte_ventana`): el recuadro puede ir más allá del dibujo («Ajustar recuadro» hacia
afuera) y ahí va la foto con su cuadrícula, igual que en el editor. Nunca menos que el dibujo más el
margen, y lo agregado sin salir del área de dibujo.
"""

from componedor.cad_a_papel import limites_dibujo_en_papel
from componedor.formato import RectMM

MARGEN_POR_DEFECTO_MM = 1.0
MARGEN_MAXIMO_MM = 50.0


def recorte_pagina(tamano_pagina_mm: tuple[float, float], limites_pagina_mm: RectMM,
                   margen_mm: float) -> RectMM:
    """El rectángulo de la página que se ve (mm de la página, Y abajo)."""
    ancho, alto = tamano_pagina_mm
    x0, y0, x1, y1 = limites_pagina_mm
    return (max(0.0, x0 - margen_mm), max(0.0, y0 - margen_mm),
            min(ancho, x1 + margen_mm), min(alto, y1 + margen_mm))


def recorte_ventana(tamano_pagina_mm: tuple[float, float], limites_pagina_mm: RectMM,
                    ventana_mm: RectMM, margen_mm: float,
                    zona_pagina_mm: RectMM | None = None) -> RectMM:
    """Un bloque con ortofoto: su recuadro (la ventana que se exportó, que puede ser más grande que el
    dibujo) más el margen, donde se ve la foto, pero nunca menos que su dibujo más el margen (en
    paquetes viejos algún texto o relleno se sale de la ventana: no se corta). Lo que agrega el
    recuadro no pasa de `zona_pagina_mm` (el área de dibujo en mm de la página), para que un plano
    viejo no quede fuera del área. Todo en mm de la página, Y abajo."""
    dibujo = recorte_pagina(tamano_pagina_mm, limites_pagina_mm, margen_mm)
    v = recorte_pagina(tamano_pagina_mm, ventana_mm, margen_mm)
    if zona_pagina_mm is not None:
        z = zona_pagina_mm
        v = (max(v[0], z[0]), max(v[1], z[1]), min(v[2], z[2]), min(v[3], z[3]))
        if v[2] <= v[0] or v[3] <= v[1]:
            return dibujo
    return (min(dibujo[0], v[0]), min(dibujo[1], v[1]), max(dibujo[2], v[2]), max(dibujo[3], v[3]))


def zona_en_pagina(zona: RectMM, alto_pagina_mm: float, posicion_mm: tuple[float, float]) -> RectMM:
    """La zona (mm de papel, Y arriba) en mm de la página del detalle (Y abajo), con la página en
    `posicion_mm` (su esquina inferior izquierda)."""
    x, y = posicion_mm
    return (zona[0] - x, alto_pagina_mm - (zona[3] - y), zona[2] - x, alto_pagina_mm - (zona[1] - y))


def visible_en_papel(recorte: RectMM, alto_pagina_mm: float,
                     posicion_mm: tuple[float, float]) -> RectMM:
    """Lo que se ve en la hoja (mm de papel, Y arriba) con la página en `posicion_mm`."""
    return limites_dibujo_en_papel(recorte, alto_pagina_mm, posicion_mm)


def posicion_centrada_recorte(recorte: RectMM, alto_pagina_mm: float,
                              zona: RectMM) -> tuple[float, float]:
    """Esquina inferior izquierda de la PÁGINA que deja lo visible centrado en la zona."""
    x0, y0, x1, y1 = visible_en_papel(recorte, alto_pagina_mm, (0.0, 0.0))
    return ((zona[0] + zona[2]) / 2 - (x0 + x1) / 2, (zona[1] + zona[3]) / 2 - (y0 + y1) / 2)


def tamano_visible(recorte: RectMM) -> tuple[float, float]:
    return recorte[2] - recorte[0], recorte[3] - recorte[1]


def cabe_recortado(tamano_pagina_mm: tuple[float, float], limites_pagina_mm: RectMM,
                   margen_mm: float, zona: RectMM) -> bool:
    """¿Cabe en la zona lo que se ve del detalle (su dibujo más el margen)?"""
    from componedor.colocar import exceso_de_tamano  # aquí: colocar importa pymupdf

    recorte = recorte_pagina(tamano_pagina_mm, limites_pagina_mm, margen_mm)
    return exceso_de_tamano(tamano_visible(recorte), zona) == (0.0, 0.0)


def margen_valido(valor) -> bool:
    """Un margen de 0 a MARGEN_MAXIMO_MM mm (número, no booleano)."""
    return (not isinstance(valor, bool) and isinstance(valor, (int, float))
            and 0 <= valor <= MARGEN_MAXIMO_MM)
