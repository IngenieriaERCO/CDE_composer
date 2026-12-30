"""¿Qué dibujos tiene una hoja de Excel, y cuáles caen en un rango? (lote D)

Sin abrir Excel: se lee el .xlsx (un ZIP de XML). Cuentan como dibujo:

- lo que va SOBRE las celdas (xl/drawings): imágenes, formas, conectores, cuadros de texto, gráficos y lápiz. Lo que
  está oculto en Excel no cuenta;
- las imágenes DENTRO de una celda («Colocar en celda» e IMAGEN()): la celda guarda un #¡VALOR! con un `vm` que lleva
  a la imagen (xl/metadata.xml → xl/richData).

Cada dibujo ocupa las celdas de su ancla; si solo trae su tamaño (oneCell, absolute), se calculan con los anchos y
altos de la hoja. En la duda, el dibujo cuenta: es preferible convertir de más que dejar una tabla incompleta.
Los comentarios no son dibujos (tampoco salen al imprimir).
"""

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

EMU_POR_PIXEL = 9525
EMU_POR_PT = 12700
MAX_COLUMNA, MAX_FILA = 16384, 1048576
_TIPOS = {"pic": "imagen", "graphicFrame": "gráfico", "contentPart": "lápiz", "cxnSp": "línea o flecha", "sp": "forma",
          "grpSp": "grupo"}


@dataclass(frozen=True)
class Dibujo:
    tipo: str  # «imagen», «gráfico», «lápiz»…
    celdas: tuple[int, int, int, int]  # (c0, f0, c1, f1), desde 1

    def toca(self, rango: tuple[int, int, int, int]) -> bool:
        a, b = self.celdas, rango
        return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def _nombre(x) -> str:
    return x.tag.rsplit("}", 1)[-1] if isinstance(x.tag, str) else ""


def _hijos(x, nombre: str):
    return [h for h in x if _nombre(h) == nombre]


def _todos(x, nombre: str):
    return [h for h in x.iter() if _nombre(h) == nombre]


def _atributo(x, nombre: str) -> str | None:
    """El atributo por su nombre local (`r:id`, `r:embed` cambian de espacio de nombres en el modo estricto)."""
    return next((v for k, v in x.attrib.items() if k.rsplit("}", 1)[-1] == nombre), None)


def _relaciones(z: zipfile.ZipFile, parte: str) -> dict[str, str]:
    """{id: parte del ZIP} de las relaciones internas de `parte`."""
    carpeta, archivo = posixpath.split(parte)
    try:
        raiz = ET.fromstring(z.read(f"{carpeta}/_rels/{archivo}.rels"))
    except KeyError:
        return {}
    salida = {}
    for r in _hijos(raiz, "Relationship"):
        destino = r.get("Target", "")
        if r.get("TargetMode") != "External":
            salida[r.get("Id")] = (destino.lstrip("/") if destino.startswith("/")
                                   else posixpath.normpath(posixpath.join(carpeta, destino)))
    return salida


def _parte_de_hoja(z: zipfile.ZipFile, hoja: str) -> str | None:
    rels = _relaciones(z, "xl/workbook.xml")
    for s in _todos(ET.fromstring(z.read("xl/workbook.xml")), "sheet"):
        if s.get("name") == hoja:
            return rels.get(next((v for k, v in s.attrib.items() if k.endswith("}id")), None))
    return None


def dibujos_de(ruta: Path | str, hoja: str) -> list[Dibujo]:
    """Los dibujos de la hoja, en el orden del archivo. Lanza ValueError si el .xlsx no se puede leer."""
    try:
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            sobre, dentro = (any(n.startswith(p) for n in nombres) for p in ("xl/drawings/", "xl/richData/"))
            if not sobre and not dentro:
                return []  # lo de casi siempre: ni se lee la hoja
            parte = _parte_de_hoja(z, hoja)
            if parte is None:
                raise ValueError(f"no está la hoja «{hoja}»")
            raiz = ET.fromstring(z.read(parte))
            return (_en_celdas(z, raiz) if dentro else []) + (_sobre_celdas(z, parte, raiz) if sobre else [])
    except (zipfile.BadZipFile, KeyError, OSError, ET.ParseError) as e:
        raise ValueError(f"No se pudieron leer los dibujos de «{Path(ruta).name}»: {type(e).__name__}.") from None


