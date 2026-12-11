"""Rosas de los vientos de 8 puntas en la hoja (proyecto versión 10, subfase R3).

Además de la rosa fija del rótulo (rosa.py, que se puede ocultar), cada hoja puede llevar rosas propias:
sueltas o de un detalle. La geometría es la de ERCO, convertida una vez del DXF (rosa_dxf.py) a un JSON
que nombra el formato (`"rosa_detalle": "rosa_8_puntas.json"`). En la hoja:

    "rosas": [{"centro_mm": [x, y], "giro_grados": 0},                          (suelta)
              {"centro_mm": [x, y], "detalle": "via_2", "ajuste_grados": 1.3}]   (de un detalle)

- `centro_mm`: el centro de la estrella en la hoja (mm de papel). `diametro_mm` (opcional): de punta a
  punta de la estrella; sin él, el de la geometría (todo el conjunto, con las letras, en ~39 × 39 mm).
- Suelta: `giro_grados` (opcional, 0). De un detalle: su giro es el de la VENTANA del detalle (0 si no
  tiene) más `ajuste_grados` (opcional, 0): si se gira la ventana, la rosa gira sola. El sentido es el de
  las ventanas (`ventana_detalle.SIGNO_GIRO`: positivo = antihorario).
- La rosa entera (con las letras) debe quedar dentro del área de dibujo.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from componedor.formato import RectMM
from componedor.rosa_dxf import caja_geometria, puntos_arco, puntos_ops
from componedor.transformaciones import PuntoMM
from componedor.ventana_detalle import SIGNO_GIRO

CLAVES_ROSA = {"centro_mm", "diametro_mm", "giro_grados", "detalle", "ajuste_grados"}
DIAMETRO_MAXIMO_MM = 300.0
GIRO_MAXIMO = 360.0


class GeometriaRosaInvalida(ValueError):
    """El JSON de la rosa no se puede usar."""


@dataclass(frozen=True)
class RosaDetalle:
    centro_mm: PuntoMM
    diametro_mm: float | None = None  # None: el de la geometría
    giro_grados: float = 0.0  # suelta
    detalle: str | None = None  # id del detalle (de esta hoja) al que pertenece
    ajuste_grados: float = 0.0  # de un detalle: se suma al giro de su ventana


@dataclass(frozen=True)
class RosaColocada:
    """Una rosa lista para dibujar: dónde, de qué tamaño y con qué giro (grados, ya con el de su ventana)."""
    indice: int
    centro_mm: PuntoMM
    diametro_mm: float
    giro_grados: float


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def leer_rosas(valor, problemas: list[str]) -> tuple[RosaDetalle, ...]:
    """La lista "rosas" de una hoja; los problemas van a `problemas` (y esa rosa no se lee)."""
    if not isinstance(valor, list):
        problemas.append("rosas: se esperaba una lista de rosas [{\"centro_mm\": [x, y], ...}]")
        return ()
    rosas = []
    for i, r in enumerate(valor):
        donde = f"rosas[{i}]"
        if not isinstance(r, dict):
            problemas.append(f"{donde}: se esperaba un objeto {{\"centro_mm\": [x, y], ...}}")
            continue
        n = len(problemas)
        for clave in sorted(set(r) - CLAVES_ROSA):
            problemas.append(f"{donde}.{clave}: campo no reconocido (campos válidos: {', '.join(sorted(CLAVES_ROSA))})")
        centro = r.get("centro_mm")
        if not (isinstance(centro, list) and len(centro) == 2 and all(_numero(v) for v in centro)):
            problemas.append(f"{donde}.centro_mm: se esperaba [x, y] en mm de la hoja; tiene {centro!r}")
        diametro = r.get("diametro_mm")
        if diametro is not None and not (_numero(diametro) and 0 < diametro <= DIAMETRO_MAXIMO_MM):
            problemas.append(f"{donde}.diametro_mm: se esperaba un número mayor que 0 y de hasta "
                             f"{DIAMETRO_MAXIMO_MM:g} mm; tiene {diametro!r}")
        detalle = r.get("detalle")
        if detalle is not None and not (isinstance(detalle, str) and detalle.strip()):
            problemas.append(f"{donde}.detalle: se esperaba el id de un detalle de la hoja; tiene {detalle!r}")
        if detalle is not None and "giro_grados" in r:
            problemas.append(f"{donde}: una rosa de un detalle no lleva \"giro_grados\" (sigue el giro de su "
                             f"ventana): use \"ajuste_grados\"")
        if detalle is None and "ajuste_grados" in r:
            problemas.append(f"{donde}: \"ajuste_grados\" es de una rosa de un detalle (con \"detalle\"); "
                             f"una suelta lleva \"giro_grados\"")
        for clave in ("giro_grados", "ajuste_grados"):
            v = r.get(clave, 0)
            if not (_numero(v) and -GIRO_MAXIMO <= v <= GIRO_MAXIMO):
                problemas.append(f"{donde}.{clave}: se esperaba un número de {-GIRO_MAXIMO:g} a {GIRO_MAXIMO:g}; "
                                 f"tiene {v!r}")
        if len(problemas) > n:
            continue
        rosas.append(RosaDetalle((float(centro[0]), float(centro[1])),
                                 float(diametro) if diametro is not None else None,
                                 float(r.get("giro_grados", 0)), detalle, float(r.get("ajuste_grados", 0))))
    return tuple(rosas)


def problemas_de_detalles(rosas: tuple[RosaDetalle, ...], ids_detalles: set[str]) -> list[str]:
    """Las rosas de un detalle que no está en la hoja."""
    return [f"rosas[{i}].detalle: '{r.detalle}' no es un detalle de esta hoja" for i, r in enumerate(rosas)
            if r.detalle is not None and r.detalle not in ids_detalles]


def giro_de(rosa: RosaDetalle, giros_ventana: dict[str, float]) -> float:
    """El giro con que se dibuja: el suyo (suelta) o el de la ventana de su detalle más su ajuste."""
    if rosa.detalle is None:
        return rosa.giro_grados
    return giros_ventana.get(rosa.detalle, 0.0) + rosa.ajuste_grados


# --- la geometría (formatos/rosa_8_puntas.json) -----------------------------------------------------

def cargar_geometria(ruta: Path) -> dict:
    """Lee y revisa el JSON de la rosa (rosa_dxf.py lo escribe)."""
    try:
        geo = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GeometriaRosaInvalida(f"no se encontró la geometría de la rosa «{ruta}»") from None
    except json.JSONDecodeError as e:
        raise GeometriaRosaInvalida(f"la geometría de la rosa «{ruta}» no es un JSON válido: {e}") from None
    if not isinstance(geo, dict) or geo.get("version") != 1:
        raise GeometriaRosaInvalida(f"la geometría de la rosa «{ruta}» no es la versión 1")
    for clave in ("lineas", "arcos", "rellenos", "letras", "caja", "diametro_por_defecto_mm", "grosor_mm"):
        if clave not in geo:
            raise GeometriaRosaInvalida(f"a la geometría de la rosa «{ruta}» le falta «{clave}»")
    return geo


def transformacion(centro: PuntoMM, diametro: float, giro_grados: float):
    """Función (x, y) de la geometría (radio 1, Y arriba) → mm de papel."""
    k = diametro / 2
    a = math.radians(SIGNO_GIRO * giro_grados)
    c, s = math.cos(a) * k, math.sin(a) * k
    cx, cy = centro
    return lambda x, y: (cx + c * x - s * y, cy + s * x + c * y)


def colocar_rosas(rosas: tuple[RosaDetalle, ...], geo: dict, giros_ventana: dict[str, float]
                  ) -> list[RosaColocada]:
    return [RosaColocada(i, r.centro_mm, r.diametro_mm or float(geo["diametro_por_defecto_mm"]),
                         giro_de(r, giros_ventana)) for i, r in enumerate(rosas)]


def caja_en_papel(geo: dict, rosa: RosaColocada) -> RectMM:
    """Lo que ocupa la rosa en la hoja (la caja de sus puntos, girados)."""
    t = transformacion(rosa.centro_mm, rosa.diametro_mm, rosa.giro_grados)
    x0, y0, x1, y1 = caja_geometria(geo)
    if abs(rosa.giro_grados) < 1e-9:
        (a, b), (c, d) = t(x0, y0), t(x1, y1)
        return a, b, c, d
    puntos = [tuple(q) for linea in geo["lineas"] for q in linea]
    puntos += [q for arco in geo["arcos"] for q in puntos_arco(arco)]
    puntos += [tuple(q) for r in geo["rellenos"] for q in r]
    puntos += [q for letra in geo["letras"] for q in puntos_ops(letra["trazos"])]
    xs, ys = zip(*(t(x, y) for x, y in puntos))
    return min(xs), min(ys), max(xs), max(ys)
