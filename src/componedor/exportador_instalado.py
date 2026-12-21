"""El Exportador Vectorial instalado en el MISMO Python que el Componedor (F4).

El Exportador es una dependencia fija del `.venv`, con la versión exacta de `pyproject.toml`: el extra `dev`
lo baja de GitHub en un commit fijo; el extra `zip` usa el wheel de `vendor/` (fuera de git).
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
PREFIJO_WHEEL = "cde_exportador_vectorial-"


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
    try:
        return tomllib.loads((PROYECTO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        try:
            return importlib.metadata.version("componedor")
        except importlib.metadata.PackageNotFoundError:
            return None


def wheel_de_vendor(fijada: str | None = None, carpeta: Path | None = None) -> str:
    """El nombre del wheel para la orden de instalar, sin marcadores que reemplazar: el de la versión
    fijada (esté o no en `vendor/`: uno de otra versión no sirve); si no se sabe la versión, el único que haya."""
    carpeta = carpeta or PROYECTO / "vendor"
    try:
        hay = sorted(r.name for r in carpeta.glob(f"{PREFIJO_WHEEL}*.whl") if r.is_file())
    except OSError:
        hay = []
    if not fijada and len(hay) == 1:
        return hay[0]
    deseado = f"{PREFIJO_WHEEL}{fijada or '<versión>'}-py3-none-any.whl"
    return next((n for n in hay if fijada and n.startswith(f"{PREFIJO_WHEEL}{fijada}-")), deseado)


def orden_instalar(fijada: str | None = None) -> str:
    """Lo que hay que correr en la carpeta del Componedor (PowerShell) para instalar el Exportador. Con Git
    (copia de desarrollo) una sola orden, que lo baja de GitHub; en la carpeta del ZIP, el wheel de `vendor/`."""
    if (PROYECTO / ".git").exists():
        return '.\\.venv\\Scripts\\python.exe -m pip install -e ".[dev]"'
    return (f'.\\.venv\\Scripts\\python.exe -m pip install --no-index --no-deps .\\vendor\\{wheel_de_vendor(fijada)}; '
            f'.\\.venv\\Scripts\\python.exe -m pip install -e ".[zip]"')


def motivo_no_disponible() -> str | None:
    """None si el Exportador de este Python está y es la versión fijada; si no, qué falta y qué correr."""
    fijada = version_fijada()
    if not instalado():
        return (f"Falta el Exportador Vectorial ({DISTRIBUCION}{' ' + fijada if fijada else ''}) en el Python "
                f"del Componedor. Corra en la carpeta del Componedor: {orden_instalar(fijada)} (vea vendor\\README.md).")
    actual = version_instalada()
    if fijada and actual != fijada:
        return (f"El Exportador Vectorial instalado es la versión {actual or 'desconocida'} y el Componedor "
                f"necesita la {fijada}. Instale la {fijada}: {orden_instalar(fijada)} (vea vendor\\README.md).")
    return None
