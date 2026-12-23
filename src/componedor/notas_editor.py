"""«Cargar notas de un archivo» del servidor del editor, sin nada de HTTP.

El .txt de este equipo lo elige SOLO el cuadro nativo: el editor no manda ninguna ruta, y al editor le llegan el nombre
y las notas (notas_archivo.py), nunca la carpeta. El cuadro se abre en la última carpeta usada mientras el servidor
esté abierto. El de SharePoint llega por `AplicacionEditor.traer_de_sharepoint` (tipo «notas»).
"""

import threading
from collections.abc import Callable
from pathlib import Path

from componedor import notas_archivo
from componedor.dialogo_dxf import elegir_notas


class ErrorNotas(Exception):
    """Un pedido que no se puede atender (código HTTP y mensaje en español)."""

    def __init__(self, estado_http: int, mensaje: str):
        super().__init__(mensaje)
        self.estado_http = estado_http
        self.mensaje = mensaje


class NotasEditor:
    def __init__(self, elegir: Callable[[Path | None], Path | None] = elegir_notas):
        self._elegir = elegir
        self.carpeta_inicial: Path | None = None
        self._dialogo = threading.Lock()

    def elegir(self) -> dict:
        """{"cargadas": {nombre, notas, avisos}}, o {"cargadas": None} si se canceló."""
        if not self._dialogo.acquire(blocking=False):
            raise ErrorNotas(409, "Ya hay un cuadro abierto para elegir las notas.")
        try:
            ruta = self._elegir(self.carpeta_inicial)
            if ruta is None:
                return {"cargadas": None}
            self.carpeta_inicial = Path(ruta).parent
            return {"cargadas": notas_archivo.leer(Path(ruta))}
        except ValueError as e:
            raise ErrorNotas(400, str(e)) from None
        finally:
            self._dialogo.release()
