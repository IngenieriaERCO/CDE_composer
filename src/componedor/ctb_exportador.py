"""La tabla de impresión (CTB) por defecto: la oficial de ERCO, `CTB_ERCO_V2.ctb`, que viene con
el Exportador dentro de su paquete (`cde_exporter/cad/ctb/`).

El Componedor no importa código del Exportador: encuentra esa carpeta leyendo su instalación a
partir de su comando (`cde-exporter.exe` está en `<python>/Scripts/`; el paquete, en
`<python>/Lib/site-packages/cde_exporter/`, o, si se instaló con `pip install -e`, en la carpeta
`src` que dice su archivo `__editable__…pth`). Sirve igual para un `.venv` que para el Python del
sistema. `exportador.carpeta_ctb` en componedor.json (o en componedor.local.json) manda sobre esto.
"""

import shutil
from collections.abc import Sequence
from pathlib import Path

CTB_POR_DEFECTO = "CTB_ERCO_V2.ctb"
PAQUETE = "cde_exporter"
SUBCARPETA = ("cad", "ctb")


def programa_del_exportador(comando: Sequence[str] | None) -> Path | None:
    """El ejecutable del Exportador (PATH o ruta), o None si no se encuentra."""
    if not comando:
        return None
    programa = comando[0]
    hallado = shutil.which(programa)
    if hallado is None and Path(programa).is_file():
        hallado = programa
    return Path(hallado).resolve() if hallado else None


def _fuentes_editables(site: Path) -> list[Path]:
    """Las carpetas `src` de los paquetes instalados con `pip install -e` (archivos .pth)."""
    carpetas = []
    try:
        pth = sorted(site.glob("__editable__*.pth"))
    except OSError:
        return []
    for archivo in pth:
        try:
            lineas = archivo.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            continue
        for linea in lineas:
            linea = linea.strip()
            if linea and not linea.startswith(("#", "import ")):
                carpetas.append(Path(linea))
    return carpetas


def carpeta_ctb_del_exportador(comando: Sequence[str] | None) -> Path | None:
    """La carpeta `cde_exporter/cad/ctb` del Exportador instalado, o None si no se encuentra."""
    programa = programa_del_exportador(comando)
    if programa is None:
        return None
    raiz = programa.parent.parent  # <python> (el de un .venv o el del sistema)
    site = raiz / "Lib" / "site-packages"
    candidatas = [site / PAQUETE / Path(*SUBCARPETA)]
    candidatas += [src / PAQUETE / Path(*SUBCARPETA) for src in _fuentes_editables(site)]
    # Instalado con -e sin .pth legible: la carpeta del repositorio, junto a su .venv.
    candidatas.append(raiz.parent / "src" / PAQUETE / Path(*SUBCARPETA))
    return next((c for c in candidatas if c.is_dir()), None)


def mensaje_falta_ctb(nombre: str, carpeta: Path | None) -> str:
    """Qué archivo falta y dónde ponerlo (en el estilo del Exportador)."""
    if carpeta is None:
        donde = ("No se encontró la carpeta de tablas del Exportador (cde_exporter/cad/ctb): "
                 "revise que el Exportador esté instalado (exportador.comando).")
    else:
        donde = f"Debe estar en «{carpeta}»."
    return (f"Falta la tabla de impresión «{nombre}». {donde} Viene con el Exportador: actualícelo "
            f"(git pull en su carpeta, rama dev) o póngala ahí. Si la tiene en otra carpeta, indíquela "
            f"en componedor.local.json (exportador.carpeta_ctb). Para exportar sin tabla de "
            f"impresión, ponga \"estilo_impresion\": null en componedor.local.json.")


def falta_ctb(carpeta: Path | None, nombre: str | None) -> str | None:
    """El mensaje de `mensaje_falta_ctb` si la tabla elegida (`nombre`) no está en `carpeta`;
    None si está o si no se pide tabla (`nombre` None: «sin CTB»)."""
    if nombre is None:
        return None
    if carpeta is not None and carpeta.is_dir() and any(
            p.name.lower() == nombre.lower() and p.is_file() for p in carpeta.iterdir()):
        return None
    return mensaje_falta_ctb(nombre, carpeta)
