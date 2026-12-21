"""Renombrar el PDF terminado a su nombre final, aguantando un «Acceso denegado» de un instante.

Un PDF recién escrito es justo lo que revisa el antivirus (o el filtro Netskope): mientras lo tiene
abierto, Windows niega el renombre con WinError 5 («Acceso denegado») o 32 («el archivo lo usa otro
proceso»). `reemplazar` espera un poco y lo intenta otra vez (0,1 – 0,25 – 0,5 – 1 – 2 s, unos 4 s en
total). Si sigue sin poder, sale el MISMO error que dio Windows, para que los mensajes de siempre no
cambien (p. ej. PDF_BLOQUEADO del editor, «Puede estar abierto en Acrobat…»).

Nada más se reintenta: otro disco, una carpeta sin permiso fijo o sin espacio no se arreglan esperando.
"""

import os
import time
from pathlib import Path

ESPERAS_S = (0.1, 0.25, 0.5, 1.0, 2.0)
WINERROR_MOMENTANEOS = (5, 32)  # Acceso denegado; el archivo lo usa otro proceso

_esperar = time.sleep  # las pruebas lo cambian para no esperar de verdad


def es_momentaneo(e: OSError) -> bool:
    """¿Un PermissionError de Windows que puede pasar solo (WinError 5 o 32)?"""
    return isinstance(e, PermissionError) and getattr(e, "winerror", None) in WINERROR_MOMENTANEOS


def reemplazar(origen: str | Path, destino: str | Path, pisar: bool = True) -> None:
    """`os.replace(origen, destino)` con hasta 5 reintentos ante WinError 5/32 (6 intentos en total).
    Si todos fallan, o el error es otro, sale el error de `os.replace` tal cual.
    `pisar=False`: con `os.rename`, igual de atómico, pero en Windows da FileExistsError si `destino` ya existe
    (también si apareció un instante antes): nunca se pierde un archivo ajeno."""
    for espera in (*ESPERAS_S, None):
        try:
            if pisar:
                os.replace(origen, destino)
            else:
                os.rename(origen, destino)
            return
        except PermissionError as e:
            if espera is None or not es_momentaneo(e):
                raise
            _esperar(espera)
