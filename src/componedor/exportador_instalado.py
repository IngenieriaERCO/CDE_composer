"""El Exportador Vectorial instalado en el MISMO Python que el Componedor (F4).

El Exportador es una dependencia fija del `.venv`, con la versión exacta de `pyproject.toml`: el extra `dev`
lo baja de GitHub en un commit fijo; el extra `zip` da el número que se pide, y el ZIP (F6) lo trae en `wheels/`
(lo instala `Instalar.bat`, sin internet).
El Componedor no importa su código: lo lanza como proceso hijo con su mismo Python, `[sys.executable, "-P", "-m", "cde_exporter.cli", ...]`, sin buscarlo en el PATH.
`-P` (Python 3.11 o más) deja la carpeta de trabajo fuera del buscador de módulos.

Nombres: paquete `cde-exportador-vectorial`, módulo `cde_exporter`, comando `cde-exporter`, repositorio
`IngenieriaERCO/CDE_extractor`.

Aquí solo se LEE: si el módulo está (`importlib.util.find_spec`, que no lo ejecuta), su versión
(`importlib.metadata`) y la versión fijada en `pyproject.toml`. Un `exportador.comando` en
componedor.local.json reemplaza todo esto (otro Exportador, p. ej. en desarrollo).
"""

import importlib.metadata
import importlib.util
import re
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

DISTRIBUCION = "cde-exportador-vectorial"
MODULO = "cde_exporter"
MODULO_CLI = "cde_exporter.cli"
PROYECTO = Path(__file__).resolve().parents[2]  # la carpeta del Componedor (src/componedor/ → ../..)


def comando_interno() -> tuple[str, ...]:
    """Cómo se lanza el Exportador del mismo Python (le sigue "worker" o "cad …")."""
    return (sys.executable, "-P", "-m", MODULO_CLI)


def es_interno(comando: Sequence[str] | None) -> bool:
    return bool(comando) and tuple(comando[1:]) == comando_interno()[1:]


def instalado() -> bool:
    try:
        return importlib.util.find_spec(MODULO) is not None
    except (ImportError, ValueError):
        return False


def version_instalada() -> str | None:
    try:
        return importlib.metadata.version(DISTRIBUCION)
    except importlib.metadata.PackageNotFoundError:
        return None


def version_fijada(pyproject: Path | None = None) -> str | None:
    """La X.Y.Z de `"cde-exportador-vectorial==X.Y.Z"` (hoy en el extra `zip`; el de `dev` es una dirección
    de git, sin número): del pyproject.toml del Componedor o, si no está (instalado sin la carpeta), de los
    requisitos instalados del Componedor, que incluyen los de los extras."""
    requisitos: list[str] = []
    ruta = pyproject or PROYECTO / "pyproject.toml"
    try:
        proyecto = tomllib.loads(ruta.read_text(encoding="utf-8"))["project"]
        requisitos = list(proyecto["dependencies"])
        for extra in proyecto.get("optional-dependencies", {}).values():
            requisitos += extra
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        try:
            requisitos = importlib.metadata.requires("componedor") or []
        except importlib.metadata.PackageNotFoundError:
            requisitos = []
    patron = re.compile(rf"^\s*{re.escape(DISTRIBUCION)}\s*==\s*([^\s;,]+)", re.IGNORECASE)
    for r in requisitos:
        m = patron.match(r)
        if m:
            return m.group(1)
    return None


def version_componedor() -> str | None:
    """La versión del Componedor: la de `pyproject.toml` de su carpeta (también en el ZIP, donde no se instala con
    pip: se usa desde `src/`); si no está, la del paquete instalado."""
    try:
        return tomllib.loads((PROYECTO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        try:
            return importlib.metadata.version("componedor")
        except importlib.metadata.PackageNotFoundError:
            return None


def orden_instalar(fijada: str | None = None) -> str:
    """Qué hacer para instalar el Exportador. Con Git (copia de desarrollo), la orden de PowerShell que lo baja de
    GitHub; en la carpeta del ZIP (F6), correr otra vez `Instalar.bat`, que lo instala de `wheels/` sin internet."""
    if (PROYECTO / ".git").exists():
        return '.\\.venv\\Scripts\\python.exe -m pip install -e ".[dev]" (vea vendor\\README.md)'
    return "doble clic en Instalar.bat (instala todo desde la carpeta wheels, sin internet; vea LEAME.md)"


def motivo_no_disponible() -> str | None:
    """None si el Exportador de este Python está y es la versión fijada; si no, qué falta y qué correr."""
    fijada = version_fijada()
    if not instalado():
        return (f"Falta el Exportador Vectorial ({DISTRIBUCION}{' ' + fijada if fijada else ''}) en el Python "
                f"del Componedor. En la carpeta del Componedor: {orden_instalar(fijada)}.")
    actual = version_instalada()
    if fijada and actual != fijada:
        return (f"El Exportador Vectorial instalado es la versión {actual or 'desconocida'} y el Componedor "
                f"necesita la {fijada}. Instale la {fijada}: {orden_instalar(fijada)}.")
    return None
