"""Caché en disco de lo caro de generar el editor, por paquete: el veredicto de coherencia (con
«tiene fondo de página») y la miniatura PNG.

Clave de cada paquete: SHA-256 del PDF + hash del manifiesto + versión de la caché (VERSION, la
versión de PyMuPDF, el tamaño de la miniatura y la huella del código: ver `huella_codigo`). Sin
fecha ni tamaño de archivo (OneDrive y el antivirus los cambian sin cambiar el contenido). Solo se usa si la integridad pasa: entonces el
SHA-256 del PDF que calculó la integridad es el del manifiesto. La integridad y la «cabida» no se
guardan: se calculan siempre.

Una entrada por paquete: `<carpeta>/<clave>.json`. Si falta, está corrupta o no corresponde, se
recalcula en silencio. Se escribe con archivo temporal + renombrado; si no se puede escribir
(antivirus, archivo bloqueado), `guardar()` devuelve un aviso de una línea y nada más.

Si cambia el código que produce lo guardado (coherencia.py, comprobacion_dibujo.py o las funciones
de datos_editor.py que dibujan la miniatura), la huella cambia y la caché se recalcula sola. VERSION
se sube a mano solo si cambia el formato de las entradas de la caché.
"""

import base64
import binascii
import functools
import hashlib
import inspect
import json
import os
from collections.abc import Callable
from pathlib import Path

import pymupdf

from componedor import coherencia as _coherencia
from componedor import comprobacion_dibujo as _comprobacion_dibujo
from componedor import datos_editor as _datos_editor
from componedor.coherencia import verificar_coherencia
from componedor.paquete import COMPLETO, Paquete
from componedor.validacion import Comprobacion, ResultadoVerificacion

VERSION = 1  # súbalo solo si cambia el formato de las entradas (el código lo cubre la huella)
CARPETA_CACHE = Path("data") / "cache_editor"  # relativa a la carpeta de componedor.json
VARIABLE_SIN_CACHE = "COMPONEDOR_SIN_CACHE"  # con cualquier valor menos "" y "0": sin caché


@functools.cache
def huella_codigo() -> str | None:
    """SHA-256 del código que produce lo que se guarda: coherencia.py y comprobacion_dibujo.py
    enteros, y las funciones que dibujan la miniatura. None si no se puede leer el código
    (entonces no se usa la caché: se recalcula todo)."""
    try:
        partes = [Path(_coherencia.__file__).read_bytes(),
                  Path(_comprobacion_dibujo.__file__).read_bytes(),
                  inspect.getsource(_datos_editor._png_detalle).encode("utf-8"),
                  inspect.getsource(_datos_editor._png).encode("utf-8")]
    except (OSError, TypeError):
        return None
    h = hashlib.sha256()
    for parte in partes:
        h.update(hashlib.sha256(parte).digest())
    return h.hexdigest()


def cache_apagada_por_entorno() -> bool:
    return os.environ.get(VARIABLE_SIN_CACHE, "").strip() not in ("", "0")


def _resultado_a_json(r: ResultadoVerificacion) -> dict:
    return {"verificable": r.verificable, "motivo": r.motivo, "datos": r.datos,
            "comprobaciones": [[c.seccion, c.nombre, c.pasa, c.esperado, c.medido, c.tolerancia,
                                c.detalle] for c in r.comprobaciones]}


def _resultado_de_json(d: dict, prefijo: str) -> ResultadoVerificacion:
    comprobaciones = []
    for c in d["comprobaciones"]:
        seccion, nombre, pasa, esperado, medido, tolerancia, detalle = c
        if not (isinstance(pasa, bool) and all(isinstance(x, str) for x in
                                               (seccion, nombre, esperado, medido, tolerancia, detalle))):
            raise TypeError("comprobación mal formada")
        comprobaciones.append(Comprobacion(seccion, nombre, pasa, esperado, medido, tolerancia, detalle))
    if not (isinstance(d["verificable"], bool) and isinstance(d["motivo"], str)
            and isinstance(d["datos"], dict)):
        raise TypeError("resultado mal formado")
    return ResultadoVerificacion(prefijo, d["verificable"], comprobaciones, d["motivo"], dict(d["datos"]))


