"""Cuadro de título de un detalle: su nombre y «ESC: 1:N» en una cajita con marco.

Como en las presentaciones del DWG original (medido en el PDF de PRGD, hoja 3, «PLANTA DE
CIMENTACIÓN / ESC: 1:35»): un texto de dos líneas centradas, MAYÚSCULAS de 2,0 mm las dos,
interlineado de AutoCAD 1,0 (5/3 de la altura entre bases), dentro de un marco de 0,254 mm con
relleno blanco, a 3,0 mm de los lados, 1,4 mm sobre las mayúsculas y 1,7 mm bajo la base.

En el plano.json (en un detalle, un detalle pendiente o una zona borrador), opcional:

    "titulo": {"texto": "PLANTA DE CIMENTACIÓN", "marco": true, "desplazamiento_mm": [0, 0]}

- `texto`: el nombre (se dibuja siempre en mayúsculas); obligatorio y no vacío.
- `marco`: opcional, true por defecto. false: solo el texto, sin marco ni fondo.
- `desplazamiento_mm`: opcional. Sin él, el cuadro va solo: centrado debajo del dibujo del
  detalle y, si ahí no cabe, encima. Con él, va corrido esos mm (X a la derecha, Y hacia arriba)
  desde su sitio de debajo, sin buscar otro.

La segunda línea («ESC: 1:N») sale con «Mostrar escala» (`etiqueta_escala`): el título la
reemplaza, nunca salen dos escalas. Sin `titulo` el detalle queda como antes (planos viejos).
"""

import math
import re
from dataclasses import dataclass

from componedor.fuente import Fuente
from componedor.maquetacion import Linea, TextoMaquetado
from componedor.transformaciones import RectMM

ALTURA_MM = 2.0
INTERLINEA_MM = ALTURA_MM * 5 / 3  # de base a base (AutoCAD, interlineado 1,0)
MARGEN_LADOS_MM = 3.0
MARGEN_ARRIBA_MM = 1.4  # del borde superior del marco a la parte alta de las mayúsculas
MARGEN_ABAJO_MM = 1.7  # de la base de la última línea al borde inferior del marco
GROSOR_MARCO_MM = 0.254
CLAVES_TITULO = ("desplazamiento_mm", "marco", "texto")
LARGO_MAXIMO = 120  # caracteres del nombre
DESPLAZAMIENTO_MAXIMO_MM = 2000.0

_PREFIJO = re.compile(r"^\d+_\d+_")
# Lo que el nombre del paquete agrega al del bloque (nombres_paquete.nombre_paquete): el hash si se
# recortó, la escala `_1-N`, la marca del estilo de impresión (`_p<6>`, `_t`) y el `_2` de un id repetido.
_SUFIJO_PAQUETE = re.compile(r"(?:_[0-9a-f]{6})?_1-\d+(?:\.\d+)?(?:_p[0-9a-f]{6})?(?:_t)?(?:_\d+)?$")


@dataclass(frozen=True)
class TituloDetalle:
    texto: str
    marco: bool = True
    desplazamiento_mm: tuple[float, float] | None = None  # None: va solo (debajo o encima)


def leer_titulo(valor, donde: str, errores: list[str]) -> TituloDetalle | None:
    """Valida la clave "titulo" de un detalle, pendiente o zona. None si tiene errores
    (anotados en `errores`)."""
    aqui = f"{donde}.titulo"
    if not isinstance(valor, dict):
        errores.append(f"{aqui}: se esperaba {{\"texto\": \"...\", \"marco\": true}}")
        return None
    n = len(errores)
    for clave in sorted(set(valor) - set(CLAVES_TITULO)):
        errores.append(f"{aqui}.{clave}: clave desconocida (se admiten {', '.join(CLAVES_TITULO)})")
    texto = valor.get("texto")
    if not isinstance(texto, str) or not texto.strip():
        errores.append(f"{aqui}.texto: se esperaba el nombre del detalle (un texto no vacío)")
    elif "\n" in texto or "\r" in texto:
        errores.append(f"{aqui}.texto: va en una sola línea")
    elif len(texto.strip()) > LARGO_MAXIMO:
        errores.append(f"{aqui}.texto: tiene {len(texto.strip())} caracteres; el máximo es {LARGO_MAXIMO}")
    marco = valor.get("marco", True)
    if not isinstance(marco, bool):
        errores.append(f"{aqui}.marco: se esperaba true o false")
    desplazamiento = valor.get("desplazamiento_mm")
    if desplazamiento is not None and not (
            isinstance(desplazamiento, list) and len(desplazamiento) == 2
            and all(_es_numero(v) and abs(v) <= DESPLAZAMIENTO_MAXIMO_MM for v in desplazamiento)):
        errores.append(f"{aqui}.desplazamiento_mm: se esperaba [x, y] con 2 números de mm "
                       f"(como mucho {DESPLAZAMIENTO_MAXIMO_MM:g} mm cada uno)")
    if len(errores) > n:
        return None
    return TituloDetalle(" ".join(texto.split()), marco,
                         None if desplazamiento is None else (float(desplazamiento[0]), float(desplazamiento[1])))


