"""Lo que se baja de SharePoint, en una carpeta LOCAL del equipo (no sincronizada).

«Abrir ▸ SharePoint» bajaba los bloques y las tablas a `<carpeta>/sharepoint/`; si esa carpeta es de
OneDrive, OneDrive subía la copia a SharePoint y quedaban DXF y Excel duplicados en la carpeta oficial.
Ahora:

- Lo bajado va a `%LOCALAPPDATA%/Componedor/sharepoint/bloques/` o `.../tablas/` (la misma base que la
  sesión de Graph, los candados y lo temporal de «Componer PDF»). Nunca a la carpeta de bloques, a la de
  tablas ni a la del proyecto.
- Si el archivo ya está en la carpeta sincronizada (mismo nombre y tamaño, UNA sola coincidencia), se usa
  ese y no se baja nada (`coincidencias`).
- El plano no guarda la ruta local (llevaría al usuario de Windows): guarda SOLO el nombre (`"P.dxf"`) y
  el SHA-256. Al reabrir, un `archivo` sin carpeta (`solo_nombre`) se busca: primero junto al editor (el
  flujo viejo, intacto), luego por nombre y SHA-256 en la carpeta de bloques o de tablas y por último en
  la carpeta local (`buscar`). Si no está, el aviso de `no_esta`.

La subcarpeta vieja `<carpeta>/sharepoint/` no se toca: los planos que la nombran abren igual.
"""

import hashlib
import os
from collections.abc import Callable, Iterable
from pathlib import Path

SUBCARPETA_VIEJA = "sharepoint"  # la de antes, dentro de la carpeta de bloques o de tablas (sharepoint_editor)
CARPETAS = {"bloque": "bloques", "tabla": "tablas"}


def carpeta_base() -> Path:
    """`%LOCALAPPDATA%/Componedor/sharepoint`; sin LOCALAPPDATA, en la carpeta del usuario."""
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "Componedor" / "sharepoint"


def carpeta_local(tipo: str) -> Path:
    """Donde va lo bajado de ese tipo ("bloque" o "tabla"). No se crea aquí."""
    return carpeta_base() / CARPETAS[tipo]


def solo_nombre(archivo) -> bool:
    """¿El `archivo` del plano es solo un nombre (sin carpeta)? Así se guarda lo de la carpeta local."""
    return (isinstance(archivo, str) and bool(archivo.strip()) and "/" not in archivo and "\\" not in archivo
            and ":" not in archivo)


def dentro(ruta: Path, carpeta: Path | None) -> bool:
    if carpeta is None:
        return False
    try:
        return Path(ruta).resolve().is_relative_to(Path(carpeta).resolve())
    except (OSError, ValueError):
        return False


def para_plano(ruta: Path, carpeta_editor: Path, tipo: str) -> str:
    """Cómo escribe el plano la ruta de un archivo: solo el nombre si está en la carpeta local de
    SharePoint; si no, relativa a la carpeta del editor, con «/» (absoluta si está en otro disco)."""
    if dentro(ruta, carpeta_local(tipo)):
        return Path(ruta).name
    try:
        return os.path.relpath(ruta, carpeta_editor).replace(os.sep, "/")
    except ValueError:  # otro disco (Windows)
        return str(ruta)


def no_esta(nombre: str, que: str = "ábralo", punto: bool = True) -> str:
    """El aviso de un archivo guardado solo con su nombre que no está en este equipo. `punto=False` para
    un `motivo` al que quien lo muestra le agrega el punto (revisar_dxf, editor_revisar_dxf.js), o dentro
    de un paréntesis: si no, sale «…SharePoint»)..»."""
    return f"«{nombre}» no está en este equipo: {que} de nuevo desde SharePoint («Abrir ▸ SharePoint»)" + \
        ("." if punto else "")


def _sha256(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _con_nombre(carpeta: Path | None, nombre: str) -> list[Path]:
    if carpeta is None or not Path(carpeta).is_dir():
        return []
    buscado = nombre.lower()
    return [r for r in sorted(Path(carpeta).rglob("*"), key=lambda p: str(p).lower())
            if r.name.lower() == buscado and r.is_file()]


def buscar(nombre: str, carpetas: Iterable[Path | None], sha256: str | None = None,
           huella: Callable[[Path], str] = _sha256) -> Path | None:
    """El archivo `nombre` en `carpetas` (con subcarpetas). Con `sha256`, el primero que tiene ese
    contenido, en el orden de `carpetas`. Si ninguno lo tiene (cambió: quien lo usa lo avisa), el del mismo
    nombre empezando por la ÚLTIMA carpeta, la local: de ahí salen los planos que guardan solo el nombre.
    Sin ninguno, None."""
    por_carpeta = [_con_nombre(c, nombre) for c in carpetas]
    if sha256:
        for r in (r for lista in por_carpeta for r in lista):
            try:
                if huella(r) == sha256:
                    return r
            except OSError:
                continue
    for lista in reversed(por_carpeta):
        if lista:
            return lista[0]
    return None


def coincidencias(carpeta: Path | None, nombre: str, tamano) -> list[Path]:
    """Los archivos de la carpeta sincronizada con ese nombre y ese tamaño (el que da SharePoint). El
    tamaño lo da Windows sin abrir el archivo: no se descarga nada que OneDrive tenga solo en la nube.

    La subcarpeta vieja `<carpeta>/sharepoint/` NO cuenta como coincidencia: lo que hay ahí no es otro
    archivo del mismo nombre, es la copia que bajaron versiones anteriores de este mismo archivo de
    SharePoint. Si contara, todo bloque con copia vieja daría dos coincidencias y se bajaría siempre otra
    vez, aunque el original sincronizado esté ahí. Los homónimos de otras subcarpetas sí cuentan: con
    dos o más, se descarga (no se adivina cuál es)."""
    if not isinstance(tamano, int) or isinstance(tamano, bool):
        return []
    vieja = Path(carpeta) / SUBCARPETA_VIEJA if carpeta else None
    salida = []
    for r in _con_nombre(carpeta, nombre):
        if vieja is not None and dentro(r, vieja):
            continue
        try:
            if r.stat().st_size == tamano:
                salida.append(r)
        except OSError:
            continue
    return salida
