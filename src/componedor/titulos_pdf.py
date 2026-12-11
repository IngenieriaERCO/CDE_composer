"""Marco con fondo blanco de los cuadros de título de los detalles, en el PDF (vector).

Cada marco es UN camino rectangular con relleno blanco y borde negro de 0,254 mm («fs»: pesa 2 en
el conteo de trazos de comprobacion_dibujo). Va encima de los detalles, las tablas y la ortofoto y
debajo de los textos (que escribe textos_pdf con los demás). Un cuadro sin marco no dibuja nada.
"""

import pymupdf

from componedor.etiquetas_escala import CuadroPuesto
from componedor.titulo_detalle import GROSOR_MARCO_MM
from componedor.transformaciones import rect_papel_a_pdf
from componedor.unidades import mm_a_pt

TOL_MM = 0.1


def con_marco(cuadros: list[CuadroPuesto]) -> list[CuadroPuesto]:
    return [c for c in cuadros if c.marco]


def peso_marcos(cuadros: list[CuadroPuesto]) -> int:
    """Trazos que suman los marcos (relleno y borde por separado)."""
    return 2 * len(con_marco(cuadros))


def dibujar_marcos(page: pymupdf.Page, cuadros: list[CuadroPuesto], alto_hoja_mm: float) -> None:
    for c in con_marco(cuadros):
        page.draw_rect(rect_papel_a_pdf(c.rect, alto_hoja_mm), color=(0, 0, 0), fill=(1, 1, 1),
                       width=mm_a_pt(GROSOR_MARCO_MM))


def verificar_marcos(cuadros: list[CuadroPuesto], trazos: list[dict], alto_hoja_mm: float) -> list[str]:
    """Los trazos de los marcos (en el orden en que se dibujaron), medidos en el PDF guardado."""
    marcos = con_marco(cuadros)
    if len(trazos) != len(marcos):
        return [f"cuadros de título: se esperaban {len(marcos)} marco(s) y en el PDF hay {len(trazos)} trazo(s)"]
    problemas = []
    tol = mm_a_pt(TOL_MM)
    for c, t in zip(marcos, trazos):
        esperado = rect_papel_a_pdf(c.rect, alto_hoja_mm)
        medido = pymupdf.Rect(t["rect"])
        # get_drawings() da el rectángulo del camino (sin el medio grosor del borde).
        diferencia = max(abs(a - b) for a, b in zip(medido, esperado))
        blanco = tuple(t.get("fill") or ()) == (1.0, 1.0, 1.0)
        negro = tuple(t.get("color") or ()) == (0.0, 0.0, 0.0)
        grosor = abs((t.get("width") or 0) - mm_a_pt(GROSOR_MARCO_MM)) <= mm_a_pt(0.01)
        if diferencia > tol or not (blanco and negro and grosor):
            problemas.append(f"cuadro de título de '{c.id}': el marco no quedó en su sitio o no es "
                             f"negro de {GROSOR_MARCO_MM} mm con fondo blanco (diferencia "
                             f"{diferencia * 25.4 / 72:.3f} mm)")
    return problemas
