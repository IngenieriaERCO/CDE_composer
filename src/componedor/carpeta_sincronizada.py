"""¿Una carpeta de este equipo está sincronizada con OneDrive? (aviso de «Componer PDF ▸ Este equipo»).

OneDrive sincroniza su propia carpeta y también las bibliotecas de SharePoint que se agregaron con «Sincronizar»,
que quedan en otra carpeta del usuario. Las dos se saben sin abrir nada:

- las variables de entorno `OneDrive`, `OneDriveCommercial` y `OneDriveConsumer`;
- el registro de Windows, `HKCU/Software/SyncEngines/Providers/OneDrive/<id>`, valor `MountPoint`: una entrada por
  carpeta sincronizada, también las bibliotecas de SharePoint.

Solo se lee. Si algo no se puede leer, no se avisa: es una ayuda, no un permiso.
"""

import os
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover - fuera de Windows no hay registro
    winreg = None

VARIABLES = ("OneDrive", "OneDriveCommercial", "OneDriveConsumer")
CLAVE = r"Software\SyncEngines\Providers\OneDrive"


def _del_registro() -> list[str]:
    if winreg is None:
        return []
    puntos = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE) as clave:
            for i in range(winreg.QueryInfoKey(clave)[0]):
                try:
                    with winreg.OpenKey(clave, winreg.EnumKey(clave, i)) as sub:
                        puntos.append(winreg.QueryValueEx(sub, "MountPoint")[0])
                except OSError:
                    continue  # una entrada sin MountPoint
    except OSError:
        return puntos  # OneDrive nunca se usó en este equipo
    return puntos


def raices() -> list[Path]:
    """Las carpetas que OneDrive sincroniza en este equipo."""
    textos = [os.environ.get(v) for v in VARIABLES] + _del_registro()
    return [Path(t) for t in textos if isinstance(t, str) and t.strip()]


def sincronizada(carpeta: Path | str) -> bool:
    """¿`carpeta` es una de las sincronizadas, o está dentro de una?"""
    try:
        buscada = Path(os.path.normcase(Path(carpeta).resolve()))
        return any(buscada.is_relative_to(os.path.normcase(r.resolve())) for r in raices())
    except (OSError, ValueError):
        return False
