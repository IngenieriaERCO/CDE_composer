"""Leer una tabla de Excel (.xlsx) para ponerla en el plano (T1).

`leer_tabla` convierte una hoja de Excel en una `Tabla` en mm, al tamaño con que Excel la imprime
al 100 %: anchos de columna y altos de fila, celdas (las combinadas como una sola), su texto tal
como lo muestra Excel, letra (tamaño, negrita, cursiva, color), alineación, «ajustar texto»,
relleno y los bordes como segmentos. Coordenadas de la tabla: origen arriba a la izquierda, X a
la derecha, Y hacia ABAJO (como en Excel); la hoja las pasa a papel al ponerla.

Qué parte de la hoja: el área de impresión si la tiene; si no, el rectángulo de las celdas con
valor o con borde, contando las combinadas (un relleno suelto fuera de eso, como una columna
pintada para marcar algo, no entra: se avisa); o el `rango` que se pida («A1:H13»). Las
filas y columnas ocultas no salen. Las fórmulas se muestran con el valor que Excel guardó (no se
recalcula nada): si el archivo no lo trae, se avisa.

Medidas (calibradas con el PDF que exporta Excel de las tablas reales, 2026-12-02): 1 unidad de
ancho de columna = 1,985 mm; las filas salen un 5,5 % más altas que su alto en puntos.

Se avisa (en `Tabla.avisos`, nunca en silencio): fórmulas sin valor guardado, formatos de número
no reconocidos, texto girado, sangría, rellenos con trama, bordes dobles, varios espacios seguidos
(un hueco que con otra letra cambia de largo) e imágenes (todavía no se dibujan: T4).
"""

import colorsys
import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from componedor.cache_sharepoint import es_de_la_cache, no_esta
from componedor.tablas_formato import formatear

MM_POR_ANCHO = 1.985  # mm por unidad de ancho de columna de Excel (impreso al 100 %)
FACTOR_FILA = 1.055  # Excel imprime las filas algo más altas que su alto en puntos
PT_A_MM = 25.4 / 72
ANCHO_BASE_EXTRA = 1.55  # sin defaultColWidth: el ancho por defecto es baseColWidth + esto
ESPACIOS_RAROS = re.compile(r" {5,}")
MAX_CELDAS = 20000
PESO_BORDE = {"hair": 1, "dotted": 2, "dashDotDot": 3, "dashDot": 3, "dashed": 3, "thin": 4,
              "mediumDashDotDot": 5, "slantDashDot": 5, "mediumDashDot": 5, "mediumDashed": 5,
              "medium": 6, "double": 7, "thick": 8}
NEGRO = (0.0, 0.0, 0.0)


class TablaInvalida(ValueError):
    """El Excel no se puede leer o la hoja / el rango no sirven (mensaje en español)."""


@dataclass(frozen=True)
class CeldaTabla:
    fila: int  # fila de Excel (1, 2, …) de su esquina superior izquierda
    col: int
    rect_mm: tuple[float, float, float, float]  # x0, y0, x1, y1 (Y hacia abajo)
    texto: str
    negrita: bool = False
    cursiva: bool = False
    tamano_pt: float = 11.0
    color: tuple[float, float, float] = NEGRO
    horizontal: str = "izq"  # izq | centro | der
    vertical: str = "abajo"  # arriba | centro | abajo
    ajustar: bool = False  # «ajustar texto»: se parte por palabras
    # Hasta dónde puede llegar un texto sin «ajustar» (como Excel: invade las celdas vacías de al
    # lado). Igual a rect_mm[0], rect_mm[2] si no puede salirse.
    libre_mm: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class Relleno:
    rect_mm: tuple[float, float, float, float]
    color: tuple[float, float, float]


@dataclass(frozen=True)
class Segmento:
    p0: tuple[float, float]
    p1: tuple[float, float]
    estilo: str  # thin, medium, thick, hair, dashed, dotted, double…
    color: tuple[float, float, float] = NEGRO


