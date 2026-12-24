"""Copia del plano de antes, la primera vez que se guarda como versión 12 (F5, R1b-5), 13 o 14.

Un plano de la versión 11 o anterior que se guarda con archivos de SharePoint pasa a la versión 12, que un
Componedor viejo no abre. Antes, el servidor deja una copia del texto ORIGINAL (el que se abrió) en
`%LOCALAPPDATA%/Componedor/copias/<plano>.antes_v12.<AAAAMMDD-HHMMSS>.bak`, sin preguntar, y el editor lo dice
en una línea. Lo mismo al pasar a la versión 13 (imagen de localización de SharePoint): `.antes_v13.`, también si el
plano era de la 12; y a la 14 (una tabla debajo de un detalle): `.antes_v14.`. Se conservan las últimas `MAXIMO` copias de cada plano: las más viejas se borran (son copias
propias de esta carpeta, nunca archivos del usuario).

El nombre del plano se limpia (sin carpetas ni caracteres que Windows no admite): el editor nunca manda rutas.
"""

import os
import re
import time
from pathlib import Path

MAXIMO = 5
TAMANO_MAXIMO = 20 * 1024 * 1024
VERSIONES = (12, 13, 14)  # las que un Componedor de antes no abre
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class CopiaInvalida(ValueError):
    pass


def carpeta_copias() -> Path:
    """`%LOCALAPPDATA%/Componedor/copias`; sin LOCALAPPDATA, en la carpeta del usuario."""
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "Componedor" / "copias"


def base_del_nombre(nombre) -> str:
    """«Obra.json» → «Obra»; sin carpetas ni caracteres prohibidos. CopiaInvalida si no queda nada."""
    if not isinstance(nombre, str):
        raise CopiaInvalida("Falta el nombre del plano.")
    nombre = re.split(r"[\\/]", nombre.strip())[-1]
    if nombre.lower().endswith(".json"):
        nombre = nombre[:-5]
    limpio = _PROHIBIDOS.sub("_", nombre).strip(" .")[:120]
    if not limpio:
        raise CopiaInvalida("El nombre del plano no sirve para la copia.")
    return limpio


def guardar_copia(nombre, texto, carpeta: Path | None = None, ahora: float | None = None,
                  version: int = 12) -> dict:
    """Escribe la copia y deja solo las últimas MAXIMO de ese plano (de esa versión). {"archivo": nombre de la copia}."""
    if not isinstance(texto, str) or not texto.strip():
        raise CopiaInvalida("Falta el texto del plano de antes.")
    if len(texto.encode("utf-8")) > TAMANO_MAXIMO:
        raise CopiaInvalida("El plano es demasiado grande para la copia (más de 20 MB).")
    if isinstance(version, bool) or version not in VERSIONES:
        raise CopiaInvalida("La versión a la que pasa el plano debe ser 12, 13 o 14.")
    base = f"{base_del_nombre(nombre)}.antes_v{version}."
    carpeta = Path(carpeta) if carpeta is not None else carpeta_copias()
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = time.strftime("%Y%m%d-%H%M%S", time.localtime(ahora if ahora is not None else time.time()))
    destino = carpeta / f"{base}{marca}.bak"
    n = 2
    while destino.exists():  # dos en el mismo segundo
        destino = carpeta / f"{base}{marca}_{n}.bak"
        n += 1
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(texto, encoding="utf-8", newline="")
    os.replace(temporal, destino)
    _podar(carpeta, base)
    return {"archivo": destino.name}


def _podar(carpeta: Path, base: str) -> None:
    prefijo = base.lower()
    copias = sorted((r for r in carpeta.iterdir() if r.is_file() and r.name.lower().startswith(prefijo)
                     and r.suffix == ".bak"), key=lambda r: (r.stat().st_mtime_ns, r.name))
    for vieja in copias[:-MAXIMO]:
        vieja.unlink(missing_ok=True)
