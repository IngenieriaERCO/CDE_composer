"""plano.json versión 12: archivos que están en SharePoint (F5: R1a lectura; R1b, referencias por biblioteca).

La versión 12 es la 11 más:

    "sharepoint": {"drive": "<id de la biblioteca>", "carpeta": "<id de la carpeta del proyecto>",
                   "nombre": "<nombre para mostrar>"},                       (opcional)
    "dxf": [{"id": "d1", "archivo": "sp:Proyecto/00_bloques/PLANTA.dxf", "drive": "<id de la biblioteca>",
             "item": "<id del archivo>", "sha256": "…", "quickxor": "…", "bytes": 664576,
             "modificado": "2026-12-10T08:15:00Z", "unidades": "m", "margen_mm": 5}],
    "hojas": [{…, "tablas": [{"id": "t1", "archivo": "sp:Proyecto/02_Tablas/cantidades.xlsx", "drive": "…",
                              "item": "…", "sha256": "…", "quickxor": "…", "bytes": 1234, "modificado": "…", …}]}]

- `sp:` = la ruta del archivo desde la raíz de SU biblioteca; `drive` = esa biblioteca e `item` = el archivo
  (ids de Graph: no cambian si alguien lo renombra o lo mueve). Son los mismos para cualquier usuario con
  permiso: ninguna ruta del equipo ni del usuario de Windows. Sin `drive`, vale el de "sharepoint".
- "sharepoint" (opcional) es la carpeta de SharePoint del plano; el editor no la inventa: la conserva si el
  plano la traía. Las referencias `sp:` no la necesitan.
- Una tabla lleva también `bytes` (un DXF ya lo tenía).
- `quickxor`: el quickXorHash que dio Graph al agregarlo (sirve para saber si cambió sin bajarlo; nunca uno
  calculado aquí). `bytes` y `modificado`: pistas. `sha256`: el de la copia, como siempre.
- Al leer, cada archivo `sp:` es su copia en la caché de este equipo (cache_sharepoint.py), que puede no
  estar todavía (el editor la baja). El resto del plano se valida como la versión 11.

Las claves `sharepoint`, `drive`, `item` y `quickxor` solo existen desde la versión 12.

La versión 13 es la 12 más la imagen de localización de cada hoja en SharePoint: la misma referencia de una tabla,
en `hojas[n].rotulo.localizacion_imagen` (imagen_sharepoint.py). El editor escribe la 13 solo si alguna hoja la tiene.
La 14 (pila_hoja.py) puede traer todo lo de la 12 y la 13, o nada.
"""

import copy
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from componedor.cache_sharepoint import CacheSharePoint
from componedor.estilo_zona import leer_estilo_zona
from componedor.imagen_sharepoint import desde_cache, imagenes_de_hoja

VERSION = 12
VERSION_IMAGEN = 13  # la imagen de localización «sp:»
PREFIJO = "sp:"
CLAVES_SHAREPOINT = {"drive", "carpeta", "nombre"}
CLAVES_REFERENCIA = ("drive", "item", "quickxor", "modificado")  # las de un DXF (que ya tenía "bytes")
CLAVES_REFERENCIA_TABLA = (*CLAVES_REFERENCIA, "bytes")  # una tabla no tenía "bytes"
_ID = re.compile(r"^[A-Za-z0-9!_.,\-]{1,250}$")  # como graph_sharepoint.validar_id
_QUICKXOR = re.compile(r"^[A-Za-z0-9+/]{27}=$")
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


@dataclass(frozen=True)
class ProyectoSharePoint:
    drive: str
    carpeta: str
    nombre: str


def es_sp(archivo) -> bool:
    return isinstance(archivo, str) and archivo.startswith(PREFIJO)


def ruta_sp(archivo: str) -> str | None:
    """«sp:00_bloques/P.dxf» → «00_bloques/P.dxf»; None si no es una ruta relativa limpia (con «/», sin «..»,
    sin «\\» ni disco)."""
    if not es_sp(archivo):
        return None
    resto = archivo[len(PREFIJO):]
    partes = PurePosixPath(resto).parts
    if (not resto or "\\" in resto or ":" in resto or resto.startswith("/") or ".." in partes
            or any(p.strip() != p or not p for p in resto.split("/"))):
        return None
    return resto


