"""Cuadrícula de coordenadas en una ventana GIRADA (proyecto versión 10, subfase R4).

Las líneas de Este y de Norte son rectas del DIBUJO: giran con él y quedan oblicuas en la hoja,
recortadas al recuadro de la ventana (que no gira). El intervalo es el de la hoja, como sin giro.

- Qué líneas: las de la caja CAD que cubre el recuadro (sus 4 esquinas llevadas al dibujo a través
  de la ventana: pan y giro). Cada una se lleva al papel por sus dos extremos y se recorta al
  recuadro; la que no lo toca no va.
- Etiquetas: una en cada punto donde la línea cruza el borde del recuadro, HORIZONTALES (se leen
  sin girar la cabeza) y por fuera. Arriba y abajo, centradas en el cruce y en la franja de 10 mm,
  como sin giro. A la izquierda y a la derecha, a `SEPARACION_LADO_MM` del borde y centradas en Y en
  el cruce: una etiqueta mide unos 20 mm, más que la franja; si se sale del marco o choca con algo,
  se omite y se avisa (las mismas reglas que sin giro).

Estilo (grosor, fuente, formato «4705900.000») y avisos: los de cuadricula.py.
"""

from componedor.cad_a_papel import MatrizCad, cad_a_papel
from componedor.cuadricula import (
    BANDA_MM,
    Etiqueta,
    InformeCuadricula,
    altura_mm,
    ancho_texto_mm,
    caja_en_metros,
    cerrar,
    elegir_etiquetas,
    texto_coordenada,
    valores,
)
from componedor.formato import RectMM
from componedor.fuente import Fuente
from componedor.ortofoto_pdf import caja_cad
from componedor.transformaciones import PuntoMM
from componedor.ventana_detalle import girar, region_sin_girar

SEPARACION_LADO_MM = 1.0  # de una etiqueta de la izquierda o la derecha al borde del recuadro
TOL_BORDE_MM = 1e-6


def recortar(p: PuntoMM, q: PuntoMM, rect: RectMM) -> tuple[PuntoMM, PuntoMM] | None:
    """El trozo del segmento p–q dentro de `rect` (Liang–Barsky), o None si no lo toca."""
    x0, y0, x1, y1 = rect
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for d, dist in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(d) < 1e-15:
            if dist < 0:
                return None
            continue
        t = dist / d
        if d < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    a = (p[0] + t0 * dx, p[1] + t0 * dy)
    b = (p[0] + t1 * dx, p[1] + t1 * dy)
    if abs(b[0] - a[0]) + abs(b[1] - a[1]) < 1e-9:
        return None
    return a, b


def lado(punto: PuntoMM, rect: RectMM) -> str:
    """Por qué lado del recuadro sale la línea en `punto` (un punto de su borde): el más cercano."""
    x, y = punto
    distancias = {"izquierda": abs(x - rect[0]), "derecha": abs(x - rect[2]),
                  "abajo": abs(y - rect[1]), "arriba": abs(y - rect[3])}
    return min(distancias, key=distancias.get)


def etiqueta_en_borde(eje: str, texto: str, punto: PuntoMM, rect: RectMM, ancho: float,
                      alto: float) -> Etiqueta:
    """La etiqueta horizontal junto al cruce `punto` de la línea con el borde de `rect`, por fuera."""
    x, y = punto
    donde = lado(punto, rect)
    if donde in ("abajo", "arriba"):
        centro = rect[1] - BANDA_MM / 2 if donde == "abajo" else rect[3] + BANDA_MM / 2
        y0 = centro - alto / 2
        return Etiqueta(eje, texto, (x - ancho / 2, y0, x + ancho / 2, y0 + alto), (x - ancho / 2, y0), 0)
    x0 = rect[0] - SEPARACION_LADO_MM - ancho if donde == "izquierda" else rect[2] + SEPARACION_LADO_MM
    return Etiqueta(eje, texto, (x0, y - alto / 2, x0 + ancho, y + alto / 2), (x0, y - alto / 2), 0)


def armar_girada(ident: str, ventana: RectMM, centro: PuntoMM, angulo: float, pagina: RectMM,
                 matriz: MatrizCad, mm_por_unidad: float, intervalo_m: float,
                 obstaculos: list[RectMM] = (), limite: RectMM | None = None,
                 fuente: Fuente | None = None) -> InformeCuadricula:
    """La cuadrícula de un detalle con ventana girada. `ventana`: el recuadro (mm de papel); `centro` y
    `angulo` (radianes, antihorario positivo): el giro; `pagina`: la página del paquete SIN girar en la hoja
    (con el pan), con su `matriz` cad_to_page. `limite`: de donde no puede salir una etiqueta (el marco)."""
    informe = InformeCuadricula(ident, ventana, intervalo_m)
    derecha = region_sin_girar(ventana, centro, angulo)
    caja_m = caja_en_metros(informe, caja_cad(derecha, pagina, matriz), mm_por_unidad)
    if caja_m is None:
        return informe
    k = mm_por_unidad / 1000.0
    alto_pagina = pagina[3] - pagina[1]

    def a_papel(x_m: float, y_m: float) -> PuntoMM:
        return girar(cad_a_papel(x_m / k, y_m / k, pagina[:2], alto_pagina, matriz), centro, angulo)

    h = altura_mm(fuente)
    candidatas = []
    for eje, lista, linea in (
            ("E", valores(caja_m[0], caja_m[2], intervalo_m), lambda e: (a_papel(e, caja_m[1]), a_papel(e, caja_m[3]))),
            ("N", valores(caja_m[1], caja_m[3], intervalo_m), lambda n: (a_papel(caja_m[0], n), a_papel(caja_m[2], n)))):
        for valor in lista:
            trozo = recortar(*linea(valor), ventana)
            if trozo is None:
                continue
            (informe.este if eje == "E" else informe.norte).append(valor)
            informe.lineas_mm.append((*trozo[0], *trozo[1]))
            texto = texto_coordenada(valor)
            w = ancho_texto_mm(texto, fuente)
            candidatas += [etiqueta_en_borde(eje, texto, p, ventana, w, h) for p in trozo]
    elegir_etiquetas(informe, candidatas, list(obstaculos), limite)
    cerrar(informe, intervalo_m / k * abs(matriz.a))
    return informe