@dataclass
class Tabla:
    archivo: Path
    sha256: str
    hoja: str
    hojas: list[str]  # las visibles, en orden
    rango: str  # «A1:H13»
    anchos_mm: list[float]  # columnas visibles
    altos_mm: list[float]  # filas visibles
    celdas: list[CeldaTabla] = field(default_factory=list)
    rellenos: list[Relleno] = field(default_factory=list)
    segmentos: list[Segmento] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    imagenes: int = 0
    # Para elegir el rango en el editor: las columnas y filas de Excel visibles (en el orden de
    # anchos_mm y altos_mm), las ocultas del rango y las combinadas de la hoja (c0, f0, c1, f1).
    columnas: list[int] = field(default_factory=list)
    filas: list[int] = field(default_factory=list)
    columnas_ocultas: list[int] = field(default_factory=list)
    filas_ocultas: list[int] = field(default_factory=list)
    combinadas: list[tuple[int, int, int, int]] = field(default_factory=list)
    avisos_rango: list[str] = field(default_factory=list)  # los de `avisos` que son del rango, no de cómo se dibuja

    @property
    def ancho_mm(self) -> float:
        return sum(self.anchos_mm)

    @property
    def alto_mm(self) -> float:
        return sum(self.altos_mm)

    @property
    def nombre(self) -> str:
        return self.archivo.stem


def huella(ruta: Path | str) -> str:
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def hojas_visibles(ruta: Path | str) -> list[str]:
    libro = _abrir(Path(ruta), True)
    return [ws.title for ws in libro.worksheets if ws.sheet_state == "visible"]


