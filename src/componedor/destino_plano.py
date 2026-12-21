"""Adónde y con qué nombre se guarda un plano en SharePoint (F5, R2a). Sin red: solo cuentas sobre textos.

- `prefijo_proyecto`: la carpeta del proyecto, deducida de las rutas «sp:» de los bloques y tablas del plano:
  lo que va antes de la carpeta de datos (por defecto `01_Project_Data`, cambiable en componedor.json). Todas
  las que la tienen deben estar en la misma biblioteca y el mismo proyecto; si no, no se deduce nada. Las que
  no la tienen no cuentan. La carpeta de entregables (por defecto `02_Entregables`) es su hermana.
- `siguiente_libre`: «Guardar como copia» propone `<nombre>_v2.json`, `_v3`… el primero que no está en la
  carpeta (si el nombre ya termina en `_vN`, sigue desde N + 1). El usuario lo puede cambiar. Con el PDF (R2b), el
  primero en que no están ni el .json ni el .pdf: los dos se guardan con el mismo nombre nuevo. Un PDF solo
  («Componer PDF ▸ SharePoint»): `<nombre>_v2.pdf`.
"""

import re

_VERSION = re.compile(r"^(?P<base>.*)_v(?P<n>\d+)$", re.IGNORECASE)


def prefijo_proyecto(referencias, carpeta_datos: str) -> tuple[str, str] | None:
    """(biblioteca, ruta del proyecto desde la raíz de la biblioteca; "" = la raíz) o None.
    `referencias`: [{"drive": …, "archivo": "sp:<ruta>"}]."""
    buscada = str(carpeta_datos or "").strip().casefold()
    if not buscada:
        return None
    encontrados = set()
    for r in referencias or []:
        if not isinstance(r, dict):
            continue
        drive, archivo = r.get("drive"), r.get("archivo")
        if not isinstance(drive, str) or not drive or not isinstance(archivo, str) or not archivo.startswith("sp:"):
            continue
        partes = [p for p in archivo[3:].split("/") if p]
        indices = [i for i, p in enumerate(partes[:-1]) if p.casefold() == buscada]  # el último es el archivo
        if indices:
            encontrados.add((drive, "/".join(partes[:indices[0]])))
    return encontrados.pop() if len(encontrados) == 1 else None


def ruta_entregables(prefijo: str, carpeta_entregables: str) -> str:
    """La ruta de la carpeta de entregables, hermana de la de datos."""
    return f"{prefijo}/{carpeta_entregables}" if prefijo else carpeta_entregables


def siguiente_libre(nombre: str, existentes, con_pdf: bool = False) -> str:
    """`<base>_vN.json` que no está en `existentes` (sin distinguir mayúsculas), con N desde 2 (o desde el N del
    nombre + 1). `con_pdf`: tampoco debe estar `<base>_vN.pdf`. Si `nombre` es un .pdf, `<base>_vN.pdf`."""
    fin = ".pdf" if nombre.lower().endswith(".pdf") else ".json"
    tallo = nombre[:-len(fin)] if nombre.lower().endswith(fin) else nombre
    m = _VERSION.match(tallo)
    base, n = (m.group("base"), int(m.group("n")) + 1) if m else (tallo, 2)
    ocupados = {str(e).casefold() for e in existentes or []}
    while f"{base}_v{n}{fin}".casefold() in ocupados or (con_pdf and f"{base}_v{n}.pdf".casefold() in ocupados):
        n += 1
    return f"{base}_v{n}{fin}"


def nombre_pdf(nombre_plano: str) -> str:
    """El PDF que va junto al plano: el mismo nombre con .pdf (`plano.json` → `plano.pdf`)."""
    return (nombre_plano[:-5] if nombre_plano.lower().endswith(".json") else nombre_plano) + ".pdf"
