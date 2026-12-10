"""Ventana de un detalle (proyecto versión 10, subfase R1): recuadro fijo, dibujo con pan y giro.

Como una ventana gráfica de AutoCAD: el RECUADRO queda quieto en la hoja y el dibujo se mueve
(pan) y gira dentro de él; lo que cae fuera del recuadro no se ve. En cada detalle exportado:

    "ventana": {"centro_mm": [x, y], "tamano_mm": [ancho, alto],
                "centro_cad": [X, Y], "giro_grados": 59.4}

- `centro_mm`: el centro del recuadro en la hoja (mm de papel, origen abajo a la izquierda, Y
  arriba). `tamano_mm`: su ancho y alto en el papel. El recuadro nunca gira.
- `centro_cad`: el punto del dibujo (unidades CAD del paquete) que queda en el centro del
  recuadro: el «pan».
- `giro_grados` (opcional, 0 por defecto): cuánto gira el dibujo alrededor del centro del
  recuadro. El sentido lo fija `SIGNO_GIRO` (un solo lugar, sin confirmar todavía: se comprueba
  contra el plano original en R5).
- La escala es la del paquete (1:N del manifiesto): la ventana no reescala.

Un detalle con ventana no lleva `posicion_mm`, `centrar` ni `margen_mm` (el recuadro decide lo
que se ve). Con giro 0 equivale a colocar la página y recortarla al recuadro (`recorte_en_pagina`),
así la ortofoto y la cuadrícula siguen funcionando; con giro, lo coloca `ventana_pdf.py`.
"""

import math
from dataclasses import dataclass

from componedor.cad_a_papel import MatrizCad, origen_para_ancla
from componedor.formato import RectMM
from componedor.transformaciones import PuntoMM, punto_pagina_a_papel

# +1: un giro positivo gira el dibujo en sentido ANTIHORARIO en el papel (como el ángulo de giro
# de una ventana gráfica de AutoCAD); -1: horario. Sin confirmar: se verifica en R5 contra la
# hoja 02 del plano original.
SIGNO_GIRO = 1
CLAVES_VENTANA = {"centro_mm", "tamano_mm", "centro_cad", "giro_grados"}
TAMANO_MAXIMO_MM = 2000.0
GIRO_MAXIMO = 360.0
SIN_GIRO = 1e-9  # grados: menos que esto es «sin giro»


@dataclass(frozen=True)
class VentanaPlano:
    centro_mm: PuntoMM  # centro del recuadro en la hoja (mm de papel, Y arriba)
    tamano_mm: tuple[float, float]  # ancho y alto del recuadro en el papel
    centro_cad: PuntoMM  # punto CAD que queda en el centro del recuadro (pan)
    giro_grados: float = 0.0

    @property
    def rect(self) -> RectMM:
        """El recuadro en la hoja (mm de papel): no gira."""
        (cx, cy), (w, h) = self.centro_mm, self.tamano_mm
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    @property
    def girada(self) -> bool:
        return abs(self.giro_grados) > SIN_GIRO


def leer_ventana(valor, donde: str, errores: list[str]) -> VentanaPlano | None:
    """Valida "ventana" de un detalle; los problemas van a `errores` (con la ruta del campo)."""
    if not isinstance(valor, dict):
        errores.append(f"{donde}.ventana: se esperaba {{\"centro_mm\", \"tamano_mm\", \"centro_cad\", "
                       f"\"giro_grados\"}}")
        return None
    n = len(errores)
    for clave in sorted(set(valor) - CLAVES_VENTANA):
        errores.append(f"{donde}.ventana.{clave}: campo no reconocido (campos válidos: "
                       f"{', '.join(sorted(CLAVES_VENTANA))})")
    centro = _par(valor, "centro_mm", donde, errores, "[x, y] en mm de la hoja")
    centro_cad = _par(valor, "centro_cad", donde, errores, "[X, Y] en unidades del dibujo")
    tamano = _par(valor, "tamano_mm", donde, errores, "[ancho, alto] en mm")
    if tamano is not None and not all(0 < v <= TAMANO_MAXIMO_MM for v in tamano):
        errores.append(f"{donde}.ventana.tamano_mm: el ancho y el alto deben ser mayores que 0 y de "
                       f"hasta {TAMANO_MAXIMO_MM:g} mm; tiene {list(tamano)}")
    giro = valor.get("giro_grados", 0)
    if not (_numero(giro) and -GIRO_MAXIMO <= giro <= GIRO_MAXIMO):
        errores.append(f"{donde}.ventana.giro_grados: se esperaba un número de {-GIRO_MAXIMO:g} a "
                       f"{GIRO_MAXIMO:g}; tiene {giro!r}")
    if len(errores) > n:
        return None
    return VentanaPlano(centro, tamano, centro_cad, float(giro))


