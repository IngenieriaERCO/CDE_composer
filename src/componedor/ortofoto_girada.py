"""La ortofoto en un detalle con ventana GIRADA (proyecto versión 10, subfase R4).

La foto va georreferenciada con el dibujo: gira igual que él y se recorta al recuadro, que no gira.
Se hace como con el dibujo (ventana_pdf.py), sin rasterizar nada más que la propia foto:

1. En el marco del dibujo SIN girar, la caja que cubre el recuadro con cualquier esquina
   (`ventana_detalle.region_sin_girar`; la pone `componer` en `DetalleOrtofoto.region`). Ahí el CAD
   va derecho: los mosaicos se arman como sin giro (`ortofoto_pdf.cuadricula`, a los mismos ppp del
   papel: el giro no cambia la resolución).
2. Solo se pintan los mosaicos que TOCAN el recuadro (las esquinas de esa caja quedan fuera de él):
   de la ortofoto se lee solo lo que se ve.
3. Los mosaicos (JPEG, con su máscara si hace falta) van a una página auxiliar del tamaño de esa caja,
   y la página se pone en la hoja con `ventana_pdf.insertar_girado`: girada alrededor del centro del
   recuadro y recortada a él. Los JPEG entran tal cual (DCTDecode).

Cobertura: la parte del RECUADRO con foto (no de la caja). Si la ventana pide foto que no está en el
GeoTIFF, esa parte sale en blanco y se avisa con cuánto.

Verificación (`verificar_girados`): en el PDF guardado, cada mosaico es un JPEG con sus esquinas donde
deben quedar ya giradas (±0,1 mm).
"""

import math

import numpy as np
import pymupdf
from rasterio.crs import CRS

from componedor.formato import RectMM
from componedor.ortofoto_pdf import (
    TOL_MM,
    DetalleOrtofoto,
    GiroOrtofoto,
    InformeOrtofoto,
    MosaicoPuesto,
    caja_cad,
    cuadricula,
    en_metros,
    jpeg,
    mascara_png,
)
from componedor.ortofoto_render import Fuente, pintar
from componedor.transformaciones import PuntoMM, rect_papel_a_pdf
from componedor.unidades import mm_a_pt, pt_a_mm
from componedor.ventana_detalle import esquinas, girar, poligono_sin_girar
from componedor.ventana_pdf import insertar_girado

COMPLETA = 0.9995  # desde aquí la foto cubre el recuadro (como el editor)


def _ejes(puntos: list[PuntoMM]) -> list[tuple[float, float]]:
    return [(b[1] - a[1], a[0] - b[0]) for a, b in zip(puntos, puntos[1:] + puntos[:1])]


def toca(rect: RectMM, poligono: list[PuntoMM]) -> bool:
    """¿El rectángulo (sin girar) y el polígono convexo se tocan? (ejes separadores)."""
    cuadro = esquinas(rect)
    for eje in [(1.0, 0.0), (0.0, 1.0)] + _ejes(poligono):
        a = [p[0] * eje[0] + p[1] * eje[1] for p in cuadro]
        b = [p[0] * eje[0] + p[1] * eje[1] for p in poligono]
        if max(a) <= min(b) or max(b) <= min(a):
            return False
    return True


def dentro_del_recuadro(rect: RectMM, ancho: int, alto: int, giro: GiroOrtofoto) -> np.ndarray:
    """(alto, ancho) bool: qué píxeles de un mosaico (su centro, en `rect` sin girar) caen en el recuadro
    una vez girados."""
    x0, y0, x1, y1 = rect
    xs = x0 + (np.arange(ancho) + 0.5) * (x1 - x0) / ancho
    ys = y1 - (np.arange(alto) + 0.5) * (y1 - y0) / alto
    gx, gy = np.meshgrid(xs, ys)
    c, s = math.cos(giro.angulo), math.sin(giro.angulo)
    dx, dy = gx - giro.centro_mm[0], gy - giro.centro_mm[1]
    px = giro.centro_mm[0] + c * dx - s * dy
    py = giro.centro_mm[1] + s * dx + c * dy
    r = giro.recuadro_mm
    return (px >= r[0]) & (px <= r[2]) & (py >= r[1]) & (py <= r[3])


