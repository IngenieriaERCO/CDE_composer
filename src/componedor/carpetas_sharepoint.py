"""Dónde abre el explorador de SharePoint en ESTE equipo (F5, R1b): la última carpeta usada para bloques,
para tablas, para la imagen de localización y para notas, y el último sitio visitado. Archivo `carpetas.json`:

    %LOCALAPPDATA%/Componedor/sharepoint/carpetas.json   (fuera de git y de OneDrive: es de este equipo)

    {"version": 1,
     "sitio": {"clase": "sitio", "id": "<id del sitio>", "texto": "Sitio"},
     "carpetas": {"bloque": [<nivel>, …], "tabla": [<nivel>, …], "imagen": [<nivel>, …],
                  "notas": [<nivel>, …],
                  "guardar": [<nivel>, …]}}

`guardar` (F5, R2a): la carpeta donde se guardó el último plano en SharePoint (se anota al guardar, no al
abrir: abrir un plano sigue dejando solo el sitio).

Cada lista es el camino del explorador (las «migas»), sin el primer nivel «Sitios»:

    {"clase": "sitio", "id": "…", "texto": "Nombre del sitio"}
    {"clase": "carpeta", "drive": "<id de la biblioteca>", "item": "<id de la carpeta>" o null (la raíz),
     "texto": "Nombre"}

- Se recuerda al abrir un archivo (no al pasear por carpetas): la carpeta donde estaba ese archivo.
- No hay carpetas fijas ni nombres sugeridos.
- Solo ids de Microsoft Graph y nombres para mostrar: nunca una dirección pegada (que puede traer un
  parámetro «share») ni una ruta del equipo. Lo que no tenga esa forma se descarta.
- Se escribe de una vez (un temporal y `os.replace`). Si está dañado, se empieza de cero: solo se pierde
  dónde abre el explorador.
"""

import json
import os
import re
import threading
from pathlib import Path

from componedor import sharepoint_local

ARCHIVO = "carpetas.json"
TIPOS = ("bloque", "tabla", "imagen", "notas", "guardar")
MAXIMO_NIVELES = 20
MAXIMO_TEXTO = 250
_ID = re.compile(r"^[A-Za-z0-9!_.,\-]{1,250}$")  # como graph_sharepoint.validar_id


def ruta_por_defecto() -> Path:
    return sharepoint_local.carpeta_base() / ARCHIVO


def _id_valido(v) -> bool:
    return isinstance(v, str) and bool(_ID.match(v)) and v.strip(".") != ""


def _texto_valido(v) -> bool:
    return isinstance(v, str) and 0 < len(v) <= MAXIMO_TEXTO and "://" not in v and "\n" not in v


def nivel(valor) -> dict | None:
    """El nivel limpio (solo sus claves), o None si no tiene la forma de un sitio o de una carpeta."""
    if not isinstance(valor, dict) or not _texto_valido(valor.get("texto")):
        return None
    if valor.get("clase") == "sitio" and _id_valido(valor.get("id")):
        return {"clase": "sitio", "id": valor["id"], "texto": valor["texto"]}
    if valor.get("clase") == "carpeta" and _id_valido(valor.get("drive")):
        item = valor.get("item")
        if item is None or _id_valido(item):
            return {"clase": "carpeta", "drive": valor["drive"], "item": item, "texto": valor["texto"]}
    return None


def camino(valor) -> list[dict] | None:
    """El camino limpio (termina en una carpeta), o None si algún nivel no sirve."""
    if not isinstance(valor, list) or not 0 < len(valor) <= MAXIMO_NIVELES:
        return None
    niveles = [nivel(v) for v in valor]
    if any(n is None for n in niveles) or niveles[-1]["clase"] != "carpeta":
        return None
    return niveles


class CarpetasRecientes:
    def __init__(self, ruta: Path | str | None = None):
        self.ruta = Path(ruta) if ruta is not None else ruta_por_defecto()
        self._candado = threading.Lock()

    def _leer(self) -> dict:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            datos = None
        if not isinstance(datos, dict) or not isinstance(datos.get("carpetas"), dict):
            return {"version": 1, "sitio": None, "carpetas": {}}
        return datos

    def _guardar(self, datos: dict) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.ruta.with_name(f"{ARCHIVO}.{os.getpid()}.{threading.get_ident()}.tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        os.replace(temporal, self.ruta)

    def inicio(self, tipo: str) -> list[dict]:
        """Dónde abre el explorador: la última carpeta de ese tipo; si no hay, el último sitio; si no, []
        (la lista de sitios)."""
        datos = self._leer()
        guardado = camino(datos["carpetas"].get(tipo)) if tipo in TIPOS else None
        if guardado:
            return guardado
        sitio = nivel(datos.get("sitio"))
        return [sitio] if sitio and sitio["clase"] == "sitio" else []

    def recordar(self, tipo: str, valor) -> bool:
        """Anota el camino de la carpeta de un archivo que se abrió: la carpeta, si es bloque, tabla, imagen o notas, y
        el sitio, si el camino pasa por uno. False si el camino no sirve (no se anota nada)."""
        limpio = camino(valor)
        if limpio is None:
            return False
        sitios = [n for n in limpio if n["clase"] == "sitio"]
        with self._candado:
            datos = self._leer()
            if tipo in TIPOS:
                datos["carpetas"][tipo] = limpio
            if sitios:
                datos["sitio"] = sitios[-1]
            self._guardar(datos)
        return True