def dentro_y_fuera(ruta: Path | str, hoja: str, rango: str) -> tuple[list[Dibujo], list[Dibujo]]:
    """Los dibujos de la hoja que tocan `rango` («A1:H13») y los que quedan fuera. ValueError, como `dibujos_de`."""
    from openpyxl.utils import range_boundaries

    limites = range_boundaries(rango)
    todos = dibujos_de(ruta, hoja)
    return [d for d in todos if d.toca(limites)], [d for d in todos if not d.toca(limites)]


def aviso_fuera(fuera: list[Dibujo], rango: str) -> list[str]:
    """[aviso] si hay dibujos fuera del rango; [] si no."""
    if not fuera:
        return []
    uno = len(fuera) == 1
    return [f"{len(fuera)} {'imagen o dibujo queda' if uno else 'imágenes o dibujos quedan'} fuera del rango {rango} y no "
            f"{'sale' if uno else 'salen'} en el plano: si {'lo' if uno else 'los'} necesita, amplíe el rango."]


# --- dentro de una celda --------------------------------------------------------------------------------------

def _en_celdas(z: zipfile.ZipFile, hoja) -> list[Dibujo]:
    from openpyxl.utils.cell import coordinate_from_string
    from openpyxl.utils import column_index_from_string

    con_vm = [c for c in _todos(hoja, "c") if c.get("vm") and c.get("r")]
    if not con_vm:
        return []
    tipos = _tipos_ricos(z)
    salida = []
    for c in con_vm:
        tipo = tipos.get(int(c.get("vm")))
        if tipo is None:  # no se pudo seguir: un #¡VALOR! con `vm` es como Excel guarda una imagen
            valor = "".join(v.text or "" for v in _hijos(c, "v"))
            es_imagen = c.get("t") == "e" and valor == "#VALUE!"
        else:
            es_imagen = "image" in tipo.lower()
        if es_imagen:
            letras, fila = coordinate_from_string(c.get("r"))
            col = column_index_from_string(letras)
            salida.append(Dibujo("imagen en celda", (col, fila, col, fila)))
    return salida


def _tipos_ricos(z: zipfile.ZipFile) -> dict[int, str]:
    """{vm: tipo de valor enriquecido} («_localImage», «_webimage», «_error»…); {} si el archivo no los trae."""
    try:
        meta = ET.fromstring(z.read("xl/metadata.xml"))
        valores = ET.fromstring(z.read("xl/richData/rdrichvalue.xml"))
        formas = [s.get("t", "") for s in _todos(ET.fromstring(z.read("xl/richData/rdrichvaluestructure.xml")), "s")]
        estructuras = [int(v.get("s", -1)) for v in _hijos(valores, "rv")]
        tipos = [t.get("name") for t in _todos(meta, "metadataType")]
        futuros = [[int(r.get("i", -1)) for r in _todos(bk, "rvb")]
                   for f in _hijos(meta, "futureMetadata") if f.get("name") == "XLRICHVALUE" for bk in _hijos(f, "bk")]
        salida = {}
        for grupo in _hijos(meta, "valueMetadata"):
            for n, bk in enumerate(_hijos(grupo, "bk"), start=1):
                for rc in _hijos(bk, "rc"):
                    if tipos[int(rc.get("t")) - 1] == "XLRICHVALUE":
                        salida[n] = formas[estructuras[futuros[int(rc.get("v"))][0]]]
        return salida
    except (KeyError, IndexError, ValueError, TypeError, ET.ParseError):
        return {}


# --- sobre las celdas -----------------------------------------------------------------------------------------

def _sobre_celdas(z: zipfile.ZipFile, parte: str, hoja) -> list[Dibujo]:
    rels = _relaciones(z, parte)
    salida = []
    for d in _hijos(hoja, "drawing"):
        dibujo = rels.get(_atributo(d, "id"))
        if dibujo is None:
            continue
        for ancla in _anclas(ET.fromstring(z.read(dibujo))):
            if any(p.get("hidden") in ("1", "true") for p in _todos(ancla, "cNvPr")[:1]):
                continue
            celdas = _celdas(ancla, hoja)
            if celdas is not None:
                salida.append(Dibujo(_tipo(ancla), celdas))
    return salida


