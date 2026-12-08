"""Rosa de los vientos de 8 puntas (R3): convierte el DXF de ERCO a una geometría en JSON.

El DXF (`data/input/ROSA_VIENTOS.dxf`, no va a git) trae la rosa dibujada en el Model Space: líneas
(LWPOLYLINE), arcos (ARC), un sombreado sólido (HATCH de contornos poligonales) y las letras N, S, E, W
(TEXT, fuente Bodoni). Aquí se lee (solo esas entidades), se ENDEREZA (el original viene inclinado unos
−0,36°: la punta norte queda exacta hacia arriba), se centra en el centro de los anillos y se escala a
«radio de la estrella = 1». Las letras se guardan como CONTORNOS de la fuente (no como texto): en el PDF se
ven igual en cualquier equipo, sin incrustar la fuente.

El JSON resultante (formatos/rosa_8_puntas.json) es lo único que va a git; `rosa_detalle.py` lo lee y
`rosa_pdf.py` lo dibuja. Se rehace con `python -m componedor.cli convertir-rosa`.
"""

import hashlib
import json
import math
import re
from pathlib import Path

import pymupdf

VERSION = 1
DECIMALES = 6
# El conjunto (estrella y letras) cabe en este cuadrado por defecto: el de la rosa del rótulo A1.
LADO_POR_DEFECTO_MM = 39.0
GROSOR_POR_DEFECTO_MM = 0.18  # grosor de las líneas en el papel (se ajusta en R5 contra el original)
FUENTE_ROSA = "C:/Windows/Fonts/BOD_R.TTF"  # Bodoni, la del estilo «North Arrow Text» del DXF
TAMANO_FUENTE_SVG = 100.0  # tamaño con que se piden los contornos a PyMuPDF (no influye en el resultado)


class RosaDxfInvalida(ValueError):
    """El DXF no se puede convertir (entidades no soportadas, sin estrella, etc.)."""


# --- leer el DXF (pares código / valor) ------------------------------------------------------------

def _pares(texto: str) -> list[tuple[int, str]]:
    lineas = texto.splitlines()
    if len(lineas) % 2:
        lineas = lineas[:-1]
    pares = []
    for i in range(0, len(lineas), 2):
        try:
            pares.append((int(lineas[i].strip()), lineas[i + 1]))
        except ValueError as e:
            raise RosaDxfInvalida(f"línea {i + 1} del DXF: se esperaba un código de grupo; tiene {lineas[i]!r}") from e
    return pares


def entidades(texto: str) -> list[tuple[str, list[tuple[int, str]]]]:
    """Las entidades de la sección ENTITIES: [(tipo, [(código, valor), ...])]."""
    pares = _pares(texto)
    salida, actual, en_entidades = [], None, False
    for i, (codigo, valor) in enumerate(pares):
        if codigo == 0:
            if actual is not None:
                salida.append(actual)
                actual = None
            if valor == "SECTION":
                en_entidades = i + 1 < len(pares) and pares[i + 1] == (2, "ENTITIES")
            elif valor == "ENDSEC":
                en_entidades = False
            elif en_entidades:
                actual = (valor, [])
            continue
        if actual is not None:
            actual[1].append((codigo, valor))
    return salida


def _primero(grupos, codigo, defecto=None):
    return next((v for c, v in grupos if c == codigo), defecto)


def _numero(grupos, codigo, defecto=None) -> float:
    v = _primero(grupos, codigo)
    if v is None:
        if defecto is None:
            raise RosaDxfInvalida(f"falta el código {codigo}")
        return defecto
    return float(v)


def _lwpolyline(grupos) -> tuple[list[tuple[float, float]], bool]:
    if any(c == 42 and float(v) != 0 for c, v in grupos):
        raise RosaDxfInvalida("una LWPOLYLINE con arcos (bulge): no está soportada")
    xs = [float(v) for c, v in grupos if c == 10]
    ys = [float(v) for c, v in grupos if c == 20]
    cerrada = int(_numero(grupos, 70, 0)) & 1 == 1
    return list(zip(xs, ys)), cerrada


