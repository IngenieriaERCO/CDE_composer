"""Dibuja las rosas de 8 puntas (R3) en la hoja y verifica dónde quedaron. Todo vector: las líneas y los
arcos (como curvas de Bézier) van en un trazo negro; los triángulos sombreados y las letras (sus
contornos), en un relleno negro."""

import math

import pymupdf

from componedor.comprobacion_dibujo import peso_trazos
from componedor.formato import RectMM
from componedor.rosa_detalle import RosaColocada, transformacion
from componedor.unidades import mm_a_pt
from componedor.ventana_pdf import limites_por_puntos

NEGRO = (0.0, 0.0, 0.0)
TOL_MM = 0.1


def _arco_bezier(arco: dict) -> list[tuple]:
    """Un arco (antihorario de `desde` a `hasta`, grados) como curvas de Bézier de hasta 90° cada una:
    [(p0, p1, p2, p3), ...] en las unidades de la geometría."""
    (cx, cy), r = arco["centro"], arco["radio"]
    a0 = math.radians(arco["desde"])
    barrido = math.radians((arco["hasta"] - arco["desde"]) % 360 or 360)
    n = max(1, math.ceil(barrido / (math.pi / 2) - 1e-9))
    d = barrido / n
    k = 4 / 3 * math.tan(d / 4)
    curvas = []
    for i in range(n):
        t0, t1 = a0 + d * i, a0 + d * (i + 1)
        p0 = (cx + r * math.cos(t0), cy + r * math.sin(t0))
        p3 = (cx + r * math.cos(t1), cy + r * math.sin(t1))
        p1 = (p0[0] - k * r * math.sin(t0), p0[1] + k * r * math.cos(t0))
        p2 = (p3[0] + k * r * math.sin(t1), p3[1] - k * r * math.cos(t1))
        curvas.append((p0, p1, p2, p3))
    return curvas


def _rutas(geo: dict) -> tuple[list[list], list[list]]:
    """(trazos, rellenos) como listas de subrutas [("m", p), ("l", p), ("c", p1, p2, p3)] en unidades de
    la geometría."""
    trazos = []
    for linea in geo["lineas"]:
        trazos.append([("m", tuple(linea[0]))] + [("l", tuple(p)) for p in linea[1:]])
    for arco in geo["arcos"]:
        curvas = _arco_bezier(arco)
        trazos.append([("m", curvas[0][0])] + [("c", c[1], c[2], c[3]) for c in curvas])
    rellenos = [[("m", tuple(r[0]))] + [("l", tuple(p)) for p in r[1:]] for r in geo["rellenos"]]
    for letra in geo["letras"]:
        actual = None
        for op in letra["trazos"]:
            if op[0] == "m":
                actual = [("m", (op[1], op[2]))]
                rellenos.append(actual)
            elif op[0] == "l":
                actual.append(("l", (op[1], op[2])))
            elif op[0] == "c":
                actual.append(("c", (op[1], op[2]), (op[3], op[4]), (op[5], op[6])))
    return trazos, rellenos


def _dibujar_rutas(forma: pymupdf.Shape, rutas: list[list], a_pagina) -> list[tuple[float, float]]:
    """Las subrutas en la forma; devuelve los puntos emitidos (mm de papel) para la verificación."""
    puntos = []
    for ruta in rutas:
        actual = None
        for op in ruta:
            pts = [a_pagina(*p) for p in op[1:]]
            puntos += [q[1] for q in pts]
            if op[0] == "m":
                actual = pts[0][0]
            elif op[0] == "l":
                forma.draw_line(actual, pts[0][0])
                actual = pts[0][0]
            else:
                forma.draw_bezier(actual, pts[0][0], pts[1][0], pts[2][0])
                actual = pts[2][0]
    return puntos


def dibujar_rosa_detalle(pagina: pymupdf.Page, geo: dict, rosa: RosaColocada, alto_hoja_mm: float) -> RectMM:
    """Dibuja una rosa; devuelve la caja (mm de papel) de los puntos emitidos (extremos y puntos de control),
    la misma que mide `verificar_rosa_detalle`."""
    t = transformacion(rosa.centro_mm, rosa.diametro_mm, rosa.giro_grados)

    def a_pagina(x, y):
        px, py = t(x, y)
        return pymupdf.Point(mm_a_pt(px), mm_a_pt(alto_hoja_mm - py)), (px, py)
    trazos, rellenos = _rutas(geo)
    forma = pagina.new_shape()
    puntos = _dibujar_rutas(forma, trazos, a_pagina)
    forma.finish(color=NEGRO, width=mm_a_pt(float(geo["grosor_mm"])), closePath=False, lineCap=1, lineJoin=1)
    puntos += _dibujar_rutas(forma, rellenos, a_pagina)
    forma.finish(color=None, fill=NEGRO, closePath=False, even_odd=False)
    forma.commit(overlay=True)
    xs, ys = zip(*puntos)
    return min(xs), min(ys), max(xs), max(ys)


def peso_rosa_detalle(geo: dict, rosa: RosaColocada, ancho_mm: float, alto_mm: float) -> int:
    """Cuántos trazos (relleno y borde por separado) deja una rosa: se dibuja en una hoja aparte."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=mm_a_pt(ancho_mm), height=mm_a_pt(alto_mm))
        dibujar_rosa_detalle(p, geo, rosa, alto_mm)
        return peso_trazos(p.get_drawings())


def verificar_rosa_detalle(rosa: RosaColocada, esperada: RectMM, propios: list[dict], alto_hoja_mm: float) -> list[str]:
    """Los puntos de los trazos de la rosa donde debían quedar (±0,1 mm)."""
    medida = limites_por_puntos(propios, lambda x, y: (x, alto_hoja_mm - y))
    numero = rosa.indice + 1
    if medida is None:
        return [f"rosa {numero}: no tiene trazos que medir"]
    diferencia = max(abs(a - b) for a, b in zip(medida, esperada))
    if diferencia <= TOL_MM:
        return []
    return [(f"rosa {numero}: quedó en ({medida[0]:.2f}, {medida[1]:.2f}, {medida[2]:.2f}, {medida[3]:.2f}) mm y "
            f"debía quedar en ({esperada[0]:.2f}, {esperada[1]:.2f}, {esperada[2]:.2f}, {esperada[3]:.2f}) mm "
            f"(diferencia máx. {diferencia:.3f} mm, tolerancia ±{TOL_MM} mm)")]