def poner_girada(page: pymupdf.Page, alto_hoja_mm: float, det: DetalleOrtofoto, fuente: Fuente,
                 crs_dibujo: CRS, informe: InformeOrtofoto, lado: int) -> None:
    """Pone la ortofoto de un detalle con ventana girada (ppp, calidad y opacidad: los de `informe`, al que
    se agregan sus mosaicos, su cobertura y sus avisos)."""
    giro, region = det.giro, det.recorte
    caja = caja_cad(region, det.ocupado, det.matriz)
    if caja is None:
        informe.avisos.append(f"Detalle '{det.id}': su dibujo está girado en la página "
                              f"(matriz con giro): no lleva ortofoto.")
        return
    (ancho, alto), mosaicos = cuadricula(region, informe.ppp, lado)
    informe.px[det.id] = (ancho, alto)
    factor = fuente.factor(en_metros(caja, det.mm_por_unidad), ancho, alto, crs_dibujo)
    poligono = poligono_sin_girar(giro.recuadro_mm, giro.centro_mm, giro.angulo)
    ancho_mm, alto_mm = region[2] - region[0], region[3] - region[1]
    en_recuadro = cubiertos = 0
    puestos = []
    with pymupdf.open() as aux:
        hoja_aux = aux.new_page(width=mm_a_pt(ancho_mm), height=mm_a_pt(alto_mm))
        for m in mosaicos:
            if not toca(m.rect_mm, poligono):
                continue
            sub = en_metros(caja_cad(m.rect_mm, det.ocupado, det.matriz), det.mm_por_unidad)
            w, h = m.columnas[1] - m.columnas[0], m.filas[1] - m.filas[0]
            rgb, alfa = pintar(fuente, sub, w, h, crs_dibujo, factor)
            dentro = dentro_del_recuadro(m.rect_mm, w, h, giro)
            en_recuadro += int(np.count_nonzero(dentro))
            n = int(np.count_nonzero((alfa > 0) & dentro))
            cubiertos += n
            if n == 0:
                continue
            datos = jpeg(rgb, informe.calidad_jpeg)
            completa = bool((alfa > 0).all()) and informe.opacidad >= 1.0
            mascara = None if completa else mascara_png(alfa, informe.opacidad)
            r = m.rect_mm
            en_aux = (r[0] - region[0], r[1] - region[1], r[2] - region[0], r[3] - region[1])
            hoja_aux.insert_image(rect_papel_a_pdf(en_aux, alto_mm), stream=datos, mask=mascara,
                                  keep_proportion=False)
            puestos.append(MosaicoPuesto(det.id, r, (w, h), len(datos), mascara is not None, giro))
        if puestos:
            insertar_girado(page, alto_hoja_mm, aux, region[:2], (ancho_mm, alto_mm), giro.centro_mm,
                            giro.angulo, giro.recuadro_mm)
    informe.mosaicos += puestos
    cobertura = cubiertos / en_recuadro if en_recuadro else 0.0
    informe.cobertura[det.id] = cobertura
    if cobertura == 0:
        informe.avisos.append(f"La ortofoto no cubre el detalle '{det.id}'.")
    elif cobertura < COMPLETA:
        informe.avisos.append(f"Detalle '{det.id}': la ventana pide ortofoto que no está en el GeoTIFF: "
                              f"~{max(0.1, (1 - cobertura) * 100):.1f} % del recuadro sale sin foto (en "
                              f"blanco).")
    if det.tiene_fondo:
        informe.avisos.append(f"El detalle '{det.id}' tiene fondo blanco de página (paquete "
                              f"antiguo): tapa la ortofoto. Vuelva a exportarlo.")


def esquinas_en_hoja(m: MosaicoPuesto, alto_hoja_mm: float) -> list[tuple[float, float]]:
    """Dónde deben quedar, en puntos PDF (Y abajo), las esquinas arriba-izquierda, arriba-derecha y
    abajo-izquierda del mosaico girado."""
    x0, y0, x1, y1 = m.rect_mm
    salida = []
    for p in ((x0, y1), (x1, y1), (x0, y0)):
        x, y = girar(p, m.giro.centro_mm, m.giro.angulo)
        salida.append((mm_a_pt(x), mm_a_pt(alto_hoja_mm - y)))
    return salida


def esquinas_de_imagen(transformacion) -> list[tuple[float, float]]:
    """Las mismas esquinas de una imagen del PDF, de su matriz (get_image_info: el cuadrado unidad, con
    (0, 0) arriba a la izquierda, → la página)."""
    a, b, c, d, e, f = transformacion
    return [(e, f), (a + e, b + f), (c + e, d + f)]


def verificar_girados(page: pymupdf.Page, mosaicos: list[MosaicoPuesto], alto_hoja_mm: float) -> list[str]:
    """Cada mosaico girado: un JPEG con sus esquinas donde deben quedar (±0,1 mm)."""
    doc = page.parent
    imagenes = [(esquinas_de_imagen(i["transform"]), doc.xref_get_key(i["xref"], "Filter")[1])
                for i in page.get_image_info(xrefs=True) if i.get("xref")]
    problemas = []
    for m in mosaicos:
        esperadas = esquinas_en_hoja(m, alto_hoja_mm)
        filtros = [f for puntos, f in imagenes
                   if max(pt_a_mm(math.dist(p, q)) for p, q in zip(puntos, esperadas)) <= TOL_MM]
        if not filtros:
            problemas.append(f"ortofoto del detalle '{m.detalle}': falta el mosaico girado de "
                             f"X {m.rect_mm[0]:.2f} a {m.rect_mm[2]:.2f}, Y {m.rect_mm[1]:.2f} a "
                             f"{m.rect_mm[3]:.2f} mm (sin girar)")
        elif "/DCTDecode" not in filtros:
            problemas.append(f"ortofoto del detalle '{m.detalle}': el mosaico girado de X "
                             f"{m.rect_mm[0]:.2f}, Y {m.rect_mm[1]:.2f} mm no quedó en JPEG")
    return problemas