def _anclas(x):
    for h in x:
        nombre = _nombre(h)
        if nombre.endswith("Anchor"):
            yield h
        elif nombre in ("AlternateContent", "Choice"):  # «Fallback» es lo mismo para un Excel viejo
            yield from _anclas(h)


def _tipo(ancla) -> str:
    for x in ancla.iter():
        if _nombre(x) in _TIPOS:
            return _TIPOS[_nombre(x)]
    return "dibujo"


def _numero(x, nombre: str) -> int:
    hallado = _hijos(x, nombre)
    return int(hallado[0].text) if hallado else 0


def _celdas(ancla, hoja) -> tuple[int, int, int, int] | None:
    desde, hasta, ext, pos = ((_hijos(ancla, n) or [None])[0] for n in ("from", "to", "ext", "pos"))
    try:
        if desde is not None and hasta is not None:
            c0, f0 = _numero(desde, "col"), _numero(desde, "row")
            c1, f1 = _numero(hasta, "col"), _numero(hasta, "row")
            # Termina justo en el borde de una celda: esa ya no la ocupa.
            c1 -= c1 > c0 and _numero(hasta, "colOff") <= 0
            f1 -= f1 > f0 and _numero(hasta, "rowOff") <= 0
            return min(c0, c1) + 1, min(f0, f1) + 1, max(c0, c1) + 1, max(f0, f1) + 1
        if ext is None or (desde is None and pos is None):
            return None
        ancho_col, alto_fila = _medidas(hoja)
        if desde is not None:
            c0, x = _numero(desde, "col") + 1, _numero(desde, "colOff")
            f0, y = _numero(desde, "row") + 1, _numero(desde, "rowOff")
        else:
            c0, x = _avanzar(1, int(pos.get("x")), ancho_col, MAX_COLUMNA)
            f0, y = _avanzar(1, int(pos.get("y")), alto_fila, MAX_FILA)
        c1, _ = _avanzar(c0, x + int(ext.get("cx")) - 1, ancho_col, MAX_COLUMNA)
        f1, _ = _avanzar(f0, y + int(ext.get("cy")) - 1, alto_fila, MAX_FILA)
        return c0, f0, c1, f1
    except (ValueError, TypeError):
        return 1, 1, MAX_COLUMNA, MAX_FILA  # no se sabe dónde está: cuenta en cualquier rango


def _avanzar(indice: int, resto: int, medida, maximo: int) -> tuple[int, int]:
    """La celda donde cae `resto` (EMU) contando desde el inicio de `indice`, y cuánto sobra dentro de ella."""
    while indice < maximo and resto >= medida(indice):
        resto -= medida(indice)
        indice += 1
    return indice, resto


def _medidas(hoja):
    """(ancho de una columna, alto de una fila), en EMU, con los de la hoja (aproximados: 7 píxeles por carácter)."""
    formato = (_todos(hoja, "sheetFormatPr") or [None])[0]
    leer = lambda x, n, d: float(x.get(n, d)) if x is not None else float(d)  # noqa: E731
    caracteres = leer(formato, "defaultColWidth", leer(formato, "baseColWidth", 8) + 0.71)
    alto = leer(formato, "defaultRowHeight", 15)
    tramos = [(int(c.get("min")), int(c.get("max")), 0.0 if c.get("hidden") in ("1", "true")
               else float(c.get("width", caracteres))) for c in _todos(hoja, "col")]
    filas = {int(f.get("r")): 0.0 if f.get("hidden") in ("1", "true") else float(f.get("ht", alto))
             for f in _todos(hoja, "row") if f.get("r")}

    def ancho_col(c: int) -> int:
        w = next((w for a, b, w in tramos if a <= c <= b), caracteres)
        return round(w * 7) * EMU_POR_PIXEL

    return ancho_col, lambda f: round(filas.get(f, alto) * EMU_POR_PT)