def leer_tabla(ruta: Path | str, hoja: str | None = None, rango: str | None = None,
               decimal: str = ",", miles: str = ".") -> Tabla:
    """La tabla de la hoja `hoja` (por defecto la primera visible). Lanza `TablaInvalida`."""
    from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries

    ruta = Path(ruta)
    valores = _abrir(ruta, True)  # data_only: el valor que Excel guardó de cada fórmula
    formulas = _abrir(ruta, False)
    visibles = [ws.title for ws in valores.worksheets if ws.sheet_state == "visible"]
    if not visibles:
        raise TablaInvalida(f"«{ruta.name}» no tiene hojas visibles.")
    nombre_hoja = hoja or visibles[0]
    if nombre_hoja not in valores.sheetnames:
        raise TablaInvalida(f"«{ruta.name}» no tiene la hoja «{nombre_hoja}» (tiene: {', '.join(visibles)}).")
    ws = valores[nombre_hoja]
    wf = formulas[nombre_hoja]
    avisos: list[str] = []
    avisos_previos: list[str] = []
    tema = _colores_tema(valores)
    combinadas = [tuple(range_boundaries(str(r))) for r in ws.merged_cells.ranges]  # (c0, f0, c1, f1)

    if rango:
        try:
            c0, f0, c1, f1 = range_boundaries(rango.replace("$", "").upper())
        except ValueError:
            raise TablaInvalida(f"El rango «{rango}» no es válido (se espera algo como A1:H13).") from None
        if None in (c0, f0, c1, f1):
            raise TablaInvalida(f"El rango «{rango}» debe tener sus dos esquinas (A1:H13).")
    else:
        c0, f0, c1, f1 = _area_impresion(ws) or _usado(ws, combinadas, wf)
        fuera = _rellenos_fuera(ws, (c0, f0, c1, f1))
        if fuera:
            avisos_previos = [f"{', '.join(fuera[:6])}{'…' if len(fuera) > 6 else ''}: relleno fuera de la tabla, "
                              f"sin texto ni bordes: no sale (si es parte de la tabla, indique el rango)."]
        else:
            avisos_previos = []
    if (c1 - c0 + 1) * (f1 - f0 + 1) > MAX_CELDAS:
        raise TablaInvalida(f"El rango {get_column_letter(c0)}{f0}:{get_column_letter(c1)}{f1} tiene "
                            f"demasiadas celdas (más de {MAX_CELDAS}): indique uno más chico.")
    rango_txt = f"{get_column_letter(c0)}{f0}:{get_column_letter(c1)}{f1}"

    # Columnas y filas visibles, y sus medidas.
    ancho_defecto = _ancho_defecto(ws)
    anchos_col = {}
    for dim in ws.column_dimensions.values():
        if dim.min is None:
            continue
        for c in range(dim.min, (dim.max or dim.min) + 1):
            anchos_col[c] = (dim.width if dim.customWidth or dim.width else None, bool(dim.hidden))
    cols = [c for c in range(c0, c1 + 1) if not anchos_col.get(c, (None, False))[1]
            and (anchos_col.get(c, (None, False))[0] or ancho_defecto) > 0]
    alto_defecto = ws.sheet_format.defaultRowHeight or 15.0
    filas = []
    altos = []
    for f in range(f0, f1 + 1):
        dim = ws.row_dimensions.get(f) if f in ws.row_dimensions else None
        if dim is not None and dim.hidden:
            continue
        alto_pt = dim.ht if dim is not None and dim.ht else alto_defecto
        if alto_pt <= 0:
            continue
        filas.append(f)
        altos.append(alto_pt * PT_A_MM * FACTOR_FILA)
    anchos = [(anchos_col.get(c, (None, False))[0] or ancho_defecto) * MM_POR_ANCHO for c in cols]
    if not cols or not filas:
        raise TablaInvalida(f"La hoja «{nombre_hoja}» no tiene filas ni columnas visibles en {rango_txt}.")
    xs = _bordes_acumulados(anchos)
    ys = _bordes_acumulados(altos)
    ix = {c: i for i, c in enumerate(cols)}
    iy = {f: i for i, f in enumerate(filas)}

    def rect_de(fa, ca, fb, cb):
        """Rectángulo de las celdas visibles entre (fa, ca) y (fb, cb); None si nada es visible."""
        vc = [c for c in cols if ca <= c <= cb]
        vf = [f for f in filas if fa <= f <= fb]
        if not vc or not vf:
            return None
        return (xs[ix[vc[0]]], ys[iy[vf[0]]], xs[ix[vc[-1]] + 1], ys[iy[vf[-1]] + 1])

    region = {}  # (fila, col) → (f0, c0, f1, c1) de su combinada
    for (mc0, mf0, mc1, mf1) in combinadas:
        if mc1 < c0 or mc0 > c1 or mf1 < f0 or mf0 > f1:
            continue
        for f in range(max(mf0, f0), min(mf1, f1) + 1):
            for c in range(max(mc0, c0), min(mc1, c1) + 1):
                region[(f, c)] = (max(mf0, f0), max(mc0, c0), min(mf1, f1), min(mc1, c1))

    def celda(f, c):
        return ws._cells.get((f, c))

    def tiene_valor(f, c):
        x = celda(f, c)
        return x is not None and x.value is not None and str(x.value) != ""

    avisos.extend(avisos_previos)
    tabla = Tabla(ruta, huella(ruta), nombre_hoja, visibles, rango_txt, anchos, altos, avisos=avisos,
                  columnas=cols, filas=filas,
                  columnas_ocultas=[c for c in range(c0, c1 + 1) if c not in ix],
                  filas_ocultas=[f for f in range(f0, f1 + 1) if f not in iy], combinadas=combinadas,
                  avisos_rango=list(avisos_previos))
    tabla.imagenes = len(getattr(ws, "_images", [])) + _imagenes_en_celda(ruta)
    if tabla.imagenes:
        avisos.append(f"La hoja trae {tabla.imagenes} imagen(es): todavía no se dibujan en el plano.")

    hechas = set()
    sin_valor_guardado = []
    for f in filas:
        for c in cols:
            if (f, c) in hechas:
                continue
            reg = region.get((f, c))
            if reg is not None:
                if (f, c) != (reg[0], reg[1]) and (reg[0], reg[1]) in hechas:
                    continue
                fa, ca, fb, cb = reg
                ancla = celda(reg[0], reg[1]) if (reg[0], reg[1]) in ws._cells else None
                for ff in range(fa, fb + 1):
                    for cc in range(ca, cb + 1):
                        hechas.add((ff, cc))
                # La combinada empieza en una fila u columna oculta: su valor está en su ancla.
                if ancla is None:
                    ancla = celda(f, c)
            else:
                fa, ca, fb, cb = f, c, f, c
                ancla = celda(f, c)
                hechas.add((f, c))
            r = rect_de(fa, ca, fb, cb)
            if r is None or ancla is None:
                continue
            relleno = _relleno(ancla, tema, avisos)
            if relleno is not None:
                tabla.rellenos.append(Relleno(r, relleno))
            valor = ancla.value
            fc = wf._cells.get((ancla.row, ancla.column))
            if valor is None and fc is not None and fc.data_type == "f":
                sin_valor_guardado.append(ancla.coordinate)
                continue
            texto, aviso = formatear(valor, ancla.number_format, decimal, miles)
            if aviso:
                avisos.append(f"{ancla.coordinate}: {aviso}.")
            if not texto:
                continue
            a = ancla.alignment
            es_numero = isinstance(valor, (int, float)) and not isinstance(valor, bool)
            horizontal = _horizontal(a.horizontal, valor)
            ajustar = bool(a.wrap_text) or a.horizontal in ("justify", "distributed")
            if a.text_rotation:
                avisos.append(f"{ancla.coordinate}: el texto está girado {a.text_rotation}°: en el plano sale derecho.")
            if a.indent:
                avisos.append(f"{ancla.coordinate}: la sangría no se aplica.")
            if ESPACIOS_RAROS.search(texto):
                avisos.append(f"{ancla.coordinate}: «{_corto(texto)}» tiene varios espacios seguidos: con otra letra "
                              f"ese hueco cambia de largo (mejor corregirlo en el Excel).")
            libre = (r[0], r[2])
            if reg is None and not ajustar and not es_numero:
                libre = _libre(f, c, cols, xs, ix, horizontal, tiene_valor, region, r)
            fuente = ancla.font
            tabla.celdas.append(CeldaTabla(
                ancla.row, ancla.column, r, texto, bool(fuente.b), bool(fuente.i),
                float(fuente.sz or 11.0), _color(fuente.color, tema) or NEGRO, horizontal,
                _vertical(a.vertical), ajustar, libre))
    if sin_valor_guardado:
        avisos.append(f"{', '.join(sin_valor_guardado[:8])}{'…' if len(sin_valor_guardado) > 8 else ''}: fórmula(s) "
                      f"sin valor guardado. Abra el archivo en Excel y guárdelo para que se vea el resultado.")
    tabla.segmentos = _segmentos(ws, filas, cols, xs, ys, ix, iy, region, tema, avisos)
    _ = column_index_from_string  # (importado junto con los demás de openpyxl)
    return tabla


