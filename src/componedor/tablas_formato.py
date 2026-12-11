"""Cómo muestra Excel el valor de una celda: el número con su formato, como texto (tablas).

Se cubre lo que traen los cuadros de cantidades y coordenadas: «General», los formatos con
ceros, decimales y miles (`0.000`, `#,##0.00`), porcentaje, texto literal entre comillas, las
secciones positivo;negativo;cero, y las fechas habituales. Lo que no se reconoce se muestra como
«General» y se avisa (nunca en silencio).

El separador decimal y el de miles son los de este equipo (Excel usa los de Windows: aquí «,» y
«.»); vienen de componedor.json (sección «tablas»).
"""

import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal

GENERAL_MAX = 11  # Excel «General» muestra a lo sumo 11 caracteres
_NUMERO = re.compile(r"[#0?,.]*[0#?][#0?,]*(?:\.[0#?]*)?|\.[0#?]+")


def formatear(valor, codigo: str | None, decimal: str = ",", miles: str = ".") -> tuple[str, str | None]:
    """(texto como lo muestra Excel, aviso o None)."""
    if valor is None:
        return "", None
    if isinstance(valor, bool):
        return ("VERDADERO" if valor else "FALSO"), None
    if isinstance(valor, (dt.datetime, dt.date, dt.time)):
        return _fecha(valor, codigo or ""), None
    if isinstance(valor, str):
        return valor, None
    if not isinstance(valor, (int, float)):
        return str(valor), None
    codigo = (codigo or "General").strip()
    if codigo.lower() in ("general", "@", ""):
        return _general(valor, decimal), None
    seccion, negativo_explicito = _seccion(codigo, valor)
    texto = _con_formato(abs(valor) if negativo_explicito else valor, seccion, decimal, miles)
    if texto is None:
        return _general(valor, decimal), f"formato de número «{codigo}» no reconocido: se muestra como General"
    return texto, None


def _general(valor, decimal: str) -> str:
    if isinstance(valor, int) or float(valor).is_integer() and abs(valor) < 1e11:
        return str(int(valor))
    for precision in range(10, 0, -1):
        texto = f"{valor:.{precision}g}"
        if "e" in texto:
            m, e = texto.split("e")
            texto = f"{m}E{int(e):+03d}"
        if len(texto) <= GENERAL_MAX:
            break
    return texto.replace(".", decimal)


def _partes(codigo: str) -> list[str]:
    """Las secciones separadas por «;» (fuera de comillas)."""
    partes, actual, comillas = [], "", False
    for c in codigo:
        if c == '"':
            comillas = not comillas
        if c == ";" and not comillas:
            partes.append(actual)
            actual = ""
        else:
            actual += c
    partes.append(actual)
    return partes


def _seccion(codigo: str, valor) -> tuple[str, bool]:
    """La sección que corresponde al valor y si el signo lo pone ella (y no el número)."""
    partes = _partes(codigo)
    if valor < 0 and len(partes) >= 2:
        return partes[1], True
    if valor == 0 and len(partes) >= 3:
        return partes[2], False
    return partes[0], False


def _con_formato(valor, seccion: str, decimal: str, miles: str) -> str | None:
    # Fuera: colores y monedas entre corchetes, rellenos «*x»; «_x» deja un espacio.
    s = re.sub(r"\[[^\]]*\]", "", seccion)
    s = re.sub(r"\*.", "", s)
    s = re.sub(r"_.", " ", s)
    literales: list[str] = []

    def guardar(m):
        literales.append(m.group(1) if m.group(1) is not None else m.group(2))
        return f"\x00{len(literales) - 1}\x00"
    s = re.sub(r'"([^"]*)"|\\(.)', guardar, s)
    if re.search(r"[eE][+-]|\?/|/\?|[dmyhs]", s):
        return None  # científico, fracciones o fecha sobre un número: no se cubre
    porcentaje = "%" in s
    m = _NUMERO.search(s)
    if m is None:
        return None
    patron = m.group(0)
    entero, _, decimales = patron.partition(".")
    con_miles = "," in entero
    n_decimales = len(decimales.replace(",", ""))
    minimo_entero = entero.replace(",", "").count("0")
    x = Decimal(str(valor)) * (100 if porcentaje else 1)
    redondeado = x.quantize(Decimal(1).scaleb(-n_decimales), rounding=ROUND_HALF_UP)
    signo = "-" if redondeado < 0 else ""
    texto_abs = f"{abs(redondeado):.{n_decimales}f}"
    parte_entera, _, parte_dec = texto_abs.partition(".")
    parte_entera = parte_entera.lstrip("0") or ""
    parte_entera = parte_entera.rjust(minimo_entero, "0")
    if con_miles:
        grupos = []
        while len(parte_entera) > 3:
            grupos.insert(0, parte_entera[-3:])
            parte_entera = parte_entera[:-3]
        parte_entera = miles.join([parte_entera, *grupos]) if parte_entera else miles.join(grupos)
    # Los «#» decimales sobrantes no se muestran (los «0» sí).
    obligatorios = decimales.count("0")
    if n_decimales > obligatorios:
        sobra = parte_dec[obligatorios:].rstrip("0")
        parte_dec = parte_dec[:obligatorios] + sobra
    numero = signo + parte_entera + (decimal + parte_dec if parte_dec else "")
    if not parte_entera and not parte_dec:
        numero = "0"
    salida = s[:m.start()] + numero + s[m.end():]
    salida = re.sub(r"\x00(\d+)\x00", lambda k: literales[int(k.group(1))], salida)
    return salida


def _fecha(valor, codigo: str) -> str:
    if isinstance(valor, dt.time):
        return valor.strftime("%H:%M")
    c = re.sub(r"\[[^\]]*\]", "", codigo).lower()
    if not re.search(r"[dmy]", c):
        return valor.strftime("%d/%m/%Y")
    traducido = (c.replace("yyyy", "%Y").replace("aaaa", "%Y").replace("yy", "%y")
                 .replace("dd", "%d").replace("hh", "%H").replace("ss", "%S"))
    traducido = re.sub(r"(?<=%H:)mm", "%M", traducido).replace("mm", "%m")
    traducido = traducido.replace('"', "").replace("\\", "")
    try:
        return valor.strftime(traducido)
    except ValueError:
        return valor.strftime("%d/%m/%Y")
