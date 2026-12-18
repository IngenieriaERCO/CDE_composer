"""Subir un archivo grande (el PDF, F5 R2b) a SharePoint en partes, con una sesión de subida de Microsoft Graph.

1. `crear_sesion`: pide la sesión con el token. Encima de un archivo conocido (`item`) va con «If-Match: <eTag>»
   (412 si cambió); en una carpeta, con `conflictBehavior` «fail» (409 si ya existe) o «replace». Graph da una
   DIRECCIÓN TEMPORAL que ya lleva su propia autorización: se usa sin el token y NUNCA se muestra, registra ni
   guarda (ningún mensaje de error la repite; tampoco las pruebas).
2. `subir_en_partes`: manda el archivo en partes de `TROZO` bytes (múltiplo de 320 KiB, como pide Graph) con
   «Content-Range». Una parte que falla por la red o por 5xx se reintenta (hasta `REINTENTOS`), preguntando antes a
   la sesión desde dónde seguir (`nextExpectedRanges`). Al terminar, Graph da la ficha del archivo.
3. Si algo falla del todo, la sesión se cancela (DELETE, sin token) para no dejar nada a medias en SharePoint.
"""

import json
import time
from collections.abc import Callable
from pathlib import Path
from urllib import error, parse, request

from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor.graph_sharepoint import ficha_guardado, validar_id

TROZO = 32 * 320 * 1024  # 10 MiB
REINTENTOS = 3
ESPERA_S = (1.0, 2.0, 4.0)
TIEMPO_S = 120
_DIRECCION = "la dirección temporal de la sesión de subida"  # lo único que se dice de ella


class SubidaFallida(g.ErrorGraph):
    """La subida no terminó. `codigo`: el HTTP si Graph lo dio (409, 412…); None si fue la red."""


def dormir(segundos: float) -> None:  # las pruebas lo cambian
    time.sleep(segundos)


def crear_sesion(token: str, drive: str, carpeta: str | None, nombre: str, item: str | None = None,
                 etag: str | None = None, reemplazar: bool = False) -> str:
    """La dirección temporal de la sesión (no mostrarla). Con `item`: encima de ese archivo (If-Match con `etag`;
    sin `etag`, lo reemplaza). Sin `item`: `nombre` en la carpeta (`carpeta` None o "root": la raíz)."""
    validar_id(drive, "biblioteca")
    if "/" in nombre or "\\" in nombre or not nombre:
        raise g.ErrorGraph("El nombre no puede llevar carpetas.", 400)
    if item is not None:
        validar_id(item, "archivo")
        url = f"{g.GRAPH}/drives/{drive}/items/{item}/createUploadSession"
        cuerpo = {"item": {"@microsoft.graph.conflictBehavior": "replace"}}
        extra = {"If-Match": etag} if etag else None
    else:
        base = "root:" if carpeta in (None, "root") else f"items/{validar_id(carpeta, 'carpeta')}:"
        url = f"{g.GRAPH}/drives/{drive}/{base}/{parse.quote(nombre, safe='')}:/createUploadSession"
        cuerpo = {"item": {"@microsoft.graph.conflictBehavior": "replace" if reemplazar else "fail"}}
        extra = None
    datos = g._pedir(token, url, json.dumps(cuerpo).encode("utf-8"), "POST", extra)
    direccion = datos.get("uploadUrl")
    if not isinstance(direccion, str) or not gl._segura(direccion):
        raise g.ErrorGraph("Microsoft Graph no dio una sesión de subida segura (se esperaba https).", 502)
    return direccion


