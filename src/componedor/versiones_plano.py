"""Las versiones de plano.json que entiende este Componedor, y el aviso para un plano de una versión más nueva.

Un Componedor viejo no puede abrir un plano guardado por uno más nuevo (no conoce sus campos). En vez de
«versión no soportada», dice qué hacer: actualizar el Componedor.
"""

# 12: referencias a SharePoint (sp:), plano_sharepoint.py; 13: también la imagen de localización; 14: una tabla debajo de
# un detalle ("orden"), pila_hoja.py
VERSION_MAXIMA = 14


def mas_nueva(version) -> str | None:
    """El aviso si `version` es de un Componedor más nuevo que este; None si no."""
    if isinstance(version, int) and not isinstance(version, bool) and version > VERSION_MAXIMA:
        return (f"Este plano es de una versión más nueva del Componedor (versión {version}; este Componedor "
                f"entiende hasta la {VERSION_MAXIMA}): actualícelo.")
    return None