def titulo_para_guardar(t: TituloDetalle) -> dict:
    """La clave "titulo" del plano.json (lo contrario de `leer_titulo`)."""
    g = {"texto": t.texto, "marco": t.marco}
    if t.desplazamiento_mm is not None:
        g["desplazamiento_mm"] = [t.desplazamiento_mm[0], t.desplazamiento_mm[1]]
    return g


def nombre_por_defecto(nombre: str, correcciones: dict[str, str] | None = None) -> str:
    """El nombre limpio de un bloque o paquete: sin la extensión .dxf, sin el prefijo «NNN_NN_»,
    sin lo que agrega el paquete («_1-500_pb4a909_t»), con espacios en vez de «_» y en
    mayúsculas; los sufijos del nombre («01», «PARTE 1», «GD 02») se dejan.
    `correcciones`: palabras enteras que se cambian (p. ej. CIMENTACION → CIMENTACIÓN)."""
    base = re.sub(r"\.dxf$", "", nombre.strip(), flags=re.IGNORECASE)
    base = _PREFIJO.sub("", _SUFIJO_PAQUETE.sub("", base))
    palabras = base.replace("_", " ").upper().split()
    arreglo = {k.upper(): v.upper() for k, v in (correcciones or {}).items()}
    return " ".join(arreglo.get(p, p) for p in palabras) or base.upper()


def lineas_del_titulo(titulo: TituloDetalle, escala: str | None) -> list[str]:
    """Las líneas del cuadro: el nombre en mayúsculas y, si se muestra, «ESC: 1:N»."""
    return [titulo.texto.upper()] + ([escala] if escala else [])


def tamano_cuadro(lineas: list[str], fuente: Fuente) -> tuple[float, float]:
    """(ancho, alto) del marco en mm."""
    ancho = max(fuente.ancho_mm(l, ALTURA_MM) for l in lineas) + 2 * MARGEN_LADOS_MM
    alto = MARGEN_ARRIBA_MM + ALTURA_MM + (len(lineas) - 1) * INTERLINEA_MM + MARGEN_ABAJO_MM
    return ancho, alto


def rect_debajo(dibujo: RectMM, tamano: tuple[float, float], separacion_mm: float) -> RectMM:
    """El marco centrado debajo del dibujo, con su borde superior a `separacion_mm`."""
    cx = (dibujo[0] + dibujo[2]) / 2
    arriba = dibujo[1] - separacion_mm
    return (cx - tamano[0] / 2, arriba - tamano[1], cx + tamano[0] / 2, arriba)


def rect_encima(dibujo: RectMM, tamano: tuple[float, float], separacion_mm: float) -> RectMM:
    cx = (dibujo[0] + dibujo[2]) / 2
    abajo = dibujo[3] + separacion_mm
    return (cx - tamano[0] / 2, abajo, cx + tamano[0] / 2, abajo + tamano[1])


def correr(rect: RectMM, d: tuple[float, float]) -> RectMM:
    return (rect[0] + d[0], rect[1] + d[1], rect[2] + d[0], rect[3] + d[1])


def texto_del_cuadro(ident: str, lineas: list[str], rect: RectMM, fuente: Fuente) -> TextoMaquetado:
    """Las líneas centradas dentro del marco `rect` (su caja es la celda que se verifica)."""
    cx = (rect[0] + rect[2]) / 2
    puestas = []
    for i, texto in enumerate(lineas):
        ancho = fuente.ancho_mm(texto, ALTURA_MM)
        base = rect[3] - MARGEN_ARRIBA_MM - ALTURA_MM - i * INTERLINEA_MM
        puestas.append(Linea(texto, (cx - ancho / 2, base), ancho))
    return TextoMaquetado(f"titulo_detalle.{ident}", tuple(puestas), ALTURA_MM, celda_mm=rect)


def _es_numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
