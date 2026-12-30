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
- Si la descarga se corta (se acaba el tiempo de espera de lectura o se cae la conexión), se vuelve a pedir
  la dirección y se empieza de nuevo, hasta `REINTENTOS_DESCARGA` veces (R1b).
- `ruta_sp` es la ruta del archivo desde la raíz de su biblioteca (la del `sp:` del plano). `buscar_sp` da la
  copia de un `sp:` y `referencia` lo contrario: de una copia, lo que el plano guarda de ella.
- «Acceso denegado» momentáneo: Windows no deja reemplazar un archivo que otro tiene abierto. En este proceso, el
  índice se lee y se reemplaza por turnos (`_TURNO_INDICE`); ante otro programa (el antivirus, otro editor) se
  reintenta (`renombrar.reemplazar`). Un índice que no se pudo leer nunca se guarda como si estuviera vacío.
- Solo escribe dentro de su carpeta. No borra nada en SharePoint ni archivos del usuario.
"""

import contextlib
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

from componedor import graph_lectura as gl
from componedor import renombrar, sharepoint_local
from componedor.graph_lectura import Ficha
from componedor.quickxor import QuickXor

INDICE = "indice.json"
TROZO = 1024 * 1024
REINTENTOS_DESCARGA = 3  # si la descarga se corta por tiempo de espera o conexión caída
ESPERA_S = 60  # tiempo de espera de lectura de la descarga
ESPERAS_LECTURA_S = (0.1, 0.25, 0.5)  # si otro programa tiene el índice ocupado justo al leerlo
_TURNO_INDICE = threading.Lock()  # de todo el proceso: hay varias CacheSharePoint sobre la misma carpeta
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ErrorCache(Exception):
    """Algo de la caché que no se pudo hacer (mensaje en español)."""


class _Cortada(Exception):
    """La descarga se cortó (tiempo de espera, conexión caída): se puede volver a intentar."""


@dataclass(frozen=True)
class Copia:
    ruta: Path
    bajada: bool  # False: ya estaba en la caché
    quickxor_coincide: bool | None  # None: Graph no dio quickXorHash
    sha256: str


def no_esta(nombre: str) -> str:
    """El mensaje de un archivo `sp:` que no está en la caché de este equipo (sin rutas del equipo, sin punto final).
    El MISMO texto en todos los casos: bloques, tablas, vista previa, «Componer» y al abrir el plano (el editor lo
    repite en editor_bloque_archivo.js, `noEstaSp`)."""
    return f"«{nombre}» no está en este equipo: conéctese a SharePoint una vez para bajarlo"


def _ocupado(nombre: str) -> str:
    return (f"Windows no dejó guardar «{nombre}» en este equipo (puede tenerlo abierto otro programa, por ejemplo "
            f"el antivirus): espere un momento y vuelva a intentarlo.")


def es_de_la_cache(ruta: Path | str) -> bool:
    """¿La ruta está dentro de la caché de este equipo? (para no mostrar esa ruta en un mensaje)"""
    try:
        return Path(ruta).resolve().is_relative_to(carpeta_cache().resolve())
    except (OSError, ValueError):
        return False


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

    def _leer_indice(self) -> str:
        for espera in (*ESPERAS_LECTURA_S, None):
            try:
                with _TURNO_INDICE:
                    return (self.base / INDICE).read_text(encoding="utf-8")
            except PermissionError:  # al abrir, Python no da el WinError: se reintenta cualquiera
                if espera is None:
                    raise
                renombrar._esperar(espera)
        raise AssertionError("inalcanzable")  # pragma: no cover

    def _indice(self, para_guardar: bool = False) -> dict:
        """Las entradas; {} si no hay índice o está dañado. Si existe y no se pudo leer: {} al consultar, y el error
        con `para_guardar` (guardar encima perdería las entradas de los demás archivos)."""
        try:
            datos = json.loads(self._leer_indice())
        except (FileNotFoundError, ValueError):
            return {}
        except OSError:
            if para_guardar:
                raise
            return {}
        return datos.get("archivos", {}) if isinstance(datos, dict) and isinstance(datos.get("archivos"), dict) else {}

    def _guardar_indice(self, archivos: dict) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        temporal = self.base / f"{INDICE}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            temporal.write_text(json.dumps({"version": 1, "archivos": archivos}, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8", newline="\n")
            with _TURNO_INDICE:
                renombrar.reemplazar(temporal, self.base / INDICE)
        except OSError:
            with contextlib.suppress(OSError):
                temporal.unlink(missing_ok=True)
            raise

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
            try:
                self._anotar_uso(f.drive, f.item, ruta_sp)
            except PermissionError:
                raise ErrorCache(_ocupado(f.nombre)) from None
            e = self.entrada(f.drive, f.item) or {}
            return Copia(actual, False, e.get("quickxor_coincide"), e.get("sha256", ""))
        carpeta = self.carpeta(f.drive, f.item)
        carpeta.mkdir(parents=True, exist_ok=True)
        parcial = carpeta / f".{time.time_ns()}.parcial"
        try:
            sha, qx, bajados = self._bajar_con_reintentos(f, url, parcial, avance, cancelado)
            if f.bytes is not None and bajados != f.bytes:
                raise ErrorCache(f"La descarga de «{f.nombre}» quedó incompleta ({bajados} de {f.bytes} bytes): "
                                 f"vuelva a intentarlo.")
            nombre = nombre_local(f.nombre)
            destino = carpeta / nombre
            with self._candado:
                renombrar.reemplazar(parcial, destino)
                for viejo in carpeta.iterdir():  # el mismo archivo con su nombre de antes (renombrado)
                    if viejo.is_file() and viejo.name != nombre and not viejo.name.endswith(".parcial"):
                        with contextlib.suppress(PermissionError):  # ocupado: se quita en la próxima descarga
                            viejo.unlink(missing_ok=True)
                coincide = None if not f.quickxor else qx == f.quickxor
                archivos = self._indice(para_guardar=True)
                archivos[self._clave(f.drive, f.item)] = {
                    "drive": f.drive, "item": f.item, "nombre": nombre, "bytes": bajados, "etag": f.etag,
                    "ctag": f.ctag, "modificado": f.modificado, "quickxor": f.quickxor,
                    "quickxor_coincide": coincide, "sha256": sha, "ruta_sp": ruta_sp, "usado": _ahora()}
                self._guardar_indice(archivos)
            return Copia(destino, True, coincide, sha)
        except PermissionError:
            raise ErrorCache(_ocupado(f.nombre)) from None
        finally:
            with contextlib.suppress(PermissionError):  # que no tape el mensaje de arriba
                parcial.unlink(missing_ok=True)

    def _bajar_con_reintentos(self, f: Ficha, url: Callable[[], str], parcial: Path, avance, cancelado
                              ) -> tuple[str, str, int]:
        """`_bajar`, empezando de nuevo (con una dirección nueva: la anterior puede haber vencido) si se
        corta; 1, 2, 4 s entre intentos."""
        for intento in range(REINTENTOS_DESCARGA + 1):
            try:
                return self._bajar(url(), parcial, avance, cancelado)
            except _Cortada as e:
                if intento == REINTENTOS_DESCARGA:
                    raise ErrorCache(f"Se interrumpió la descarga de «{f.nombre}» ({e}), también después de "
                                     f"{REINTENTOS_DESCARGA} reintentos: revise la conexión y vuelva a "
                                     f"intentarlo.") from None
                gl.dormir(2 ** intento)
        raise AssertionError("inalcanzable")  # pragma: no cover

    # --- de copia a referencia, y al revés ------------------------------------------------------

    def buscar_sp(self, ruta_sp: str, drive: str | None = None, item: str | None = None) -> Path | None:
        """La copia entera de un archivo `sp:`: por su id si se sabe; si no, por su ruta (una sola)."""
        if drive and item:
            return self.en_cache(drive, item)
        halladas = [e for e in self._indice().values() if isinstance(e, dict) and e.get("ruta_sp") == ruta_sp
                    and (drive is None or e.get("drive") == drive)]
        if len(halladas) != 1:
            return None  # ninguna, o la misma ruta en dos bibliotecas: no se adivina
        return self.en_cache(halladas[0]["drive"], halladas[0]["item"])

    def por_sha256(self, sha256: str) -> dict | None:
        """La entrada del índice de la copia con ese SHA-256 (la más reciente si hay varias), o None."""
        halladas = [e for e in self._indice().values() if isinstance(e, dict) and e.get("sha256") == sha256]
        return max(halladas, key=lambda e: e.get("usado") or "") if halladas else None

    def referencia(self, ruta: Path | str) -> dict | None:
        """Lo que el plano guarda de una copia de la caché: {archivo: "sp:<ruta>", drive, item, quickxor,
        bytes, modificado}; None si la ruta no es una copia de la caché (o no se sabe su ruta en SharePoint)."""
        try:
            ruta = Path(ruta).resolve()
            if not ruta.is_relative_to(self.base.resolve()):
                return None
        except OSError:
            return None
        for e in self._indice().values():
            if not isinstance(e, dict) or not e.get("ruta_sp") or not e.get("drive") or not e.get("item"):
                continue
            if (self.carpeta(e["drive"], e["item"]) / e.get("nombre", "")).resolve() == ruta:
                ref = {"archivo": "sp:" + e["ruta_sp"], "drive": e["drive"], "item": e["item"],
                       "bytes": e.get("bytes")}
                for clave in ("quickxor", "modificado"):
                    if e.get(clave):
                        ref[clave] = e[clave]
                return ref
        return None

    def _anotar_uso(self, drive: str, item: str, ruta_sp: str | None) -> None:
        with self._candado:
            archivos = self._indice(para_guardar=True)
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
            with request.urlopen(url, timeout=ESPERA_S) as respuesta, open(destino, "wb") as salida:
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
        except (TimeoutError, ConnectionError, http.client.IncompleteRead) as e:
            raise _Cortada(_motivo(e)) from None
        except error.URLError as e:
            if isinstance(e.reason, TimeoutError | ConnectionError):
                raise _Cortada(_motivo(e.reason)) from None
            raise ErrorCache(f"Se interrumpió la descarga: {e.reason}") from None
        except (OSError, http.client.HTTPException) as e:
            raise ErrorCache(f"Se interrumpió la descarga: {getattr(e, 'reason', e)}") from None
        return sha.hexdigest(), qx.resumen(), bajados


def _motivo(e: Exception) -> str:
    if isinstance(e, TimeoutError):
        return "se acabó el tiempo de espera"
    if isinstance(e, http.client.IncompleteRead):
        return "la conexión se cerró antes de terminar"
    return "se cayó la conexión"
