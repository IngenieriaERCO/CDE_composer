"""La matrícula de cada persona del rótulo (Fase 14): `firmas/<persona>/matricula.txt`.

Una sola línea en UTF-8. Es un dato personal: vive en firmas/ (fuera de git), solo la lee el
servidor del editor cuando se elige a la persona, y nunca va en editor.html.

El editor manda el NOMBRE de la persona, nunca una ruta: se busca entre las carpetas que hay.
"""

import unicodedata
from pathlib import Path

from componedor.firmas import NOMBRE_VALIDO

ARCHIVO = "matricula.txt"
MAX_LETRAS = 60
MAX_BYTES = 1000


def leer_matricula(carpeta: Path | str, persona) -> tuple[str | None, str | None]:
    """(matrícula, problema). Sin archivo, (None, None); si no se puede usar, (None, por qué)."""
    if not isinstance(persona, str) or not NOMBRE_VALIDO.match(persona):
        return None, "El nombre de la persona no es válido."
    carpeta = Path(carpeta)
    nombre = unicodedata.normalize("NFC", persona)
    # Entre las carpetas que hay (nunca una ruta armada con lo que mandó el editor).
    hallada = next((d for d in (carpeta.iterdir() if carpeta.is_dir() else ())
                    if d.is_dir() and unicodedata.normalize("NFC", d.name) == nombre), None)
    if hallada is None:
        return None, f"No hay una carpeta «{persona}» en firmas."
    ruta = hallada / ARCHIVO
    if not ruta.is_file():
        return None, None
    donde = f"firmas/{nombre}/{ARCHIVO}"
    try:
        with ruta.open("rb") as f:
            datos = f.read(MAX_BYTES + 1)
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, f"{donde} no está en UTF-8: guárdelo otra vez con esa codificación."
    except OSError as e:
        return None, f"No se puede leer {donde}: {e.strerror}."
    renglones = [" ".join(r.split()) for r in texto.splitlines() if r.strip()]
    if not renglones:
        return None, f"{donde} está vacío."
    if len(renglones) > 1 or len(datos) > MAX_BYTES:
        return None, f"{donde} debe tener la matrícula en una sola línea."
    if len(renglones[0]) > MAX_LETRAS or not renglones[0].isprintable():
        return None, f"{donde} no parece una matrícula (es muy larga o tiene letras raras)."
    return renglones[0], None
