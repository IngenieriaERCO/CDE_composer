"""El estilo de impresión con que se exportó una zona (proyecto versión 12, F5: origen del detalle exportado).

Cada zona de una hoja puede llevar, opcional:

  "estilo": {"ctb": "CTB_ERCO_V2.ctb" | null, "transparencia": true | false}

- `ctb`: SOLO el nombre del archivo .ctb (el de la lista de estilos del Componedor), nunca una ruta; null = sin CTB.
- `transparencia`: si se imprimió la transparencia.

Sirve para volver a exportar el detalle en OTRO equipo (desde la caché de SharePoint) con el mismo estilo. Lo
escribe el editor, solo en zonas de un DXF de SharePoint («sp:»), y solo existe en la versión 12. `componer` no lo
usa (el PDF sale del paquete ya exportado): solo lo valida.
"""

import re

CLAVES_ESTILO = ("ctb", "transparencia")
LARGO_MAXIMO_CTB = 120
_NOMBRE_CTB = re.compile(r"^[^\\/:*?\"<>|]+\.ctb$", re.IGNORECASE)
FORMA = "{\"ctb\": \"<nombre>.ctb\" | null, \"transparencia\": true | false} (solo el nombre del .ctb, sin ruta)"


def leer_estilo_zona(valor, donde: str, problemas: list[str]) -> dict | None:
    """El estilo de una zona → {"ctb", "transparencia"}, o None si no vale (el problema, a `problemas`)."""
    if not isinstance(valor, dict) or set(valor) != set(CLAVES_ESTILO):
        problemas.append(f"{donde}.estilo: se esperaba {FORMA}")
        return None
    ctb = valor["ctb"]
    if ctb is not None and not (isinstance(ctb, str) and len(ctb) <= LARGO_MAXIMO_CTB and _NOMBRE_CTB.match(ctb)
                                and ctb.strip() == ctb and ".." not in ctb):
        problemas.append(f"{donde}.estilo.ctb: se esperaba el nombre de un archivo .ctb (sin carpeta) o null")
        return None
    if not isinstance(valor["transparencia"], bool):
        problemas.append(f"{donde}.estilo.transparencia: se esperaba true o false")
        return None
    return {"ctb": ctb, "transparencia": valor["transparencia"]}