def ventana_para_guardar(v: VentanaPlano) -> dict:
    """La ventana como va en el plano.json (sin giro, sin la clave)."""
    datos = {"centro_mm": list(v.centro_mm), "tamano_mm": list(v.tamano_mm),
             "centro_cad": list(v.centro_cad)}
    if v.girada:
        datos["giro_grados"] = v.giro_grados
    return datos


def origen_pagina(v: VentanaPlano, matriz: MatrizCad, alto_pagina_mm: float) -> PuntoMM:
    """Esquina inferior izquierda de la página del paquete SIN girar, con `centro_cad` en el centro
    del recuadro. El giro se hace después, alrededor de ese centro."""
    return origen_para_ancla(v.centro_cad, v.centro_mm, matriz, alto_pagina_mm)


def angulo_papel(v: VentanaPlano) -> float:
    """Ángulo en radianes, antihorario positivo en el papel (Y arriba)."""
    return math.radians(SIGNO_GIRO * v.giro_grados)


def girar(punto: PuntoMM, centro: PuntoMM, angulo: float) -> PuntoMM:
    """Gira `punto` alrededor de `centro` (mm de papel, Y arriba); `angulo` en radianes,
    antihorario positivo."""
    c, s = math.cos(angulo), math.sin(angulo)
    dx, dy = punto[0] - centro[0], punto[1] - centro[1]
    return centro[0] + c * dx - s * dy, centro[1] + s * dx + c * dy


def esquinas(rect: RectMM) -> list[PuntoMM]:
    """Las 4 esquinas de un rectángulo, en orden (abajo-izquierda, abajo-derecha, arriba-derecha, arriba-izquierda)."""
    x0, y0, x1, y1 = rect
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def poligono_sin_girar(recuadro: RectMM, centro: PuntoMM, angulo: float) -> list[PuntoMM]:
    """Las esquinas del recuadro llevadas al marco del dibujo SIN girar (giradas `-angulo` alrededor de
    `centro`): ahí la página del paquete y el CAD van derechos."""
    return [girar(p, centro, -angulo) for p in esquinas(recuadro)]


def region_sin_girar(recuadro: RectMM, centro: PuntoMM, angulo: float) -> RectMM:
    """La caja (mm de papel, sin girar) que cubre el recuadro: lo que hay que tener del dibujo (o de la
    ortofoto) para llenar el recuadro con cualquier esquina."""
    puntos = poligono_sin_girar(recuadro, centro, angulo)
    xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
    return min(xs), min(ys), max(xs), max(ys)


# Lo que se agranda la envolvente por cada lado (mm de papel) al exportar un bloque pendiente con
# ventana: cubre el redondeo de la ventana del Exportador. Igual que EditorVentana.HOLGURA_ENVOLVENTE_MM.
HOLGURA_ENVOLVENTE_MM = 0.5


def envolvente_cad(v: VentanaPlano, mm_por_unidad_cad: float,
                   holgura_mm: float = HOLGURA_ENVOLVENTE_MM) -> tuple[float, float, float, float]:
    """La región RECTA del Model Space (unidades CAD) que hay que exportar para llenar el recuadro
    de la ventana con cualquier giro: la caja de sus 4 esquinas llevadas al CAD, más `holgura_mm`
    (de papel) por cada lado. `mm_por_unidad_cad`: mm de papel por unidad CAD a la escala del bloque
    (mm por unidad / N). La página del paquete lleva además su margen, como siempre."""
    k = mm_por_unidad_cad
    x0, y0, x1, y1 = region_sin_girar(v.rect, v.centro_mm, angulo_papel(v))
    (cx, cy), (X, Y) = v.centro_mm, v.centro_cad
    return (X + (x0 - cx - holgura_mm) / k, Y + (y0 - cy - holgura_mm) / k,
            X + (x1 - cx + holgura_mm) / k, Y + (y1 - cy + holgura_mm) / k)


