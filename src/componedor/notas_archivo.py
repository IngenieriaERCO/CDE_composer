"""Leer un .txt de notas de cualquier carpeta o de SharePoint para COPIARLAS en el plano (v0.0.2, lote A).

Es más tolerante con la codificación que el catálogo y `notas.archivos` (notas.py: solo UTF-8), porque sus notas pasan
al plano como texto y el archivo no se vuelve a leer:

- UTF-8, con o sin BOM; UTF-16 con BOM (el «Unicode» del Bloc de notas viejo).
- Si no es UTF-8, ANSI (Windows-1252), con aviso: hay que revisar las tildes.
- Se rechaza lo que no es texto: bytes nulos, caracteres de control o bytes que Windows-1252 no tiene. Se mira después
  de reconocer el UTF-16 por su BOM, que sí lleva bytes nulos.
- Máximo 1 MB, sin leer el archivo.

Las líneas se entienden igual que en `notas\\`: una nota por línea, «- » es viñeta, «#» es comentario y el número
propio se quita (`notas.notas_de_contenido`).
"""

import codecs
import unicodedata
from pathlib import Path

from componedor.notas import notas_de_contenido

EXTENSION = ".txt"
MAXIMO_BYTES = 1024 * 1024
_PERMITIDOS = "\t\n\r\f"


def demasiado_grande(nombre: str, tamano: int) -> str:
    mb = f"{tamano / (1024 * 1024):.1f}".replace(".", ",")
    return f"«{nombre}» pesa {mb} MB: el máximo para un archivo de notas es 1 MB."


def _es_texto(texto: str) -> bool:
    return not any(unicodedata.category(c) == "Cc" and c not in _PERMITIDOS for c in texto)


def decodificar(nombre: str, datos: bytes) -> tuple[str, str | None]:
    """(texto, aviso o None). ValueError si no es texto."""
    no_es_texto = f"«{nombre}» no es un archivo de texto. Guárdelo como «UTF-8» en el Bloc de notas."
    aviso = None
    try:
        if datos.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            texto = datos.decode("utf-16")
        else:
            try:
                texto = datos.decode("utf-8-sig")
            except UnicodeDecodeError:
                texto = datos.decode("cp1252")
                aviso = (f"«{nombre}» no está en UTF-8: se leyó como ANSI (Windows-1252). Revise las tildes y la ñ "
                         f"antes de agregar las notas.")
    except UnicodeDecodeError:
        raise ValueError(no_es_texto) from None
    if not _es_texto(texto):
        raise ValueError(no_es_texto)
    return texto, aviso


def leer(ruta: Path, nombre: str | None = None) -> dict:
    """{"nombre", "notas": [{"texto", "vinetas"}], "avisos"} de un .txt. ValueError si no sirve. Nunca da la ruta."""
    ruta = Path(ruta)
    nombre = nombre or ruta.name
    if not nombre.lower().endswith(EXTENSION):
        raise ValueError(f"«{nombre}» no es un archivo .txt.")
    try:
        tamano = ruta.stat().st_size
        if tamano > MAXIMO_BYTES:
            raise ValueError(demasiado_grande(nombre, tamano))
        datos = ruta.read_bytes()
    except OSError as e:
        raise ValueError(f"No se pudo leer «{nombre}»: {e.strerror or 'error de lectura'}.") from None
    texto, aviso = decodificar(nombre, datos)
    notas, avisos, problemas = notas_de_contenido(texto, nombre, nombre, "Notas")
    if not notas:
        raise ValueError(problemas[0])
    return {"nombre": nombre, "notas": [{"texto": n.texto, "vinetas": list(n.vinetas)} for n in notas],
            "avisos": ([aviso] if aviso else []) + problemas + avisos}
