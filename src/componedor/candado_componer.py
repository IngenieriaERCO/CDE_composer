"""Una composición a la vez en la carpeta de resultados: la comparten `componer --config`
(`Componer.bat`) y el botón «Componer PDF» del editor (componer_editor.py).

El candado es un bloqueo del sistema operativo (`msvcrt.locking` en Windows, `fcntl.flock` en el
resto) sobre un archivo LOCAL de este equipo, no en la carpeta de resultados: esa carpeta puede
estar sincronizada con SharePoint/OneDrive, y ahí un bloqueo no sirve (cada equipo tiene su copia)
y el archivo se subiría a la nube. El archivo es
`%LOCALAPPDATA%/Componedor/candados/componiendo-<huella>.lock`, con la huella (SHA-256, 16
caracteres) de la ruta completa de la carpeta de resultados: los dos programas, que leen esa ruta
de `componedor.json`, dan con el mismo archivo; otra carpeta de resultados, otro candado. Si el
proceso que lo tiene se cierra o se cae, el sistema lo suelta solo: nunca queda un candado
«pegado» que haya que borrar a mano. El archivo se queda (vacío).

Uso:

    candado = CandadoComponer(resultados)
    if not candado.tomar():
        print(candado.mensaje_ocupado())
    try:
        ...
    finally:
        candado.soltar()
"""

import hashlib
import os
from pathlib import Path

PREFIJO = "componiendo-"
MENSAJE_OCUPADO = ("Ya se está componiendo un PDF en «{carpeta}» (con Componer.bat o desde el editor). "
                   "Espere a que termine y vuelva a intentarlo.")

if os.name == "nt":
    import msvcrt

    def _bloquear(f) -> bool:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _desbloquear(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:  # pragma: no cover - el proyecto corre en Windows; esto es por si se prueba en otro sistema
    import fcntl

    def _bloquear(f) -> bool:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def _desbloquear(f) -> None:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def carpeta_local() -> Path:
    """Donde van los candados: `%LOCALAPPDATA%/Componedor/candados` (la carpeta de este
    equipo que usa también la sesión de Graph); sin LOCALAPPDATA, en la carpeta del usuario."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Componedor" / "candados"


def ruta_candado(resultados: Path | str) -> Path:
    """El archivo del candado de esa carpeta de resultados (no la crea)."""
    completa = os.path.normcase(str(Path(resultados).resolve()))
    huella = hashlib.sha256(completa.encode("utf-8")).hexdigest()[:16]
    return carpeta_local() / f"{PREFIJO}{huella}.lock"


class CandadoComponer:
    def __init__(self, resultados: Path | str):
        self.carpeta = Path(resultados)
        self.ruta = ruta_candado(self.carpeta)
        self._archivo = None

    @property
    def tomado(self) -> bool:
        return self._archivo is not None

    def tomar(self) -> bool:
        """True si lo tomó (o ya lo tenía); False si otro lo tiene. No espera."""
        if self._archivo is not None:
            return True
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.ruta, "a+b")  # noqa: SIM115 - queda abierto mientras se compone
        if not _bloquear(f):
            f.close()
            return False
        self._archivo = f
        return True

    def soltar(self) -> None:
        f, self._archivo = self._archivo, None
        if f is None:
            return
        try:
            _desbloquear(f)
        except OSError:
            pass
        f.close()

    def ocupado(self) -> bool:
        """¿Lo tiene otro? (lo toma y lo suelta enseguida; si ya es nuestro, False)."""
        if self._archivo is not None:
            return False
        if self.tomar():
            self.soltar()
            return False
        return True

    def mensaje_ocupado(self) -> str:
        return MENSAJE_OCUPADO.format(carpeta=self.carpeta)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.soltar()
