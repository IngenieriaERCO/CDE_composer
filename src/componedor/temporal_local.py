"""Lo temporal de «Componer PDF» en una carpeta LOCAL del equipo, y la entrega segura del PDF.

La carpeta de resultados puede estar sincronizada con SharePoint/OneDrive: ahí no debe aparecer nada
a medio hacer. Por eso cada composición del editor trabaja en
`%LOCALAPPDATA%/Componedor/temporal/componer-<id>-<aleatorio>/` y solo el PDF terminado pasa a
resultados (o a la carpeta que se eligió), con `publicar`:

- En el mismo disco, `renombrar.reemplazar` (reintenta un «Acceso denegado» momentáneo) sin pisar: Windows renombra el
  archivo entero de una vez (el nombre final aparece con el PDF completo, o no aparece).
- En otro disco (o una unidad de red), el renombre no puede: se copia a un nombre parcial en la
  misma carpeta de destino (`.<nombre>.pdf.parcial`), se fuerza al disco (`fsync`), se comprueba
  el tamaño y solo entonces se renombra al nombre final (un renombre en la misma carpeta, otra vez
  de una sola vez). Si algo falla a mitad, el parcial se borra y el PDF local se conserva.

Si `final` ya existe sale FileExistsError y no se toca (ni aunque haya aparecido un instante antes).

Así el nombre final nunca es un PDF incompleto, ni para el usuario ni para la sincronización.
"""

import errno
import os
import shutil
import time
from pathlib import Path

from componedor.renombrar import reemplazar

PREFIJO = "componer-"
VIEJO_S = 24 * 3600  # un resto más viejo que esto ya no es de ninguna composición en curso
_BLOQUE = 1024 * 1024


def carpeta_temporal() -> Path:
    """`%LOCALAPPDATA%/Componedor/temporal` (la misma base que la sesión de Graph y los candados);
    sin LOCALAPPDATA, en la carpeta del usuario."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Componedor" / "temporal"


def _otro_disco(e: OSError) -> bool:
    # Windows: ERROR_NOT_SAME_DEVICE (17); el resto: EXDEV.
    return getattr(e, "winerror", None) == 17 or e.errno == errno.EXDEV


def publicar(origen: Path, final: Path) -> None:
    """Mueve el PDF terminado `origen` a `final`, sin que `final` exista nunca a medias.
    Un error (p. ej. el PDF abierto en Acrobat) sale como OSError y `origen` se queda donde está."""
    try:
        reemplazar(origen, final, pisar=False)
        return
    except OSError as e:
        if not _otro_disco(e):
            raise
    parcial = final.with_name(f".{final.name}.parcial")
    try:
        with open(origen, "rb") as a, open(parcial, "wb") as b:
            shutil.copyfileobj(a, b, _BLOQUE)
            b.flush()
            os.fsync(b.fileno())
        tam, esperado = parcial.stat().st_size, origen.stat().st_size
        if tam != esperado:
            raise OSError(errno.EIO, f"la copia quedó incompleta ({tam} de {esperado} bytes)")
        reemplazar(parcial, final, pisar=False)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    origen.unlink(missing_ok=True)


def limpiar_viejos(carpeta: Path, ahora: float | None = None) -> None:
    """Borra las carpetas `componer-*` que dejó un servidor que se cerró de golpe (solo las de más
    de un día: una composición de otro editor abierto ahora mismo no se toca)."""
    if not carpeta.is_dir():
        return
    ahora = time.time() if ahora is None else ahora
    for resto in carpeta.glob(f"{PREFIJO}*"):
        try:
            if resto.is_dir() and ahora - resto.stat().st_mtime > VIEJO_S:
                shutil.rmtree(resto, ignore_errors=True)
        except OSError:
            pass