# --- leer el libro ------------------------------------------------------------------------------

def _abrir(ruta: Path, data_only: bool):
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException

    if not ruta.is_file():
        if es_de_la_cache(ruta):  # «sp:» (F5, R1b): sin la ruta de la caché, que lleva al usuario de Windows
            raise TablaInvalida(no_esta(ruta.name) + ".")
        raise TablaInvalida(f"No se encontró el Excel «{ruta}».")
    if ruta.suffix.lower() != ".xlsx":
        raise TablaInvalida(f"«{ruta.name}» no es un .xlsx (guárdelo como «Libro de Excel»).")
    try:
        return openpyxl.load_workbook(ruta, data_only=data_only)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError, ValueError) as e:
        raise TablaInvalida(f"No se pudo leer el Excel «{ruta.name}»: {e}") from None


def _area_impresion(ws):
    from openpyxl.utils import range_boundaries

    area = ws.print_area
    if not area:
        return None
    primera = (area[0] if isinstance(area, (list, tuple)) else str(area)).split(",")[0]
    primera = primera.split("!")[-1].replace("$", "").replace("'", "")
    try:
        c0, f0, c1, f1 = range_boundaries(primera)
    except ValueError:
        return None
    return None if None in (c0, f0, c1, f1) else (c0, f0, c1, f1)