def _enviar(direccion: str, metodo: str, datos: bytes | None = None, cabeceras: dict | None = None):
    """(estado, cuerpo json) de un pedido a la sesión, SIN el token. Los errores nunca nombran la dirección."""
    peticion = request.Request(direccion, data=datos, headers=cabeceras or {}, method=metodo)
    try:
        with request.urlopen(peticion, timeout=TIEMPO_S) as r:
            texto = r.read()
            return r.status, (json.loads(texto) if texto else {})
    except error.HTTPError as e:
        try:
            mensaje = json.loads(e.read().decode("utf-8"))["error"]["message"]
        except (ValueError, KeyError, TypeError):
            mensaje = e.reason
        return e.code, {"error": {"message": str(mensaje)}}
    except (error.URLError, TimeoutError, ConnectionError, OSError) as e:
        motivo = getattr(e, "reason", None) or type(e).__name__
        raise g.SinConexion(f"Se cortó la conexión con SharePoint durante la subida ({motivo}).") from None


def _desde(direccion: str) -> int | None:
    """Desde qué byte sigue la sesión (`nextExpectedRanges`), o None si no se sabe."""
    try:
        estado, datos = _enviar(direccion, "GET")
    except g.SinConexion:
        return None
    if estado != 200:
        return None
    rangos = datos.get("nextExpectedRanges") or []
    try:
        return int(str(rangos[0]).split("-")[0])
    except (IndexError, ValueError):
        return None


def cancelar(direccion: str) -> None:
    """Cancela la sesión (lo subido a medias se descarta en SharePoint). Nunca falla."""
    try:
        _enviar(direccion, "DELETE")
    except g.ErrorGraph:
        pass


def subir_en_partes(direccion: str, ruta: Path, drive: str, avance: Callable[[int, int], None] = lambda b, t: None,
                    trozo: int = TROZO) -> dict:
    """Sube `ruta` por la sesión. Devuelve la ficha corta del archivo (`ficha_guardado`). SubidaFallida (con el
    código de Graph, o None si fue la red) si no se pudo; la sesión queda cancelada."""
    total = Path(ruta).stat().st_size
    if total == 0:
        cancelar(direccion)
        raise SubidaFallida("El PDF está vacío.", 400)
    inicio, fallos = 0, 0
    try:
        with open(ruta, "rb") as archivo:
            while True:
                archivo.seek(inicio)
                datos = archivo.read(min(trozo, total - inicio))
                fin = inicio + len(datos) - 1
                cabeceras = {"Content-Length": str(len(datos)), "Content-Range": f"bytes {inicio}-{fin}/{total}"}
                try:
                    estado, cuerpo = _enviar(direccion, "PUT", datos, cabeceras)
                except g.SinConexion:
                    estado, cuerpo = None, {}
                if estado in (200, 201):  # terminó: la ficha del archivo
                    avance(total, total)
                    return ficha_guardado(cuerpo, drive)
                if estado == 202:
                    fallos = 0
                    siguiente = (cuerpo.get("nextExpectedRanges") or [f"{fin + 1}-"])[0]
                    inicio = int(str(siguiente).split("-")[0])
                    avance(inicio, total)
                    continue
                if estado in (409, 412):
                    raise SubidaFallida(_texto(estado, cuerpo), estado)
                if estado is None or estado >= 500 or estado == 429:
                    if fallos >= REINTENTOS:
                        raise SubidaFallida("La subida del PDF se cortó varias veces; no se completó." if estado is None
                                            else _texto(estado, cuerpo), estado)
                    dormir(ESPERA_S[min(fallos, len(ESPERA_S) - 1)])
                    fallos += 1
                    retomar = _desde(direccion)
                    inicio = retomar if retomar is not None else inicio
                    continue
                raise SubidaFallida(_texto(estado, cuerpo), estado)
    except BaseException:
        cancelar(direccion)
        raise


def _texto(estado: int, cuerpo: dict) -> str:
    mensaje = str(((cuerpo or {}).get("error") or {}).get("message") or "").strip().rstrip(".")
    if "http" in mensaje.lower():  # por si Graph repitiera la dirección: nunca se muestra
        mensaje = _DIRECCION
    return f"SharePoint respondió {estado} al subir el PDF" + (f": {mensaje}" if mensaje else "") + "."