class CacheEditor:
    def __init__(self, carpeta: Path | str, max_px: int | None = None):
        self.carpeta = Path(carpeta)
        self.max_px = max_px  # lo pone preparar_editor (es parte de la clave)
        self._entradas: dict[str, dict | None] = {}  # clave → entrada leída o nueva (None: no hay)
        self._cambiadas: set[str] = set()
        self._clave_de_pdf: dict[Path, str] = {}
        self._de_cache: dict[Path, bool] = {}  # ruta del PDF → todo salió de la caché
        self.sin_cache = 0  # paquetes que no se pueden guardar (incompletos o sin integridad)

    # --- lo que usa la generación del editor -----------------------------------------------------

    def coherencia(self, paquete: Paquete, integridad: ResultadoVerificacion | None
                   ) -> ResultadoVerificacion:
        """Como `verificar_coherencia`, desde la caché si el paquete no cambió."""
        clave = None
        if paquete.estado == COMPLETO and integridad is not None and integridad.pasa:
            clave = self._clave(paquete)
        if clave is None:
            self.sin_cache += 1
            return verificar_coherencia(paquete, integridad)
        self._clave_de_pdf[paquete.ruta_pdf] = clave
        guardada = (self._entrada(clave) or {}).get("coherencia")
        if guardada is not None:
            try:
                resultado = _resultado_de_json(guardada, paquete.prefijo)
            except (KeyError, TypeError, ValueError):
                pass
            else:
                self._anotar(paquete.ruta_pdf, True)
                return resultado
        resultado = verificar_coherencia(paquete, integridad)
        self._para_escribir(clave)["coherencia"] = _resultado_a_json(resultado)
        self._anotar(paquete.ruta_pdf, False)
        return resultado

    def miniatura(self, ruta_pdf: Path, destino: Path, fabricar: Callable[[], dict]) -> dict:
        """La miniatura del paquete en `destino` ({ancho_px, alto_px}): de la caché, o la hace
        `fabricar()` (que la escribe en `destino`) y se guarda."""
        clave = self._clave_de_pdf.get(ruta_pdf)
        if clave is None:
            return fabricar()
        m = (self._entrada(clave) or {}).get("miniatura")
        if isinstance(m, dict):
            try:
                png = base64.b64decode(m["png"], validate=True)
                ancho, alto = m["ancho_px"], m["alto_px"]
                if (hashlib.sha256(png).hexdigest() == m["sha256"]
                        and isinstance(ancho, int) and isinstance(alto, int)):
                    destino.write_bytes(png)
                    return {"ancho_px": ancho, "alto_px": alto}
            except (KeyError, TypeError, ValueError, binascii.Error):
                pass
        tamano = fabricar()
        png = destino.read_bytes()
        self._para_escribir(clave)["miniatura"] = {
            "ancho_px": tamano["ancho_px"], "alto_px": tamano["alto_px"],
            "sha256": hashlib.sha256(png).hexdigest(), "png": base64.b64encode(png).decode("ascii")}
        self._anotar(ruta_pdf, False)
        return tamano

    def resumen(self) -> tuple[int, int]:
        """(paquetes que salieron de la caché, paquetes recalculados)."""
        de_cache = sum(self._de_cache.values())
        return de_cache, len(self._de_cache) - de_cache + self.sin_cache

    def guardar(self) -> str | None:
        """Escribe las entradas nuevas o cambiadas. None si todo bien; si no, un aviso de una
        línea (la generación del editor sigue igual: la próxima vez se recalcula)."""
        if not self._cambiadas:
            return None
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            for clave in sorted(self._cambiadas):
                destino = self.carpeta / f"{clave}.json"
                temporal = destino.with_name(f"{destino.name}.{os.getpid()}.tmp")
                try:
                    temporal.write_text(json.dumps(self._entradas[clave], ensure_ascii=False),
                                        encoding="utf-8")
                    os.replace(temporal, destino)
                finally:
                    if temporal.exists():
                        try:
                            temporal.unlink()
                        except OSError:
                            pass
        except OSError as e:
            return (f"Aviso: no se pudo guardar la caché del editor en {self.carpeta} "
                    f"({type(e).__name__}: {e}); la próxima vez se recalcula.").replace("\n", " ")
        self._cambiadas.clear()
        return None

    # --- por dentro ------------------------------------------------------------------------------

    def _clave(self, paquete: Paquete) -> str | None:
        try:
            manifiesto = paquete.ruta_manifiesto.read_bytes()
        except OSError:
            return None
        codigo = huella_codigo()
        if codigo is None:
            return None
        partes = {"version": VERSION, "pymupdf": pymupdf.VersionBind, "max_px": self.max_px,
                  "codigo": codigo,
                  # La integridad pasó: el SHA-256 que calculó del PDF es este.
                  "pdf_sha256": paquete.manifiesto.pdf.sha256,
                  "manifiesto_sha256": hashlib.sha256(manifiesto).hexdigest()}
        return hashlib.sha256(json.dumps(partes, sort_keys=True).encode("utf-8")).hexdigest()

    def _entrada(self, clave: str) -> dict | None:
        if clave not in self._entradas:
            self._entradas[clave] = self._leer(clave)
        return self._entradas[clave]

    def _leer(self, clave: str) -> dict | None:
        try:
            d = json.loads((self.carpeta / f"{clave}.json").read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return None
        if not (isinstance(d, dict) and d.get("version") == VERSION and d.get("clave") == clave):
            return None
        return d

    def _para_escribir(self, clave: str) -> dict:
        entrada = self._entradas.get(clave)
        if entrada is None:
            entrada = self._entradas[clave] = {"version": VERSION, "clave": clave}
        self._cambiadas.add(clave)
        return entrada

    def _anotar(self, ruta_pdf: Path, de_cache: bool) -> None:
        self._de_cache[ruta_pdf] = self._de_cache.get(ruta_pdf, True) and de_cache
