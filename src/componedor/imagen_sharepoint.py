"""La imagen de localización que está en SharePoint (plano versión 13): su copia en la caché de este equipo.

En el plano, `hojas[n].rotulo.localizacion_imagen` es la misma referencia «sp:» de una tabla (plano_sharepoint.py):

    {"archivo": "sp:Proyecto/03_Localizacion/loc.png", "drive": "…", "item": "…", "quickxor": "…",
     "bytes": 1234, "modificado": "2026-12-10T08:15:00Z"}

Al leer el plano, plano_sharepoint.py la cambia por una `ImagenSp`: {"archivo": <ruta de su copia en la caché>},
con lo que localizacion.py necesita para componer SIN conexión: si la copia está, y si es la versión que guardó el
plano. Es una clase (no una clave más del plano) para que nadie la pueda escribir a mano en el JSON.

La copia se compara por el quickXor que dio Graph (o, sin él, por tamaño y fecha de SharePoint), nunca por la fecha
del archivo de la caché, que es la de la descarga.
"""

from pathlib import Path

from componedor.cache_sharepoint import CacheSharePoint


class ImagenSp(dict):
    """{"archivo": ruta en la caché} de una imagen «sp:»."""

    def __init__(self, valor: dict, nombre: str, copia: Path | None, otra_version: bool):
        super().__init__(valor)
        self.nombre = nombre  # el de SharePoint, para los mensajes
        self.copia = copia  # None: no está (entera) en este equipo
        self.otra_version = otra_version  # la copia no es la versión que guardó el plano


def imagenes_de_hoja(hoja) -> list[tuple[str, dict]]:
    """[(campo, valor)]: los campos del rótulo que guardan un archivo ({"archivo": …}); hoy, solo la imagen
    de localización (las notas guardan "archivos")."""
    rotulo = hoja.get("rotulo") if isinstance(hoja, dict) else None
    if not isinstance(rotulo, dict):
        return []
    return [(campo, v) for campo, v in rotulo.items() if isinstance(v, dict) and isinstance(v.get("archivo"), str)]


def es_otra_version(referencia: dict, entrada: dict | None) -> bool:
    """¿La copia de la caché (`entrada` del índice) es otra versión que la que guardó el plano?"""
    if not entrada:
        return False
    if referencia.get("quickxor") and entrada.get("quickxor"):
        return referencia["quickxor"] != entrada["quickxor"]
    return any(referencia.get(k) is not None and entrada.get(k) is not None and referencia[k] != entrada[k]
               for k in ("bytes", "modificado"))


def desde_cache(valor: dict, referencia: dict, nombre: str, cache: CacheSharePoint) -> ImagenSp:
    """`valor`: el del plano, ya con la ruta de la caché; `referencia`: como estaba escrito."""
    drive, item = referencia["drive"], referencia["item"]
    return ImagenSp(valor, nombre, cache.en_cache(drive, item), es_otra_version(referencia, cache.entrada(drive, item)))


def aviso_otra_version(nombre: str) -> str:
    return (f"«{nombre}» cambió en SharePoint: en este equipo hay otra versión, no la que guardó el plano; el PDF "
            f"salió con la de este equipo.")