def _usado(ws, combinadas, wf=None):
    """El rectángulo de las celdas con valor (o fórmula) o borde (y sus combinadas)."""
    puntos = []
    for (f, c), x in ws._cells.items():
        formula = wf._cells.get((f, c)) if wf is not None else None
        valor = (x.value is not None and str(x.value) != "") or (formula is not None and formula.data_type == "f")
        b = x.border
        borde = any(getattr(getattr(b, lado), "style", None) for lado in ("left", "right", "top", "bottom"))
        if valor or borde:
            puntos.append((f, c))
    if not puntos:
        raise TablaInvalida(f"La hoja «{ws.title}» está vacía.")
    f0 = min(p[0] for p in puntos)
    f1 = max(p[0] for p in puntos)
    c0 = min(p[1] for p in puntos)
    c1 = max(p[1] for p in puntos)
    for (mc0, mf0, mc1, mf1) in combinadas:
        if mf0 <= f1 and mf1 >= f0 and mc0 <= c1 and mc1 >= c0:
            f0, f1, c0, c1 = min(f0, mf0), max(f1, mf1), min(c0, mc0), max(c1, mc1)
    return c0, f0, c1, f1


def _rellenos_fuera(ws, rango) -> list[str]:
    c0, f0, c1, f1 = rango
    return [x.coordinate for (f, c), x in sorted(ws._cells.items())
            if not (c0 <= c <= c1 and f0 <= f <= f1)
            and x.fill is not None and x.fill.fill_type not in (None, "none")]


def _ancho_defecto(ws) -> float:
    formato = ws.sheet_format
    if formato.defaultColWidth:
        return float(formato.defaultColWidth)
    return float(formato.baseColWidth or 8) + ANCHO_BASE_EXTRA


def _bordes_acumulados(medidas):
    salida = [0.0]
    for m in medidas:
        salida.append(salida[-1] + m)
    return salida


def _imagenes_en_celda(ruta: Path) -> int:
    """Imágenes «Colocar en celda» de Excel 365 (xl/richData): openpyxl no las ve."""
    try:
        with zipfile.ZipFile(ruta) as z:
            return sum(1 for n in z.namelist() if n.startswith("xl/media/")) if any(
                n.startswith("xl/richData/") for n in z.namelist()) else 0
    except (zipfile.BadZipFile, OSError):
        return 0


# --- estilos ------------------------------------------------------------------------------------

def _horizontal(valor, contenido) -> str:
    if valor in ("center", "centerContinuous", "fill", "distributed"):
        return "centro"
    if valor == "right":
        return "der"
    if valor in ("left", "justify"):
        return "izq"
    # General: números a la derecha, texto a la izquierda, VERDADERO/FALSO al centro.
    if isinstance(contenido, bool):
        return "centro"
    if isinstance(contenido, (int, float)):
        return "der"
    return "izq"


def _vertical(valor) -> str:
    return {"top": "arriba", "center": "centro", "justify": "centro", "distributed": "centro"}.get(valor, "abajo")


def _relleno(x, tema, avisos) -> tuple[float, float, float] | None:
    f = x.fill
    tipo = getattr(f, "fill_type", None)
    if tipo in (None, "none"):
        return None
    color = _color(f.fgColor, tema)
    if tipo != "solid":
        avisos.append(f"{x.coordinate}: el relleno con trama («{tipo}») sale liso.")
    return color