def pagina_a_papel(v: VentanaPlano, origen: PuntoMM, alto_pagina_mm: float):
    """Función (x, y) mm de la página del paquete (Y abajo) → mm de papel, con pan y giro."""
    angulo = angulo_papel(v)

    def transformar(x: float, y: float) -> PuntoMM:
        return girar(punto_pagina_a_papel(x, y, alto_pagina_mm, origen), v.centro_mm, angulo)
    return transformar


def cad_a_papel_girado(v: VentanaPlano, matriz: MatrizCad, alto_pagina_mm: float,
                       x: float, y: float) -> PuntoMM:
    """Punto CAD → mm de papel a través de la ventana (pan y giro)."""
    origen = origen_pagina(v, matriz, alto_pagina_mm)
    return pagina_a_papel(v, origen, alto_pagina_mm)(*matriz.cad_a_pagina(x, y))


def recorte_en_pagina(v: VentanaPlano, origen: PuntoMM, tamano_pagina_mm: tuple[float, float]
                      ) -> RectMM | None:
    """Sin giro: el recuadro en mm de la página (Y abajo), dentro de la página; None si el recuadro
    no toca la página. (Lo que el recuadro tiene fuera de la página queda en blanco: allí el
    paquete no tiene dibujo.)"""
    ancho, alto = tamano_pagina_mm
    x0, y0, x1, y1 = v.rect
    arriba = origen[1] + alto
    r = (max(x0 - origen[0], 0.0), max(arriba - y1, 0.0),
         min(x1 - origen[0], ancho), min(arriba - y0, alto))
    return r if r[2] > r[0] and r[3] > r[1] else None


def pagina_cubre_ventana(v: VentanaPlano, origen: PuntoMM, tamano_pagina_mm: tuple[float, float]
                         ) -> bool:
    """¿La página del paquete (con pan y giro) toca el recuadro? Si no, no se vería nada."""
    ancho, alto = tamano_pagina_mm
    t = pagina_a_papel(v, origen, alto)
    esquinas = [t(x, y) for x in (0.0, ancho) for y in (0.0, alto)]
    xs, ys = [p[0] for p in esquinas], [p[1] for p in esquinas]
    x0, y0, x1, y1 = v.rect
    return min(xs) < x1 and max(xs) > x0 and min(ys) < y1 and max(ys) > y0


TOL_EN_BLANCO_MM = 0.01  # lo que el recuadro puede pasarse de la página sin avisar (como el editor)


def parte_en_blanco(v: VentanaPlano, origen: PuntoMM, tamano_pagina_mm: tuple[float, float],
                    pasos: int = 40) -> float:
    """Qué parte del recuadro (0 a 1) cae fuera de la página del paquete, con pan y giro: allí el paquete no
    tiene dibujo y sale en blanco. 0 si las 4 esquinas caen dentro (±0,01 mm, el criterio del editor:
    `EditorVentana.cobertura().completa`); si no, la fracción de una rejilla de `pasos` × `pasos` puntos
    (al menos 0,001: algo sale en blanco aunque sea muy poco)."""
    ancho, alto = tamano_pagina_mm
    angulo = angulo_papel(v)
    arriba = origen[1] + alto
    t = TOL_EN_BLANCO_MM

    def dentro(px: float, py: float) -> bool:
        x, y = girar((px, py), v.centro_mm, -angulo)  # el papel sin girar
        xp, yp = x - origen[0], arriba - y  # la página (Y abajo)
        return -t <= xp <= ancho + t and -t <= yp <= alto + t
    x0, y0, x1, y1 = v.rect
    if all(dentro(px, py) for px in (x0, x1) for py in (y0, y1)):
        return 0.0
    fuera = sum(not dentro(x0 + (x1 - x0) * (i + 0.5) / pasos, y0 + (y1 - y0) * (j + 0.5) / pasos)
                for i in range(pasos) for j in range(pasos))
    return max(fuera / pasos ** 2, 0.001)


def _par(valor: dict, clave: str, donde: str, errores: list[str], que: str):
    p = valor.get(clave)
    if not (isinstance(p, list) and len(p) == 2 and all(_numero(x) for x in p)):
        errores.append(f"{donde}.ventana.{clave}: se esperaba {que} (2 números); tiene {p!r}")
        return None
    return float(p[0]), float(p[1])


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