def _hatch(grupos) -> list[list[tuple[float, float]]]:
    """Los contornos de un HATCH sólido (solo contornos poligonales, sin arcos)."""
    if _primero(grupos, 2) != "SOLID":
        raise RosaDxfInvalida("un HATCH que no es sólido: no está soportado")
    contornos, i = [], 0
    n = len(grupos)
    while i < n and grupos[i][0] != 91:
        i += 1
    if i == n:
        raise RosaDxfInvalida("un HATCH sin contornos (código 91)")
    cuantos = int(grupos[i][1])
    i += 1
    for _ in range(cuantos):
        while i < n and grupos[i][0] != 92:
            i += 1
        tipo = int(grupos[i][1])
        if not tipo & 2:
            raise RosaDxfInvalida("un HATCH con contorno de aristas (no poligonal): no está soportado")
        i += 1
        con_bulge = int(grupos[i][1]) if grupos[i][0] == 72 else 0
        i += 1
        if grupos[i][0] == 73:
            i += 1
        if grupos[i][0] != 93:
            raise RosaDxfInvalida("un HATCH con un contorno sin número de vértices (93)")
        vertices = int(grupos[i][1])
        i += 1
        puntos = []
        for _ in range(vertices):
            x = float(grupos[i][1])
            y = float(grupos[i + 1][1])
            i += 2
            if con_bulge and i < n and grupos[i][0] == 42:
                if float(grupos[i][1]) != 0:
                    raise RosaDxfInvalida("un HATCH con contorno curvo (bulge): no está soportado")
                i += 1
            puntos.append((x, y))
        contornos.append(puntos)
    return contornos


def leer_dxf(texto: str) -> dict:
    """Las entidades de la rosa en unidades del DXF: {lineas, arcos, rellenos, textos}."""
    lineas, arcos, rellenos, textos, otras = [], [], [], [], set()
    for tipo, g in entidades(texto):
        if tipo == "LWPOLYLINE":
            puntos, cerrada = _lwpolyline(g)
            if len(puntos) >= 2:
                lineas.append(puntos + [puntos[0]] if cerrada else puntos)
        elif tipo == "LINE":
            lineas.append([(_numero(g, 10), _numero(g, 20)), (_numero(g, 11), _numero(g, 21))])
        elif tipo == "ARC":
            arcos.append({"centro": (_numero(g, 10), _numero(g, 20)), "radio": _numero(g, 40),
                          "desde": _numero(g, 50), "hasta": _numero(g, 51)})
        elif tipo == "HATCH":
            rellenos.extend(_hatch(g))
        elif tipo == "TEXT":
            textos.append({"texto": _primero(g, 1, ""), "altura": _numero(g, 40), "giro": _numero(g, 50, 0.0),
                           "insercion": (_numero(g, 10), _numero(g, 20)),
                           "alineacion": (_numero(g, 11, _numero(g, 10)), _numero(g, 21, _numero(g, 20))),
                           "h": int(_numero(g, 72, 0)), "v": int(_numero(g, 73, 0))})
        else:
            otras.add(tipo)
    if otras:
        raise RosaDxfInvalida(f"entidades no soportadas en la rosa: {', '.join(sorted(otras))}")
    if not arcos and not lineas:
        raise RosaDxfInvalida("el DXF no trae líneas ni arcos")
    return {"lineas": lineas, "arcos": arcos, "rellenos": rellenos, "textos": textos}


# --- contornos de las letras (PyMuPDF: texto → SVG con trazos) --------------------------------------

_NUMERO = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def _ops_svg(d: str) -> list[list]:
    """Una ruta SVG con M, L, H, V, C y Z absolutos (lo que da MuPDF) → [["m", x, y], ["l", ...], ["c", ...], ["h"]]."""
    fichas = re.findall(r"[MLHVCZmlhvcz]|" + _NUMERO, d)
    ops, i, cmd, x, y = [], 0, None, 0.0, 0.0
    while i < len(fichas):
        f = fichas[i]
        if f.isalpha():
            cmd = f
            i += 1
            if cmd in "Zz":
                ops.append(["h"])
            continue
        if cmd is None or cmd.islower():
            raise RosaDxfInvalida(f"ruta de letra con un comando no soportado: {cmd!r}")
        n = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6}[cmd]
        v = [float(t) for t in fichas[i:i + n]]
        i += n
        if cmd == "M":
            x, y = v
            ops.append(["m", x, y])
            cmd = "L"  # después de M, los pares que siguen son L
        elif cmd == "L":
            x, y = v
            ops.append(["l", x, y])
        elif cmd == "H":
            x = v[0]
            ops.append(["l", x, y])
        elif cmd == "V":
            y = v[0]
            ops.append(["l", x, y])
        else:
            x, y = v[4], v[5]
            ops.append(["c", *v])
    return ops