def nombre_sp(archivo: str) -> str:
    return archivo[len(PREFIJO):].rsplit("/", 1)[-1] if es_sp(archivo) else archivo


def _id_valido(v) -> bool:
    return isinstance(v, str) and bool(_ID.match(v)) and v.strip(".") != ""


def leer_sharepoint(valor, problemas: list[str]) -> ProyectoSharePoint | None:
    if not isinstance(valor, dict):
        problemas.append("sharepoint: se esperaba {\"drive\", \"carpeta\", \"nombre\"} (la carpeta del proyecto)")
        return None
    n = len(problemas)
    for clave in sorted(set(valor) - CLAVES_SHAREPOINT):
        problemas.append(f"sharepoint.{clave}: campo no reconocido (campos válidos: "
                         f"{', '.join(sorted(CLAVES_SHAREPOINT))})")
    for clave in ("drive", "carpeta"):
        if not _id_valido(valor.get(clave)):
            problemas.append(f"sharepoint.{clave}: se esperaba el id de Microsoft Graph (texto)")
    if not (isinstance(valor.get("nombre"), str) and valor["nombre"].strip()):
        problemas.append("sharepoint.nombre: se esperaba el nombre del proyecto (texto)")
    if len(problemas) != n:
        return None
    return ProyectoSharePoint(valor["drive"], valor["carpeta"], valor["nombre"].strip())


def preparar(datos: dict, problemas: list[str], cache: CacheSharePoint | None = None) -> dict:
    """Una copia del proyecto versión 12, 13 o 14 lista para validar como la 11: sin "sharepoint", y cada archivo
    `sp:` cambiado por la ruta de su copia en la caché (sin `item`, `quickxor` ni `modificado`). Los
    problemas de esas claves van a `problemas`."""
    salida = copy.deepcopy(datos)
    proyecto = None
    if "sharepoint" in salida:
        proyecto = leer_sharepoint(salida.pop("sharepoint"), problemas)
    cache = cache or CacheSharePoint()
    for i, d in enumerate(salida.get("dxf") or []):
        if isinstance(d, dict):
            _referencia(d, f"dxf[{i}]", proyecto, cache, problemas)
    for n, h in enumerate(salida.get("hojas") or []):
        if isinstance(h, dict) and isinstance(h.get("tablas"), list):
            for j, t in enumerate(h["tablas"]):
                if isinstance(t, dict):
                    _referencia(t, f"hojas[{n}].tablas[{j}]", proyecto, cache, problemas, CLAVES_REFERENCIA_TABLA)
        if datos.get("version") >= VERSION_IMAGEN:
            _imagenes(h, n, cache, problemas)
        else:
            _sin_imagen_sp(h, n, problemas)
        # El estilo con que se exportó cada zona (estilo_zona.py): se valida y se quita (componer no lo usa).
        for donde, z in _zonas_de_hoja(h, n):
            if "estilo" in z:
                leer_estilo_zona(z.pop("estilo"), donde, problemas)
    return salida


def _zonas_de_hoja(hoja, n: int) -> list[tuple[str, dict]]:
    if not (isinstance(hoja, dict) and isinstance(hoja.get("zonas"), list)):
        return []
    return [(f"hojas[{n}].zonas[{j}]", z) for j, z in enumerate(hoja["zonas"]) if isinstance(z, dict)]


def sin_claves_v12(datos: dict, problemas: list[str]) -> None:
    """Versiones 8 a 11: las claves de SharePoint no existen; se dice dónde están."""
    if "sharepoint" in datos:
        problemas.append("sharepoint: solo existe en la versión 12 del proyecto (use \"version\": 12)")
    entradas = [(f"dxf[{i}]", d) for i, d in enumerate(datos.get("dxf") or []) if isinstance(d, dict)]
    entradas += [(f"hojas[{n}].tablas[{j}]", t) for n, h in enumerate(datos.get("hojas") or []) if isinstance(h, dict)
                 for j, t in enumerate(h.get("tablas") or []) if isinstance(t, dict)]
    for n, h in enumerate(datos.get("hojas") or []):
        _sin_imagen_sp(h, n, problemas)
        for donde, z in _zonas_de_hoja(h, n):
            if "estilo" in z:
                problemas.append(f"{donde}.estilo: solo existe en la versión 12 del proyecto (use \"version\": 12)")
    for donde, e in entradas:
        claves = CLAVES_REFERENCIA_TABLA if ".tablas[" in donde else CLAVES_REFERENCIA
        for clave in claves:
            if clave in e:
                problemas.append(f"{donde}.{clave}: solo existe en la versión 12 del proyecto (use \"version\": 12)")
        if es_sp(e.get("archivo")):
            problemas.append(f"{donde}.archivo: «sp:» (SharePoint) solo existe en la versión 12 del proyecto")