def _colores_tema(libro) -> list[tuple[float, float, float]]:
    """Los colores del tema en el orden de Excel: fondo 1, texto 1, fondo 2, texto 2, énfasis…"""
    predeterminado = ["FFFFFF", "000000", "E8E8E8", "0E2841", "156082", "E97132", "196B24",
                      "0F9ED5", "A02B93", "4EA72E", "467886", "96607D"]
    try:
        raiz = ET.fromstring(libro.loaded_theme)
    except (TypeError, ET.ParseError):
        return [_hex(h) for h in predeterminado]
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    esquema = raiz.find(f".//{a}clrScheme")
    if esquema is None:
        return [_hex(h) for h in predeterminado]
    valores = []
    for hijo in list(esquema):
        srgb = hijo.find(f"{a}srgbClr")
        sistema = hijo.find(f"{a}sysClr")
        valores.append(srgb.get("val") if srgb is not None else sistema.get("lastClr", "000000")
                       if sistema is not None else "000000")
    # El archivo trae oscuro 1, claro 1, oscuro 2, claro 2; Excel numera claro 1 = 0, oscuro 1 = 1.
    if len(valores) >= 4:
        valores[0], valores[1], valores[2], valores[3] = valores[1], valores[0], valores[3], valores[2]
    return [_hex(h) for h in valores]


def _hex(h: str) -> tuple[float, float, float]:
    h = h[-6:]
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _color(color, tema) -> tuple[float, float, float] | None:
    """El color RGB (0 a 1) de un color de openpyxl: directo, del tema (con su aclarado) o indexado."""
    if color is None:
        return None
    from openpyxl.styles.colors import COLOR_INDEX

    tipo = getattr(color, "type", None)
    if tipo == "rgb" and isinstance(color.rgb, str):
        if color.rgb[:2] == "00" and len(color.rgb) == 8 and color.rgb == "00000000":
            return None
        base = _hex(color.rgb)
    elif tipo == "theme" and isinstance(color.theme, int) and 0 <= color.theme < len(tema):
        base = tema[color.theme]
    elif tipo == "indexed" and isinstance(color.indexed, int) and 0 <= color.indexed < len(COLOR_INDEX):
        if color.indexed in (64, 65):  # «automático»
            return None
        base = _hex(COLOR_INDEX[color.indexed])
    else:
        return None
    tinte = float(getattr(color, "tint", 0) or 0)
    if tinte:
        h, l, s = colorsys.rgb_to_hls(*base)
        l = l * (1 + tinte) if tinte < 0 else l * (1 - tinte) + tinte
        base = colorsys.hls_to_rgb(h, l, s)
    return tuple(round(v, 4) for v in base)


def _libre(f, c, cols, xs, ix, horizontal, tiene_valor, region, r):
    """Hasta dónde puede llegar el texto de una celda sin «ajustar»: las celdas vacías de al lado."""
    i = ix[c]
    izquierda, derecha = r[0], r[2]
    if horizontal in ("izq", "centro"):
        j = i + 1
        while j < len(cols) and not tiene_valor(f, cols[j]) and (f, cols[j]) not in region:
            derecha = xs[j + 1]
            j += 1
    if horizontal in ("der", "centro"):
        j = i - 1
        while j >= 0 and not tiene_valor(f, cols[j]) and (f, cols[j]) not in region:
            izquierda = xs[j]
            j -= 1
    if horizontal == "centro":  # centrado en su celda: lo que se pueda hacia los dos lados por igual
        medio = (r[0] + r[2]) / 2
        mitad = min(medio - izquierda, derecha - medio)
        izquierda, derecha = medio - mitad, medio + mitad
    return izquierda, derecha


