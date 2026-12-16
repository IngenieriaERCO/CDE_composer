"""La caché local de lo que se baja de SharePoint (F5, R1a): una copia por archivo, por su id de Graph.

    %LOCALAPPDATA%/Componedor/sharepoint/cache/<biblioteca>/<archivo>/<nombre>
                                              /indice.json

- `<biblioteca>` y `<archivo>` son 16 cifras del SHA-1 de sus ids de Graph (cortos para Windows); el
  índice guarda los ids, el nombre, tamaño, eTag, cTag, fecha, el quickXorHash de Graph, el SHA-256 y el
  último uso. Como la carpeta es la del id, NUNCA hay copias «(2)»: una versión nueva reemplaza a la
  anterior (se baja a un `.parcial` y se cambia de una vez con `os.replace`).
- `traer`: si la copia está y su cTag (o, sin él, su eTag) y su tamaño son los de la ficha de Graph, se usa
  sin bajar nada. Si no, se baja verificando:
  - el tamaño debe ser el de Graph: si no, se descarta (descarga incompleta) y no queda nada;
  - el quickXorHash se calcula mientras baja (y el SHA-256, en la misma pasada). Si Graph lo da y NO
    coincide, la copia se guarda igual (el tamaño está bien) y queda anotado `quickxor_coincide: false`:
    ese archivo se reconoce después por tamaño y cTag/eTag, y nunca da «DXF cambió» por esto.
- `en_cache`: la copia de este equipo sin preguntar a Graph (sin conexión), si está entera.
- Solo escribe dentro de su carpeta. No borra nada en SharePoint ni archivos del usuario.
"""

import hashlib
import http.client
import json
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib import error, request

from componedor import sharepoint_local
from componedor.graph_lectura import Ficha
from componedor.quickxor import QuickXor

INDICE = "indice.json"
TROZO = 1024 * 1024
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ErrorCache(Exception):
    """Algo de la caché que no se pudo hacer (mensaje en español)."""


@dataclass(frozen=True)
class Copia:
    ruta: Path
    bajada: bool  # False: ya estaba en la caché
    quickxor_coincide: bool | None  # None: Graph no dio quickXorHash
    sha256: str


def carpeta_cache() -> Path:
    return sharepoint_local.carpeta_base() / "cache"


def _segura(url: str) -> bool:
    """Solo https. (Las pruebas, con su descarga falsa en http://127.0.0.1, la reemplazan.)"""
    return isinstance(url, str) and url.startswith("https://")


def _corto(ident: str) -> str:
    return hashlib.sha1(ident.encode("utf-8")).hexdigest()[:16]


def nombre_local(nombre: str) -> str:
    """El nombre del archivo, apto para Windows (lo que no se puede, con «_»)."""
    limpio = _PROHIBIDOS.sub("_", str(nombre or "")).strip().rstrip(". ")
    return limpio or "archivo"


