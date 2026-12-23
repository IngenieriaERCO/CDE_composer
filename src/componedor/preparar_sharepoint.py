"""Abrir un plano versión 12 en cualquier equipo (F5, R1b-3): sus archivos `sp:` a la caché, con una consulta.

El editor manda las referencias `sp:` del plano (bloques, tablas e imagen de localización: biblioteca, id, ruta y lo que el plano guardó
de su versión: quickXor, fecha, tamaño). Aquí:

1. Se piden las fichas a Microsoft Graph con `$batch` (de a 20 por pedido; `graph_lectura.fichas`).
2. Cada archivo se compara con la versión que guardó el plano (`cambio`): el quickXor **que da Graph** contra el
   del plano, nunca uno calculado en este equipo; si Graph no lo da, tamaño y fecha.
3. Lo que falta en la caché se baja (`cache_sharepoint`). Si el archivo cambió y la caché ya tiene la versión del
   plano, esa se conserva (no se pisa sola: el usuario decide, decisión B); si no la tiene, se baja la actual.
4. Un archivo que ya no existe con su id: se mira si hay otro en la misma ruta (se borró y se subió de nuevo).
   Si lo hay, queda REEMPLAZADO y NO se baja ni se usa: el editor pregunta (decisión C).
5. Sin conexión o sin sesión: se usa la caché; lo que no está, FALTA (hay que conectarse una vez).

Solo lee SharePoint. Las fichas quedan en memoria unos minutos (`FichasRecientes`) para que «DXF cambió»
(revisar_dxf.py) no vuelva a preguntar lo mismo.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor.cache_sharepoint import CacheSharePoint, ErrorCache, no_esta
from componedor.graph_lectura import Ficha
from componedor.graph_sharepoint import validar_id
from componedor.imagen_sharepoint import es_otra_version
from componedor.plano_sharepoint import es_sp, ruta_sp

LIMITE = 500  # referencias por pedido
VIDA_FICHAS_S = 300
TIPOS = ("bloque", "tabla", "imagen")

IGUAL = "igual"  # en la caché, la misma versión que guardó el plano
CAMBIADO = "cambiado"  # SharePoint tiene otra versión (`version_en_cache` dice cuál quedó en la caché)
REEMPLAZADO = "reemplazado"  # ya no existe con su id, pero hay otro archivo en la misma ruta: se pregunta
NO_EXISTE = "no_existe"  # ya no existe, ni en su ruta
SIN_VERIFICAR = "sin_verificar"  # sin conexión: se usa la copia de este equipo
FALTA = "falta"  # sin conexión y sin copia en este equipo
ERROR = "error"  # otro problema (permiso, descarga): el mensaje lo dice


class ReferenciaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Referencia:
    tipo: str
    archivo: str  # «sp:<ruta>»
    ruta: str  # la ruta desde la raíz de la biblioteca
    drive: str
    item: str
    quickxor: str | None = None
    modificado: str | None = None
    bytes: int | None = None
    sha256: str | None = None

    @property
    def nombre(self) -> str:
        return self.ruta.rsplit("/", 1)[-1]


def _texto(v) -> str | None:
    return v if isinstance(v, str) and v else None


def leer_referencias(valor) -> list[Referencia]:
    """Las referencias que manda el editor. ReferenciaInvalida con la forma esperada si algo no vale."""
    if not isinstance(valor, list):
        raise ReferenciaInvalida("Se esperaba la lista de archivos «sp:» del plano.")
    if len(valor) > LIMITE:
        raise ReferenciaInvalida(f"Demasiados archivos de SharePoint en un plano (más de {LIMITE}).")
    salida: list[Referencia] = []
    for i, r in enumerate(valor):
        if not isinstance(r, dict) or r.get("tipo") not in TIPOS:
            raise ReferenciaInvalida(f"Archivo {i + 1}: se esperaba {{tipo: bloque, tabla o imagen, archivo, drive, item}}.")
        archivo = r.get("archivo")
        ruta = ruta_sp(archivo) if es_sp(archivo) else None
        if ruta is None:
            raise ReferenciaInvalida(f"Archivo {i + 1}: se esperaba «sp:<ruta en la biblioteca>».")
        try:
            validar_id(r.get("drive"), "biblioteca")
            validar_id(r.get("item"), "archivo")
        except g.ErrorGraph as e:
            raise ReferenciaInvalida(f"Archivo {i + 1}: {e}") from None
        tamano = r.get("bytes")
        salida.append(Referencia(r["tipo"], archivo, ruta, r["drive"], r["item"], _texto(r.get("quickxor")),
                                 _texto(r.get("modificado")),
                                 tamano if isinstance(tamano, int) and not isinstance(tamano, bool) else None,
                                 _texto(r.get("sha256"))))
    return salida


def cambio(quickxor: str | None, tamano: int | None, modificado: str | None, f: Ficha) -> tuple[bool | None, str]:
    """¿La versión de SharePoint (`f`) es otra que la que guardó el plano? (True, motivo), (False, "") o, si no hay
    con qué comparar, (None, motivo). Con quickXor de los dos lados, solo él; si no, tamaño y fecha."""
    if quickxor and f.quickxor:
        return (True, "cambió en SharePoint (otro contenido)") if quickxor != f.quickxor else (False, "")
    comparables = [(a, b) for a, b in ((tamano, f.bytes), (modificado, f.modificado)) if a is not None and b]
    if not comparables:
        return None, "SharePoint no da con qué comparar (ni quickXor, ni tamaño, ni fecha)"
    if any(a != b for a, b in comparables):
        return True, "cambió en SharePoint (otro tamaño o fecha)"
    return False, ""


def datos_actuales(f: Ficha) -> dict:
    """Lo que el plano guardaría hoy de ese archivo."""
    d = {"archivo": "sp:" + (f.en_biblioteca or f.nombre), "item": f.item, "bytes": f.bytes}
    for clave in ("quickxor", "modificado"):
        if getattr(f, clave):
            d[clave] = getattr(f, clave)
    return d


class FichasRecientes:
    """Las fichas de Graph de los últimos minutos, por (biblioteca, id)."""

    def __init__(self, vida_s: float = VIDA_FICHAS_S, reloj: Callable[[], float] = time.monotonic):
        self._vida, self._reloj = vida_s, reloj
        self._fichas: dict[tuple[str, str], tuple[Ficha, float]] = {}
        self._candado = threading.Lock()

    def guardar(self, f: Ficha) -> None:
        with self._candado:
            self._fichas[(f.drive, f.item)] = (f, self._reloj())

    def obtener(self, drive: str, item: str) -> Ficha | None:
        with self._candado:
            par = self._fichas.get((drive, item))
        return par[0] if par and self._reloj() - par[1] < self._vida else None

    def olvidar(self) -> None:
        with self._candado:
            self._fichas.clear()


def _por_biblioteca(pares):
    grupos: dict[str, list] = {}
    for p in pares:
        grupos.setdefault(p.drive, []).append(p)
    return grupos


def preparar(refs: list[Referencia], token: Callable[[], str], cache: CacheSharePoint, memoria: FichasRecientes,
             avance: Callable[[int, str], None] = lambda n, nombre: None,
             cancelado: Callable[[], bool] = lambda: False) -> dict:
    """{"archivos": [uno por referencia], "sin_conexion": motivo o None}. Ver el docstring del módulo."""
    salida: dict[tuple[str, str, str], dict] = {}
    hechos = 0

    def anotar(r: Referencia, estado: str, mensaje: str | None = None, actual: dict | None = None,
               version: str | None = None, bajado: bool = False) -> None:
        nonlocal hechos
        salida[(r.tipo, r.drive, r.item)] = {
            "tipo": r.tipo, "archivo": r.archivo, "drive": r.drive, "item": r.item, "estado": estado,
            "mensaje": mensaje, "en_cache": cache.en_cache(r.drive, r.item) is not None,
            "version_en_cache": version, "actual": actual, "bajado": bajado}
        hechos += 1
        avance(hechos, r.nombre)

    def sin_conexion(r: Referencia, motivo: str) -> None:
        if cache.en_cache(r.drive, r.item) is not None:
            otra = es_otra_version({"quickxor": r.quickxor, "bytes": r.bytes, "modificado": r.modificado},
                                   cache.entrada(r.drive, r.item))
            anotar(r, SIN_VERIFICAR, f"«{r.nombre}»: {motivo}; se usa la copia de este equipo.",
                   version="actual" if otra else "plano")
        else:
            anotar(r, FALTA, f"{no_esta(r.nombre)} ({motivo}).")

    try:
        tk = token()
    except Exception as e:  # noqa: BLE001 - sin sesión o sin red: se trabaja con la caché
        motivo = _motivo_sin_conexion(e)
        for r in refs:
            sin_conexion(r, motivo)
        return {"archivos": _en_orden(refs, salida), "sin_conexion": motivo}

    desconectado = None
    for drive, grupo in _por_biblioteca(refs).items():
        try:
            fichas = gl.fichas(tk, drive, [r.item for r in grupo])
        except g.ErrorGraph as e:
            if e.codigo is None:
                desconectado = desconectado or "sin conexión con Microsoft Graph"
                fichas = {}
            else:
                fichas = {r.item: e for r in grupo}
        for r in grupo:
            if cancelado():
                break
            f = fichas.get(r.item)
            if isinstance(f, Ficha):
                memoria.guardar(f)
                _con_ficha(r, f, tk, cache, anotar, cancelado)
            elif isinstance(f, g.ErrorGraph) and f.codigo == 404:
                _sin_id(r, tk, cache, memoria, anotar)
            elif isinstance(f, g.ErrorGraph) and f.codigo not in (None, 503):
                anotar(r, ERROR, f"«{r.nombre}»: {f}")
            else:
                sin_conexion(r, desconectado or "Microsoft Graph no respondió")
    return {"archivos": _en_orden(refs, salida), "sin_conexion": desconectado}


def _en_orden(refs, salida) -> list[dict]:
    vistos, lista = set(), []
    for r in refs:
        clave = (r.tipo, r.drive, r.item)
        if clave in salida and clave not in vistos:
            vistos.add(clave)
            lista.append(salida[clave])
    return lista


def _motivo_sin_conexion(e: Exception) -> str:
    estado = getattr(e, "estado_http", None)
    if estado == 401:
        return "no hay sesión de Microsoft en este equipo (use «Entrar»)"
    if estado == 409:
        return getattr(e, "mensaje", None) or str(e)
    return "sin conexión con Microsoft Graph"


def _con_ficha(r: Referencia, f: Ficha, tk: str, cache: CacheSharePoint, anotar, cancelado) -> None:
    if f.es_carpeta:
        anotar(r, ERROR, f"«{r.nombre}» ahora es una carpeta en SharePoint.")
        return
    cambiado, motivo = cambio(r.quickxor, r.bytes, r.modificado, f)
    if cambiado:
        e = cache.entrada(r.drive, r.item) or {}
        del_plano = cache.en_cache(r.drive, r.item) is not None and (
            (r.quickxor and e.get("quickxor") == r.quickxor) or (r.sha256 and e.get("sha256") == r.sha256))
        if del_plano:  # la caché tiene la versión del plano: se conserva (el usuario decide)
            anotar(r, CAMBIADO, f"«{r.nombre}» {motivo}.", datos_actuales(f), "plano")
            return
    try:
        copia = cache.traer(f, lambda: gl.url_descarga(tk, f.drive, f.item), cancelado=cancelado,
                            ruta_sp=f.en_biblioteca or r.ruta)
    except (ErrorCache, g.ErrorGraph) as e:
        anotar(r, ERROR, f"«{r.nombre}»: {e}")
        return
    if cambiado:
        anotar(r, CAMBIADO, f"«{r.nombre}» {motivo}: en este equipo quedó la versión actual.",
               datos_actuales(f), "actual", copia.bajada)
    else:
        movido = (f.en_biblioteca and f.en_biblioteca != r.ruta)
        anotar(r, IGUAL, None, datos_actuales(f) if movido else None, "plano", copia.bajada)


def _sin_id(r: Referencia, tk: str, cache: CacheSharePoint, memoria: FichasRecientes, anotar) -> None:
    """Ya no existe con su id: ¿hay otro archivo en la misma ruta? (decisión C: nunca se usa solo)."""
    copia = " Se usa la copia de este equipo." if cache.en_cache(r.drive, r.item) else ""
    try:
        otro = gl.ficha_por_ruta(tk, r.drive, r.ruta)
    except g.ErrorGraph as e:
        if e.codigo == 404:
            anotar(r, NO_EXISTE, f"«{r.nombre}» ya no existe en SharePoint.{copia}")
        else:
            anotar(r, ERROR, f"«{r.nombre}» ya no existe con su id y no se pudo mirar su ruta: {e}")
        return
    if otro.es_carpeta or otro.item == r.item:
        anotar(r, NO_EXISTE, f"«{r.nombre}» ya no existe en SharePoint.{copia}")
        return
    memoria.guardar(otro)
    anotar(r, REEMPLAZADO, f"«{r.nombre}» se reemplazó en SharePoint: hay otro archivo con la misma ruta.",
           datos_actuales(otro))


def fichas_para_revisar(pares: list[tuple[str, str]], token: Callable[[], str], memoria: FichasRecientes
                        ) -> dict[tuple[str, str], Ficha | str]:
    """Para «DXF cambió»: {(biblioteca, id): Ficha, o el motivo por el que no se pudo saber}. Primero las de
    memoria; las demás, con `$batch`. Sin conexión no pregunta nada más."""
    salida: dict[tuple[str, str], Ficha | str] = {}
    faltan = []
    for drive, item in dict.fromkeys(pares):
        f = memoria.obtener(drive, item)
        if f is not None:
            salida[(drive, item)] = f
        else:
            faltan.append((drive, item))
    if not faltan:
        return salida
    try:
        tk = token()
    except Exception as e:  # noqa: BLE001
        motivo = _motivo_sin_conexion(e)
        return salida | {p: motivo for p in faltan}
    grupos: dict[str, list[str]] = {}
    for drive, item in faltan:
        grupos.setdefault(drive, []).append(item)
    for drive, items in grupos.items():
        try:
            fichas = gl.fichas(tk, drive, items)
        except g.ErrorGraph as e:
            motivo = "sin conexión con Microsoft Graph" if e.codigo is None else str(e)
            salida |= {(drive, i): motivo for i in items}
            continue
        for item in items:
            f = fichas.get(item)
            if isinstance(f, Ficha):
                memoria.guardar(f)
                salida[(drive, item)] = f
            elif isinstance(f, g.ErrorGraph) and f.codigo == 404:
                salida[(drive, item)] = "ya no existe en SharePoint con ese id (ábralo de nuevo)"
            else:
                salida[(drive, item)] = str(f) if f is not None else "Microsoft Graph no respondió"
    return salida