def _segmentos(ws, filas, cols, xs, ys, ix, iy, region, tema, avisos):
    """Los bordes como segmentos (uno por lado de celda); sin los de dentro de una combinada.
    Entre dos celdas vecinas manda el borde más grueso de los dos."""
    segmentos = []
    dobles = False

    def lado(f, c, nombre):
        x = ws._cells.get((f, c))
        if x is None:
            return None
        b = getattr(x.border, nombre)
        return (b.style, b.color) if b is not None and b.style else None

    def mejor(a, b):
        if a is None:
            return b
        if b is None:
            return a
        return a if PESO_BORDE.get(a[0], 0) >= PESO_BORDE.get(b[0], 0) else b

    def misma_region(a, b):
        return a in region and b in region and region[a] == region[b]

    # Horizontales: encima de cada fila visible, y debajo de la última.
    for i, f in enumerate(filas + [None]):
        arriba_f = filas[i - 1] if i > 0 else None
        for c in cols:
            if f is not None and arriba_f is not None and misma_region((arriba_f, c), (f, c)):
                continue
            estilo = mejor(lado(f, c, "top") if f is not None else None,
                           lado(arriba_f, c, "bottom") if arriba_f is not None else None)
            if estilo is None:
                continue
            y = ys[i]
            segmentos.append(Segmento((xs[ix[c]], y), (xs[ix[c] + 1], y), estilo[0], _color(estilo[1], tema) or NEGRO))
            dobles |= estilo[0] == "double"
    # Verticales: a la izquierda de cada columna visible, y a la derecha de la última.
    for j, c in enumerate(cols + [None]):
        izq_c = cols[j - 1] if j > 0 else None
        for f in filas:
            if c is not None and izq_c is not None and misma_region((f, izq_c), (f, c)):
                continue
            estilo = mejor(lado(f, c, "left") if c is not None else None,
                           lado(f, izq_c, "right") if izq_c is not None else None)
            if estilo is None:
                continue
            x = xs[j]
            segmentos.append(Segmento((x, ys[iy[f]]), (x, ys[iy[f] + 1]), estilo[0], _color(estilo[1], tema) or NEGRO))
            dobles |= estilo[0] == "double"
    if dobles:
        avisos.append("Los bordes dobles salen como una sola línea.")
    return segmentos


def _corto(texto: str, n: int = 40) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= n else texto[:n - 1] + "…"


def texto_tabla(t: Tabla) -> str:
    """Resumen para la consola (comando leer-tabla)."""
    lineas = [f"Tabla «{t.nombre}» · hoja «{t.hoja}» (visibles: {', '.join(t.hojas)}) · rango {t.rango}",
              f"  Tamaño natural (Excel al 100 %): {t.ancho_mm:.1f} × {t.alto_mm:.1f} mm; "
              f"{len(t.anchos_mm)} columnas, {len(t.altos_mm)} filas visibles",
              f"  Celdas con texto: {len(t.celdas)}; rellenos: {len(t.rellenos)}; bordes: {len(t.segmentos)} tramos",
              f"  SHA-256: {t.sha256[:16]}…"]
    for c in t.celdas[:60]:
        estilo = ("N" if c.negrita else "") + ("C" if c.cursiva else "")
        lineas.append(f"  {c.fila:>3},{c.col:>3} [{c.rect_mm[0]:6.1f} {c.rect_mm[1]:6.1f} "
                      f"{c.rect_mm[2] - c.rect_mm[0]:5.1f}×{c.rect_mm[3] - c.rect_mm[1]:5.1f}] "
                      f"{c.tamano_pt:g}pt{(' ' + estilo) if estilo else ''} {c.horizontal}/{c.vertical}"
                      f"{' ajustar' if c.ajustar else ''}: «{_corto(c.texto, 60)}»")
    if len(t.celdas) > 60:
        lineas.append(f"  … y {len(t.celdas) - 60} celdas más")
    for a in t.avisos:
        lineas.append(f"  Aviso: {a}")
    return "\n".join(lineas)