def _imagenes(hoja, n: int, cache: CacheSharePoint, problemas: list[str]) -> None:
    """Versión 13: cada imagen «sp:» del rótulo (siempre con su "drive"), por su copia en la caché. Las de este
    equipo no se tocan."""
    for campo, valor in imagenes_de_hoja(hoja):
        if not es_sp(valor["archivo"]):
            continue
        donde = f"hojas[{n}].rotulo.{campo}"
        if "drive" not in valor:
            problemas.append(f"{donde}.drive: se esperaba el id de Microsoft Graph de la biblioteca (texto)")
            continue
        referencia, antes = dict(valor), len(problemas)
        _referencia(valor, donde, None, cache, problemas, CLAVES_REFERENCIA_TABLA)
        if len(problemas) == antes:
            hoja["rotulo"][campo] = desde_cache(valor, referencia, nombre_sp(referencia["archivo"]), cache)


def _sin_imagen_sp(hoja, n: int, problemas: list[str]) -> None:
    for campo, valor in imagenes_de_hoja(hoja):
        if es_sp(valor["archivo"]):
            problemas.append(f"hojas[{n}].rotulo.{campo}.archivo: una imagen de SharePoint («sp:») solo existe en la "
                             f"versión 13 del proyecto (use \"version\": 13)")


def _referencia(entrada: dict, donde: str, proyecto: ProyectoSharePoint | None, cache: CacheSharePoint,
                problemas: list[str], claves: tuple[str, ...] = CLAVES_REFERENCIA) -> None:
    extras = {k: entrada.pop(k) for k in claves if k in entrada}
    archivo = entrada.get("archivo")
    if not es_sp(archivo):
        for clave in extras:
            problemas.append(f"{donde}.{clave}: solo va con un archivo de SharePoint («sp:…»)")
        return
    n = len(problemas)
    if ruta_sp(archivo) is None:
        problemas.append(f"{donde}.archivo: después de «sp:» va la ruta desde la raíz de la biblioteca, con «/» "
                         f"y sin «..» (p. ej. \"sp:Proyecto/00_bloques/PLANTA.dxf\")")
    drive = extras.get("drive", proyecto.drive if proyecto else None)
    if drive is None:
        problemas.append(f"{donde}.drive: un archivo «sp:» necesita su biblioteca (\"drive\", o la de \"sharepoint\")")
    elif not _id_valido(drive):
        problemas.append(f"{donde}.drive: se esperaba el id de Microsoft Graph de la biblioteca (texto)")
    item = extras.get("item")
    if not _id_valido(item):
        problemas.append(f"{donde}.item: se esperaba el id de Microsoft Graph del archivo (texto)")
    quickxor = extras.get("quickxor")
    if quickxor is not None and not (isinstance(quickxor, str) and _QUICKXOR.match(quickxor)):
        problemas.append(f"{donde}.quickxor: se esperaba el quickXorHash de Graph (28 caracteres en base64)")
    tamano = extras.get("bytes")
    if tamano is not None and not (isinstance(tamano, int) and not isinstance(tamano, bool) and tamano >= 0):
        problemas.append(f"{donde}.bytes: se esperaba un entero ≥ 0")
    modificado = extras.get("modificado")
    if modificado is not None and not (isinstance(modificado, str) and _FECHA.match(modificado)):
        problemas.append(f"{donde}.modificado: se esperaba una fecha \"AAAA-MM-DDTHH:MM:SSZ\"")
    if len(problemas) == n:
        entrada["archivo"] = str(cache.ruta(drive, item, nombre_sp(archivo)))
