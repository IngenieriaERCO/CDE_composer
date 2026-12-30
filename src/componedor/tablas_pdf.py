"""Dibujar una tabla de Excel en PDF, como vector (T2): rellenos, texto real y bordes.

`maquetar_tabla` acomoda cada texto en su celda al tamaño pedido (`ancho_mm`; el alto sigue la
proporción del Excel: todo crece junto, letra incluida). `tabla_a_pdf` da un PDF de una página
del tamaño de la tabla, que `componer` pone en la hoja con `show_pdf_page` (sigue siendo vector)
y que el servidor del editor usa para la vista previa (lo mismo que saldrá en el plano).

Reglas del texto (como Excel):
  - letra Arial Narrow (normal, negrita, cursiva) al tamaño del Excel por la escala;
  - horizontal izquierda / centro / derecha con un margen de 0,55 mm (a escala 1) contra la celda;
    vertical arriba / centro / abajo;
  - «ajustar texto»: se parte por palabras y respeta los saltos de línea; sin «ajustar», una línea
    que puede invadir las celdas vacías de al lado (`CeldaTabla.libre_mm`);
  - si no cabe, se achica de 5 % en 5 % hasta que quepa y se avisa («se escribió al 85 %»): nunca
    se corta ni se sale de su celda.

La tabla lleva fondo blanco (como la hoja de Excel): tapa la ortofoto y la cuadrícula.

Los bordes tienen grosor fijo en mm (como las plumillas de CAD), no crecen con la tabla: fino
0,13 mm, medio 0,25 mm, grueso 0,5 mm; los punteados y discontinuos con su trazo.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from componedor.configuracion import ConfigTablas
from componedor.fuente import altura_mayusculas
from componedor.tablas_excel import Tabla, TablaInvalida
from componedor.textos_pdf import cmap_tounicode
from componedor.unidades import mm_a_pt, pt_a_mm

MARGEN_H_MM = 0.55  # a escala 1, contra el borde de la celda
MARGEN_V_MM = 0.3
INTERLINEADO = 1.2  # entre bases, en veces el tamaño de la letra
PASO_REDUCCION = 0.05
REDUCCION_MINIMA = 0.1
LETRA_MINIMA_MM = 2.0  # por debajo, aviso ámbar (altura de las mayúsculas)
TOL_MM = 0.1
GROSORES_MM = {"hair": 0.05, "thin": 0.13, "dotted": 0.13, "dashed": 0.13, "dashDot": 0.13,
               "dashDotDot": 0.13, "double": 0.13, "medium": 0.25, "mediumDashed": 0.25,
               "mediumDashDot": 0.25, "mediumDashDotDot": 0.25, "slantDashDot": 0.25, "thick": 0.5}
TRAZOS = {"dotted": "[0.4 0.8] 0", "dashed": "[2 1] 0", "mediumDashed": "[3 1.5] 0",
          "dashDot": "[2 1 0.4 1] 0", "mediumDashDot": "[3 1.5 0.6 1.5] 0",
          "dashDotDot": "[2 1 0.4 1 0.4 1] 0", "mediumDashDotDot": "[3 1.5 0.6 1.5 0.6 1.5] 0",
          "slantDashDot": "[3 1.5 0.6 1.5] 0"}
NOMBRES_PDF = {"normal": "TablaN", "negrita": "TablaB", "cursiva": "TablaI", "negrita_cursiva": "TablaBI"}


@dataclass
class FuentesTabla:
    rutas: dict[str, Path]
    fuentes: dict[str, pymupdf.Font]
    cap: float  # altura de las mayúsculas / em (de la normal)

    def de(self, negrita: bool, cursiva: bool) -> str:
        return ("negrita_cursiva" if negrita and cursiva else "negrita" if negrita
                else "cursiva" if cursiva else "normal")


@dataclass(frozen=True)
class LineaTabla:
    texto: str
    x_mm: float  # inicio de la línea base (mm de la tabla, Y hacia abajo)
    base_mm: float
    ancho_mm: float
    tamano_pt: float
    estilo: str
    color: tuple[float, float, float]


@dataclass(frozen=True)
class TextoCelda:
    ref: str  # «B3»
    lineas: tuple[LineaTabla, ...]
    caja_mm: tuple[float, float, float, float]  # de donde no se puede salir (su celda, o las libres)
    reduccion: float = 1.0  # 1: al tamaño del Excel


@dataclass
class TablaMaquetada:
    tabla: Tabla
    ancho_mm: float
    alto_mm: float
    escala: float  # ancho_mm / ancho natural
    rellenos: list = field(default_factory=list)  # [(rect, color)]
    segmentos: list = field(default_factory=list)  # [(p0, p1, estilo, color)]
    textos: list[TextoCelda] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    letra_min_mm: float | None = None  # altura de las mayúsculas más chicas (None: sin texto)


def cargar_fuentes(config: ConfigTablas | None = None) -> FuentesTabla:
    """Las cuatro letras de la tabla. TablaInvalida si falta alguna (dice cuál y dónde)."""
    config = config or ConfigTablas()
    rutas, fuentes = {}, {}
    for estilo, ruta in config.fuentes:
        if not ruta.is_file():
            raise TablaInvalida(f"No se encontró la letra de las tablas «{ruta}» ({estilo}). Instale Arial Narrow "
                                f"(viene con Office) o indique otra en componedor.json (tablas.fuentes).")
        rutas[estilo] = ruta
        fuentes[estilo] = pymupdf.Font(fontfile=str(ruta))
    cap = altura_mayusculas(rutas["normal"].read_bytes()) or 0.716
    return FuentesTabla(rutas, fuentes, cap)


def maquetar_tabla(tabla: Tabla, ancho_mm: float | None, fuentes: FuentesTabla) -> TablaMaquetada:
    """La tabla a `ancho_mm` (None: su tamaño natural)."""
    from openpyxl.utils import get_column_letter

    s = (ancho_mm / tabla.ancho_mm) if ancho_mm else 1.0
    m = TablaMaquetada(tabla, tabla.ancho_mm * s, tabla.alto_mm * s, s)
    esc = lambda r: tuple(v * s for v in r)  # noqa: E731
    m.rellenos = [(esc(r.rect_mm), r.color) for r in tabla.rellenos]
    m.segmentos = [((a * s, b * s), (c * s, d * s), seg.estilo, seg.color)
                   for seg in tabla.segmentos for (a, b), (c, d) in [(seg.p0, seg.p1)]]
    m.avisos = list(tabla.avisos)
    for celda in tabla.celdas:
        ref = f"{get_column_letter(celda.col)}{celda.fila}"
        texto = _acomodar(celda, ref, s, fuentes, m.avisos)
        m.textos.append(texto)
        for linea in texto.lineas:
            cap = pt_a_mm(linea.tamano_pt) * fuentes.cap
            m.letra_min_mm = cap if m.letra_min_mm is None else min(m.letra_min_mm, cap)
    if m.letra_min_mm is not None and m.letra_min_mm < LETRA_MINIMA_MM - 1e-9:
        m.avisos.append(f"La letra más chica queda de {m.letra_min_mm:.2f} mm (menos de {LETRA_MINIMA_MM:g} mm): "
                        f"agrande la tabla si cuesta leerla.")
    return m


def _acomodar(celda, ref: str, s: float, fuentes: FuentesTabla, avisos: list[str]) -> TextoCelda:
    estilo = fuentes.de(celda.negrita, celda.cursiva)
    fuente = fuentes.fuentes[estilo]
    texto = celda.texto
    faltan = sorted({c for c in texto if not c.isspace() and not fuente.has_glyph(ord(c))})
    if faltan:
        avisos.append(f"{ref}: la letra no tiene {' '.join(faltan)}: sale «?».")
        texto = "".join("?" if c in faltan else c for c in texto)
    x0, y0, x1, y1 = (v * s for v in celda.rect_mm)
    libre0, libre1 = (v * s for v in celda.libre_mm)
    pad_h, pad_v = MARGEN_H_MM * s, MARGEN_V_MM * s
    parrafos = texto.split("\n") if celda.ajustar else [" ".join(texto.split("\n"))]
    medio = (x0 + x1) / 2
    factor = 1.0
    while True:
        tam = celda.tamano_pt * s * factor
        ancho = lambda t: pt_a_mm(fuente.text_length(t, fontsize=tam))  # noqa: E731
        if celda.ajustar:
            lineas = _partir(parrafos, (x1 - x0) - 2 * pad_h, ancho)
        else:
            lineas = [p.strip() if celda.horizontal != "izq" else p.rstrip() for p in parrafos]
        anchos = [ancho(t) for t in lineas]
        tam_mm = pt_a_mm(tam)
        asc, desc = fuente.ascender * tam_mm, -fuente.descender * tam_mm
        paso = INTERLINEADO * tam_mm
        bloque = (len(lineas) - 1) * paso + asc + desc
        cabe_alto = bloque <= (y1 - y0) - 2 * pad_v + 1e-9
        if celda.ajustar:
            cabe_ancho = all(w <= (x1 - x0) - 2 * pad_h + 1e-9 for w in anchos)
        elif celda.horizontal == "izq":
            cabe_ancho = all(x0 + pad_h + w <= libre1 - pad_h + 1e-9 for w in anchos)
        elif celda.horizontal == "der":
            cabe_ancho = all(x1 - pad_h - w >= libre0 + pad_h - 1e-9 for w in anchos)
        else:
            cabe_ancho = all(w / 2 <= min(medio - libre0, libre1 - medio) - pad_h + 1e-9 for w in anchos)
        if (cabe_alto and cabe_ancho) or factor <= REDUCCION_MINIMA + 1e-9:
            break
        factor = round(factor - PASO_REDUCCION, 2)
    if factor < 1.0:
        avisos.append(f"{ref}: «{_corto(texto)}» no cabe en su celda: se escribió al {round(factor * 100)} %.")
    # Vertical: el bloque de líneas arriba, al centro o abajo.
    if celda.vertical == "arriba":
        primera = y0 + pad_v + asc
    elif celda.vertical == "centro":
        primera = (y0 + y1) / 2 - bloque / 2 + asc
    else:
        primera = y1 - pad_v - desc - (len(lineas) - 1) * paso
    colocadas = []
    for i, (t, w) in enumerate(zip(lineas, anchos)):
        if not t.strip():
            continue
        if celda.horizontal == "izq":
            x = x0 + pad_h
        elif celda.horizontal == "der":
            x = x1 - pad_h - w
        else:
            x = medio - w / 2
        colocadas.append(LineaTabla(t, x, primera + i * paso, w, tam, estilo, celda.color))
    caja = (min(x0, libre0), y0, max(x1, libre1), y1)
    return TextoCelda(ref, tuple(colocadas), caja, factor)


def _partir(parrafos: list[str], ancho_util: float, ancho) -> list[str]:
    lineas = []
    for parrafo in parrafos:
        actual = ""
        for palabra in parrafo.split():
            candidata = f"{actual} {palabra}" if actual else palabra
            if actual and ancho(candidata) > ancho_util + 1e-9:
                lineas.append(actual)
                actual = palabra
            else:
                actual = candidata
        lineas.append(actual)
    return lineas


def tabla_a_pdf(m: TablaMaquetada, fuentes: FuentesTabla, cuadricula: bool = False) -> pymupdf.Document:
    """Un PDF de una página del tamaño de la tabla: rellenos, textos y bordes, todo vector.
    `cuadricula`: las líneas grises de las celdas, como en Excel (solo para elegir el rango en el
    editor; nunca en el plano)."""
    doc = pymupdf.open()
    page = doc.new_page(width=mm_a_pt(m.ancho_mm), height=mm_a_pt(m.alto_mm))
    pt = mm_a_pt
    # Fondo blanco, como la hoja de Excel: la ortofoto y la cuadrícula no se ven a través.
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1), width=0)
    if cuadricula:
        gris = page.new_shape()
        x = 0.0
        for w in [0.0] + [v * m.escala for v in m.tabla.anchos_mm]:
            x += w
            gris.draw_line(pymupdf.Point(pt(x), 0), pymupdf.Point(pt(x), page.rect.height))
        y = 0.0
        for h in [0.0] + [v * m.escala for v in m.tabla.altos_mm]:
            y += h
            gris.draw_line(pymupdf.Point(0, pt(y)), pymupdf.Point(page.rect.width, pt(y)))
        gris.finish(color=(0.82, 0.82, 0.82), width=0.4)
        gris.commit()
    for rect, color in m.rellenos:
        page.draw_rect(pymupdf.Rect(*(pt(v) for v in rect)), color=None, fill=color, width=0)
    usados: dict[str, str] = {}
    for texto in m.textos:
        for linea in texto.lineas:
            nombre = NOMBRES_PDF[linea.estilo]
            if nombre not in usados:
                page.insert_font(fontname=nombre, fontfile=str(fuentes.rutas[linea.estilo]))
                usados[nombre] = ""
            usados[nombre] += linea.texto
            page.insert_text((pt(linea.x_mm), pt(linea.base_mm)), linea.texto, fontname=nombre,
                             fontsize=linea.tamano_pt, color=linea.color)
    grupos: dict[tuple, list] = {}
    for p0, p1, estilo, color in m.segmentos:
        grupos.setdefault((estilo, color), []).append((p0, p1))
    for (estilo, color), lineas in grupos.items():
        forma = page.new_shape()
        for p0, p1 in _unir(lineas):
            forma.draw_line(pymupdf.Point(pt(p0[0]), pt(p0[1])), pymupdf.Point(pt(p1[0]), pt(p1[1])))
        forma.finish(color=color, width=pt(GROSORES_MM.get(estilo, 0.13)), dashes=TRAZOS.get(estilo),
                     lineCap=0, closePath=False)
        forma.commit()
    # Texto buscable correcto (ver textos_pdf): el ToUnicode de cada letra con lo que se escribió.
    for estilo, nombre_pdf in NOMBRES_PDF.items():
        if nombre_pdf in usados:
            _tounicode(page, nombre_pdf, usados[nombre_pdf], fuentes.fuentes[estilo])
    return doc


def _unir(lineas: list) -> list:
    """Junta los tramos seguidos de una misma recta (menos trazos, mismo dibujo)."""
    horizontales: dict[float, list] = {}
    verticales: dict[float, list] = {}
    otras = []
    for p0, p1 in lineas:
        if abs(p0[1] - p1[1]) < 1e-9:
            horizontales.setdefault(round(p0[1], 6), []).append(tuple(sorted((p0[0], p1[0]))))
        elif abs(p0[0] - p1[0]) < 1e-9:
            verticales.setdefault(round(p0[0], 6), []).append(tuple(sorted((p0[1], p1[1]))))
        else:
            otras.append((p0, p1))
    salida = []
    for y, tramos in horizontales.items():
        for a, b in _fusionar(tramos):
            salida.append(((a, y), (b, y)))
    for x, tramos in verticales.items():
        for a, b in _fusionar(tramos):
            salida.append(((x, a), (x, b)))
    return salida + otras


def _fusionar(tramos):
    tramos = sorted(tramos)
    salida = [list(tramos[0])]
    for a, b in tramos[1:]:
        if a <= salida[-1][1] + 1e-6:
            salida[-1][1] = max(salida[-1][1], b)
        else:
            salida.append([a, b])
    return salida


def _tounicode(page: pymupdf.Page, nombre: str, texto: str, fuente: pymupdf.Font) -> None:
    glifos: dict[int, str] = {}
    for c in texto:
        g = fuente.has_glyph(ord(c))
        if g:
            glifos.setdefault(g, c)
    xref = next((f[0] for f in page.get_fonts() if f[4] == nombre), None)
    if xref is None:
        return
    doc = page.parent
    tipo, valor = doc.xref_get_key(xref, "ToUnicode")
    if tipo == "xref":
        doc.update_stream(int(valor.split()[0]), cmap_tounicode(glifos))
    else:
        nuevo = doc.get_new_xref()
        doc.update_object(nuevo, "<<>>")
        doc.update_stream(nuevo, cmap_tounicode(glifos))
        doc.xref_set_key(xref, "ToUnicode", f"{nuevo} 0 R")


def png_tabla(m: TablaMaquetada, fuentes: FuentesTabla, px_max: int = 2400, cuadricula: bool = False) -> bytes:
    """La vista previa del editor: el mismo PDF, como imagen (a lo sumo `px_max` de ancho)."""
    with tabla_a_pdf(m, fuentes, cuadricula) as doc:
        return png_pagina(doc[0], px_max)


def png_pagina(page: pymupdf.Page, px_max: int = 2400) -> bytes:
    zoom = min(px_max / page.rect.width, 300 / 72)
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


def verificar_tabla(page: pymupdf.Page, m: TablaMaquetada, origen_pt: tuple[float, float],
                    nombre: str) -> list[str]:
    """En el PDF ya guardado: cada línea de texto de la tabla está escrita (el mismo texto) en
    su base (±0,1 mm) y dentro de su celda. `origen_pt`: la esquina superior izquierda de la
    tabla en la página (pt, Y hacia abajo)."""
    tol = mm_a_pt(TOL_MM)
    caracteres = []
    for bloque in page.get_text("rawdict")["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                for ch in span["chars"]:
                    caracteres.append((ch["c"], ch["origin"], pymupdf.Rect(ch["bbox"])))
    ox, oy = origen_pt
    problemas = []
    for texto in m.textos:
        caja = pymupdf.Rect(ox + mm_a_pt(texto.caja_mm[0]), oy + mm_a_pt(texto.caja_mm[1]),
                            ox + mm_a_pt(texto.caja_mm[2]), oy + mm_a_pt(texto.caja_mm[3]))
        for linea in texto.lineas:
            x = ox + mm_a_pt(linea.x_mm)
            y = oy + mm_a_pt(linea.base_mm)
            fin = x + mm_a_pt(linea.ancho_mm)
            # Sin espacios: el lector de PDF puede agregarlos u omitirlos (como en textos_pdf).
            leidos = [(o[0], c, r) for c, o, r in caracteres
                      if not c.isspace() and abs(o[1] - y) <= tol and x - tol <= o[0] <= fin + tol]
            leidos.sort()
            leido = "".join(c for _, c, _ in leidos if not c.isspace())
            esperado = "".join(c for c in linea.texto if not c.isspace())
            if leido != esperado or not leidos:
                problemas.append(f"tabla '{nombre}', celda {texto.ref}: se esperaba «{linea.texto}» y se lee «{leido}»")
                continue
            union = pymupdf.Rect(min(r.x0 for _, _, r in leidos), y - 0.01, max(r.x1 for _, _, r in leidos), y)
            if union.x0 < caja.x0 - tol or union.x1 > caja.x1 + tol or y > caja.y1 + tol or y < caja.y0 - tol:
                problemas.append(f"tabla '{nombre}', celda {texto.ref}: «{linea.texto}» se sale de su celda")
    return problemas


def _corto(texto: str, n: int = 40) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= n else texto[:n - 1] + "…"