def contorno_letra(caracter: str, archivo_fuente: Path) -> tuple[list[list], float]:
    """El contorno de una letra en unidades «em» (Y arriba, origen en la base izquierda de la pluma) y su
    avance en em."""
    doc = pymupdf.open()
    pagina = doc.new_page(width=400, height=400)
    pagina.insert_text((100, 300), caracter, fontsize=TAMANO_FUENTE_SVG, fontfile=str(archivo_fuente), fontname="rosa")
    svg = pagina.get_svg_image(text_as_path=True)
    rutas = dict(re.findall(r'<path id="([^"]+)" d="([^"]*)"', svg))
    usos = re.findall(r'<use[^>]*xlink:href="#([^"]+)"', svg)
    if len(usos) != 1 or usos[0] not in rutas:
        raise RosaDxfInvalida(f"no se pudo sacar el contorno de la letra {caracter!r} de {archivo_fuente.name}")
    avance = pymupdf.Font(fontfile=str(archivo_fuente)).glyph_advance(ord(caracter))
    return _ops_svg(rutas[usos[0]]), avance


def puntos_ops(ops):
    for op in ops:
        for k in range(1, len(op), 2):
            yield op[k], op[k + 1]


def _caja(puntos) -> tuple[float, float, float, float]:
    xs, ys = zip(*puntos)
    return min(xs), min(ys), max(xs), max(ys)


def letra_en_dxf(texto: dict, archivo_fuente: Path) -> list[list]:
    """Los contornos de un TEXT en unidades del DXF. Como AutoCAD con una fuente TrueType: el punto de
    inserción (10) es la base izquierda de la pluma y el «em» de la fuente se deduce de la alineación (11):
    centrado (72 = 1) va a la mitad del AVANCE de las letras (verificado con las 4 letras del DXF de ERCO:
    las cuatro dan el mismo em, 385,951 unidades)."""
    ops = []
    x_pluma = 0.0
    for caracter in texto["texto"]:
        o, avance = contorno_letra(caracter, archivo_fuente)
        ops.extend([[op[0], *[v + (x_pluma if k % 2 == 0 else 0.0) for k, v in enumerate(op[1:])]] for op in o])
        x_pluma += avance
    if not ops:
        return []
    angulo = math.radians(texto["giro"])
    c, s = math.cos(angulo), math.sin(angulo)
    ix, iy = texto["insercion"]
    ax, ay = texto["alineacion"]
    # La alineación en el marco del texto (sin girar), relativa a la inserción.
    dx = c * (ax - ix) + s * (ay - iy)
    if texto["h"] == 1 and abs(dx) > 1e-9 and x_pluma > 0:
        em = dx / (x_pluma / 2)
    else:  # sin alineación útil: la altura del texto como altura de la mayúscula (≈ AutoCAD)
        em = texto["altura"] / max(y for _, y in puntos_ops(ops))

    def a_dxf(x, y):
        x, y = x * em, y * em
        return ix + c * x - s * y, iy + s * x + c * y
    salida = []
    for op in ops:
        nuevos = []
        for k in range(1, len(op), 2):
            nuevos.extend(a_dxf(op[k], op[k + 1]))
        salida.append([op[0], *nuevos])
    return salida


# --- enderezar, centrar y escalar -------------------------------------------------------------------

def _centro(geo) -> tuple[float, float]:
    if geo["arcos"]:
        cx = sum(a["centro"][0] for a in geo["arcos"]) / len(geo["arcos"])
        cy = sum(a["centro"][1] for a in geo["arcos"]) / len(geo["arcos"])
        return cx, cy
    x0, y0, x1, y1 = _caja([p for linea in geo["lineas"] for p in linea])
    return (x0 + x1) / 2, (y0 + y1) / 2


def _punta_norte(geo, centro) -> tuple[float, float]:
    """El vértice más lejano del centro, de los que apuntan hacia arriba (±45°)."""
    cx, cy = centro
    candidatos = [p for linea in geo["lineas"] for p in linea
                  if abs(math.atan2(p[0] - cx, p[1] - cy)) < math.pi / 4]
    if not candidatos:
        raise RosaDxfInvalida("no se encontró la punta norte de la estrella")
    return max(candidatos, key=lambda p: math.hypot(p[0] - cx, p[1] - cy))


