"""«Guardar ▸ SharePoint» sin conexión (F5, R2a): el plano queda en la carpeta del editor, y el editor avisa.

No hay cola: el usuario vuelve a usar «Guardar ▸ SharePoint» cuando haya conexión. El archivo se llama como el que
se iba a subir; si ya hay uno IGUAL, se usa ese; si hay uno distinto, se guarda como «nombre (2).json» (nunca se
pisa un archivo del usuario). Se escribe primero a un temporal en la misma carpeta y luego se cambia de nombre.
El editor solo manda el nombre (sin carpetas) y el texto.
"""

import os
from pathlib import Path

from componedor.sharepoint_editor import (
    EXTENSIONES,
    ErrorSharePoint,
    colocar_sin_pisar,
    nombre_seguro,
)

TAMANO_MAXIMO = 20 * 1024 * 1024


def guardar_en_carpeta(carpeta: Path, nombre, texto) -> dict:
    """{"archivo": nombre con que quedó}. ErrorSharePoint 400 si el nombre o el texto no sirven."""
    nombre = nombre_seguro(nombre, EXTENSIONES["plano"])
    if not isinstance(texto, str) or not texto:
        raise ErrorSharePoint(400, "No hay plano para guardar.")
    datos = texto.encode("utf-8")
    if len(datos) > TAMANO_MAXIMO:
        raise ErrorSharePoint(413, "El plano es demasiado grande (más de 20 MB).")
    carpeta = Path(carpeta)
    temporal = carpeta / f".{nombre}.{os.getpid()}.guardando"
    try:
        temporal.write_bytes(datos)
        ruta = colocar_sin_pisar(temporal, carpeta / nombre)
    finally:
        temporal.unlink(missing_ok=True)
    return {"archivo": ruta.name}