def _ahora() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class CacheSharePoint:
    def __init__(self, base: Path | None = None):
        self.base = Path(base) if base is not None else carpeta_cache()
        self._candado = threading.Lock()

    # --- índice ---------------------------------------------------------------------------------

    def _indice(self) -> dict:
        try:
            datos = json.loads((self.base / INDICE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return datos.get("archivos", {}) if isinstance(datos, dict) and isinstance(datos.get("archivos"), dict) else {}

    def _guardar_indice(self, archivos: dict) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        temporal = self.base / f"{INDICE}.{os.getpid()}.{threading.get_ident()}.tmp"
        temporal.write_text(json.dumps({"version": 1, "archivos": archivos}, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8", newline="\n")
        os.replace(temporal, self.base / INDICE)

    @staticmethod
    def _clave(drive: str, item: str) -> str:
        return f"{drive}|{item}"

    def carpeta(self, drive: str, item: str) -> Path:
        return self.base / _corto(drive) / _corto(item)

    def entrada(self, drive: str, item: str) -> dict | None:
        return self._indice().get(self._clave(drive, item))

    def ruta(self, drive: str, item: str, nombre: str | None = None) -> Path:
        """Dónde está (o estaría) la copia: la del índice; si no, con `nombre`."""
        e = self.entrada(drive, item)
        if e and isinstance(e.get("nombre"), str):
            return self.carpeta(drive, item) / e["nombre"]
        return self.carpeta(drive, item) / nombre_local(nombre or "archivo")

    # --- usar -----------------------------------------------------------------------------------

    def en_cache(self, drive: str, item: str) -> Path | None:
        """La copia de este equipo, sin preguntar a Graph (sin conexión), si está entera."""
        e = self.entrada(drive, item)
        if not e:
            return None
        ruta = self.carpeta(drive, item) / e.get("nombre", "")
        try:
            if ruta.is_file() and ruta.stat().st_size == e.get("bytes"):
                return ruta
        except OSError:
            pass
        return None

    def vigente(self, f: Ficha) -> Path | None:
        """La copia, si es la misma versión que dice Graph (cTag, o eTag si no hay; y el tamaño)."""
        e = self.entrada(f.drive, f.item)
        ruta = self.en_cache(f.drive, f.item)
        if not e or ruta is None or e.get("bytes") != f.bytes:
            return None
        if f.ctag and e.get("ctag"):
            return ruta if e["ctag"] == f.ctag else None
        if f.etag and e.get("etag"):
            return ruta if e["etag"] == f.etag else None
        return None  # sin cómo saberlo: se baja otra vez

    def traer(self, f: Ficha, url: Callable[[], str], avance: Callable[[int], None] = lambda n: None,
              cancelado: Callable[[], bool] = lambda: False, ruta_sp: str | None = None) -> Copia:
        """La copia vigente de `f`, bajándola si hace falta (`url()` da la dirección de descarga solo
        entonces). `ruta_sp`: la ruta dentro del proyecto («00_bloques/P.dxf»), para el índice."""
        if f.es_carpeta:
            raise ErrorCache(f"«{f.nombre}» es una carpeta, no un archivo.")
        actual = self.vigente(f)
        if actual is not None:
            self._anotar_uso(f.drive, f.item, ruta_sp)
            e = self.entrada(f.drive, f.item) or {}
            return Copia(actual, False, e.get("quickxor_coincide"), e.get("sha256", ""))
        carpeta = self.carpeta(f.drive, f.item)
        carpeta.mkdir(parents=True, exist_ok=True)
        parcial = carpeta / f".{time.time_ns()}.parcial"
        try:
            sha, qx, bajados = self._bajar(url(), parcial, avance, cancelado)
            if f.bytes is not None and bajados != f.bytes:
                raise ErrorCache(f"La descarga de «{f.nombre}» quedó incompleta ({bajados} de {f.bytes} bytes): "
                                 f"vuelva a intentarlo.")
            nombre = nombre_local(f.nombre)
            destino = carpeta / nombre
            with self._candado:
                os.replace(parcial, destino)
                for viejo in carpeta.iterdir():  # el mismo archivo con su nombre de antes (renombrado)
                    if viejo.is_file() and viejo.name != nombre and not viejo.name.endswith(".parcial"):
                        viejo.unlink(missing_ok=True)
                coincide = None if not f.quickxor else qx == f.quickxor
                archivos = self._indice()
                archivos[self._clave(f.drive, f.item)] = {
                    "drive": f.drive, "item": f.item, "nombre": nombre, "bytes": bajados, "etag": f.etag,
                    "ctag": f.ctag, "modificado": f.modificado, "quickxor": f.quickxor,
                    "quickxor_coincide": coincide, "sha256": sha, "ruta_sp": ruta_sp, "usado": _ahora()}
                self._guardar_indice(archivos)
            return Copia(destino, True, coincide, sha)
        finally:
            parcial.unlink(missing_ok=True)

    def _anotar_uso(self, drive: str, item: str, ruta_sp: str | None) -> None:
        with self._candado:
            archivos = self._indice()
            e = archivos.get(self._clave(drive, item))
            if e is None:
                return
            e["usado"] = _ahora()
            if ruta_sp:
                e["ruta_sp"] = ruta_sp
            self._guardar_indice(archivos)

    @staticmethod
    def _bajar(url: str, destino: Path, avance, cancelado) -> tuple[str, str, int]:
        """Baja `url` (sin el token) a `destino`; (sha256, quickxor, bytes)."""
        if not _segura(url):
            raise ErrorCache("Dirección de descarga no segura (se esperaba https).")
        sha, qx, bajados = hashlib.sha256(), QuickXor(), 0
        try:
            with request.urlopen(url, timeout=60) as respuesta, open(destino, "wb") as salida:
                while trozo := respuesta.read(TROZO):
                    if cancelado():
                        raise ErrorCache("Descarga cancelada.")
                    salida.write(trozo)
                    sha.update(trozo)
                    qx.actualizar(trozo)
                    bajados += len(trozo)
                    avance(bajados)
        except error.HTTPError as e:
            raise ErrorCache(f"SharePoint respondió {e.code} al bajar el archivo: vuelva a intentarlo.") from None
        except (error.URLError, TimeoutError, ConnectionError, OSError, http.client.HTTPException) as e:
            raise ErrorCache(f"Se interrumpió la descarga: {getattr(e, 'reason', e)}") from None
        return sha.hexdigest(), qx.resumen(), bajados