def convertir(texto_dxf: str, archivo_fuente: Path, nombre: str = "ROSA_VIENTOS.dxf") -> dict:
    """El DXF de la rosa → la geometría normalizada (dict listo para JSON)."""
    geo = leer_dxf(texto_dxf)
    centro = _centro(geo)
    nx, ny = _punta_norte(geo, centro)
    radio = math.hypot(nx - centro[0], ny - centro[1])
    enderezar = math.atan2(nx - centro[0], ny - centro[1])  # radianes, antihorario: lleva la punta a 0°
    c, s = math.cos(enderezar), math.sin(enderezar)

    def p(x, y):
        dx, dy = (x - centro[0]) / radio, (y - centro[1]) / radio
        return [round(c * dx - s * dy, DECIMALES) + 0.0, round(s * dx + c * dy, DECIMALES) + 0.0]

    def ops(o):
        return [[op[0], *[v for k in range(1, len(op), 2) for v in p(op[k], op[k + 1])]] for op in o]

    grados = math.degrees(enderezar)
    salida = {
        "version": VERSION,
        "descripcion": "Rosa de los vientos de 8 puntas (ERCO). Centro en (0, 0), Y hacia arriba, radio de la "
                       "estrella = 1; norte exacto hacia arriba.",
        "origen": {"archivo": nombre, "sha256": hashlib.sha256(texto_dxf.encode("utf-8")).hexdigest(),
                   "enderezada_grados": round(grados, 6), "fuente_letras": archivo_fuente.name},
        "lineas": [[p(x, y) for x, y in linea] for linea in geo["lineas"]],
        "arcos": [{"centro": p(*a["centro"]), "radio": round(a["radio"] / radio, DECIMALES),
                   "desde": round((a["desde"] + grados) % 360, DECIMALES),
                   "hasta": round((a["hasta"] + grados) % 360, DECIMALES)} for a in geo["arcos"]],
        "rellenos": [[p(x, y) for x, y in contorno] for contorno in geo["rellenos"]],
        "letras": [{"texto": t["texto"], "trazos": ops(letra_en_dxf(t, archivo_fuente))} for t in geo["textos"]],
        "grosor_mm": GROSOR_POR_DEFECTO_MM,
    }
    caja = caja_geometria(salida)
    salida["caja"] = [round(v, DECIMALES) for v in caja]
    lado = max(caja[2] - caja[0], caja[3] - caja[1])
    salida["diametro_por_defecto_mm"] = math.floor(LADO_POR_DEFECTO_MM * 2 / lado * 10) / 10
    return salida


def puntos_arco(arco: dict, pasos_por_vuelta: int = 72) -> list[tuple[float, float]]:
    """Puntos de un arco (antihorario de `desde` a `hasta`, en grados) para medir su caja."""
    a0, a1 = arco["desde"], arco["hasta"]
    barrido = (a1 - a0) % 360 or 360
    n = max(2, math.ceil(pasos_por_vuelta * barrido / 360))
    (cx, cy), r = arco["centro"], arco["radio"]
    return [(cx + r * math.cos(math.radians(a0 + barrido * i / n)), cy + r * math.sin(math.radians(a0 + barrido * i / n)))
            for i in range(n + 1)]


def caja_geometria(geo: dict) -> tuple[float, float, float, float]:
    """La caja de toda la rosa (líneas, arcos, rellenos y letras) en sus unidades."""
    puntos = [tuple(q) for linea in geo["lineas"] for q in linea]
    puntos += [q for a in geo["arcos"] for q in puntos_arco(a)]
    puntos += [tuple(q) for r in geo["rellenos"] for q in r]
    puntos += [q for letra in geo["letras"] for q in puntos_ops(letra["trazos"])]
    return _caja(puntos)


def convertir_archivo(dxf: Path, salida: Path, archivo_fuente: Path) -> dict:
    """Lee el DXF, escribe el JSON (LF, UTF-8) y devuelve la geometría."""
    texto = Path(dxf).read_bytes().decode("utf-8", errors="replace")
    geo = convertir(texto, Path(archivo_fuente), Path(dxf).name)
    Path(salida).write_bytes(texto_json(geo).encode("utf-8"))
    return geo


def texto_json(geo: dict) -> str:
    """El JSON de la geometría, legible: una clave por renglón y, en las listas, un elemento por renglón."""
    partes = []
    for clave, valor in geo.items():
        if isinstance(valor, list) and valor and isinstance(valor[0], (list, dict)):
            filas = ",\n".join("  " + json.dumps(v, ensure_ascii=False) for v in valor)
            partes.append(f" {json.dumps(clave)}: [\n{filas}\n ]")
        else:
            partes.append(f" {json.dumps(clave)}: {json.dumps(valor, ensure_ascii=False)}")
    return "{\n" + ",\n".join(partes) + "\n}\n"
