"""Las tablas de Excel de una hoja (plano.json versión 9, T2).

Cada hoja de un proyecto versión 9 puede traer:

    "tablas": [{"id": "003_PRES03", "archivo": "../data/input/tablas/003_PRES03.xlsx",
                "hoja": "Hoja1", "rango": "A1:H16", "sha256": "…",
                "centro_mm": [300.0, 200.0], "ancho_mm": 180.0, "alto_mm": 112.0}]

- `archivo`: relativo a la carpeta del plano (como los demás). Se lee al componer: si el Excel
  cambió desde que se puso (otro `sha256`), se usa el de ahora y se avisa. Solo el nombre («T.xlsx»,
  bajada de SharePoint): si no está junto al plano, se busca por nombre y `sha256` en la carpeta de
  tablas y en la carpeta local del equipo (tablas_hoja.ruta_tabla, sharepoint_local.py).
- `hoja` y `rango`: opcionales (por defecto, la primera hoja visible y el rango con datos).
- `centro_mm`: el centro de la tabla en mm de papel (origen abajo a la izquierda, Y arriba).
- `ancho_mm`: el ancho en la hoja; el alto sale de la proporción del Excel. `alto_mm` es solo
  informativo (el que tenía al guardarse; el editor lo usa sin servidor).
"""

import math
from dataclasses import dataclass
from pathlib import Path

from componedor import sharepoint_local

CLAVES = {"id", "archivo", "hoja", "rango", "sha256", "centro_mm", "ancho_mm", "alto_mm"}
ANCHO_MIN_MM = 5.0
ANCHO_MAX_MM = 2000.0


@dataclass(frozen=True)
class TablaPlano:
    id: str
    archivo: Path  # resuelta respecto de la carpeta del plano
    hoja: str | None
    rango: str | None
    sha256: str | None
    centro_mm: tuple[float, float]
    ancho_mm: float
    alto_mm: float | None = None
    solo_nombre: bool = False  # el plano la guardó solo por su nombre (bajada de SharePoint a este equipo)


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def leer_tablas(valor, carpeta: Path, problemas: list[str]) -> tuple[TablaPlano, ...]:
    if valor is None:
        return ()
    if not isinstance(valor, list):
        problemas.append("tablas: se esperaba una lista de tablas")
        return ()
    salida, ids = [], set()
    for i, t in enumerate(valor):
        donde = f"tablas[{i}]"
        if not isinstance(t, dict):
            problemas.append(f"{donde}: se esperaba un objeto {{\"id\", \"archivo\", \"centro_mm\", \"ancho_mm\"}}")
            continue
        malos = sorted(set(t) - CLAVES)
        if malos:
            problemas.append(f"{donde}: campo(s) no reconocido(s): {', '.join(malos)} (campos válidos: "
                             f"{', '.join(sorted(CLAVES))})")
            continue
        ident = t.get("id")
        if not (isinstance(ident, str) and ident.strip()):
            problemas.append(f"{donde}.id: se esperaba un texto no vacío")
            continue
        if ident in ids:
            problemas.append(f"{donde}.id: '{ident}' está repetido en la hoja")
            continue
        ids.add(ident)
        archivo = t.get("archivo")
        if not (isinstance(archivo, str) and archivo.strip().lower().endswith(".xlsx")):
            problemas.append(f"{donde}.archivo: se esperaba la ruta de un .xlsx (relativa al plano)")
            continue
        centro = t.get("centro_mm")
        if not (isinstance(centro, list) and len(centro) == 2 and all(_numero(v) for v in centro)):
            problemas.append(f"{donde}.centro_mm: se esperaba [x, y] en mm")
            continue
        ancho = t.get("ancho_mm")
        if not (_numero(ancho) and ANCHO_MIN_MM <= ancho <= ANCHO_MAX_MM):
            problemas.append(f"{donde}.ancho_mm: se esperaba un número de {ANCHO_MIN_MM:g} a {ANCHO_MAX_MM:g} mm")
            continue
        alto = t.get("alto_mm")
        if alto is not None and not (_numero(alto) and alto > 0):
            problemas.append(f"{donde}.alto_mm: se esperaba un número > 0 o que no esté")
            continue
        textos = {}
        for clave in ("hoja", "rango", "sha256"):
            v = t.get(clave)
            if v is not None and not (isinstance(v, str) and v.strip()):
                problemas.append(f"{donde}.{clave}: se esperaba un texto o que no esté")
                v = None
            textos[clave] = v
        salida.append(TablaPlano(ident, (carpeta / archivo), textos["hoja"], textos["rango"], textos["sha256"],
                                 (float(centro[0]), float(centro[1])), float(ancho),
                                 float(alto) if alto is not None else None, sharepoint_local.solo_nombre(archivo)))
    return tuple(salida)
