"""Microsoft Graph, SOLO LECTURA, para la caché de SharePoint (F5, R1a): la ficha de un archivo, la lista
de una carpeta con sus subcarpetas, varias fichas de una vez y la dirección de descarga.

Nada de aquí escribe en SharePoint: solo GET (y POST a `$batch`, que agrupa GET). Todo con el token
delegado de la persona: solo ve lo que su cuenta puede ver.

- `ficha`: tamaño, eTag, cTag (cambia solo si cambia el contenido), fecha y quickXorHash.
- `fichas`: hasta 20 por pedido (`$batch`); una que falla no tumba a las otras.
- `listar`: los archivos de una carpeta y de sus subcarpetas (hasta `profundidad` niveles), con su ruta
  relativa a esa carpeta («sub/P.dxf»). Sigue las páginas de Graph.
- 429 (demasiados pedidos) y 503/504: se espera lo que dice `Retry-After` (o 1, 2, 4 s) y se reintenta,
  hasta 3 veces.
- Solo https: una dirección que no lo sea (una página siguiente o una descarga) se rechaza (`_segura`).
- `ficha_por_ruta`: lo que hay hoy en una ruta (un archivo reemplazado: otro id, la misma ruta; R1b).
- `en_biblioteca`: la ruta del elemento desde la raíz de su biblioteca (de `parentReference.path`), la que
  guarda el plano en `sp:` (R1b): la misma para todos los usuarios.
"""

import json
import time
from collections.abc import Iterable
from dataclasses import dataclass
from urllib import error, parse, request

from componedor import graph_cliente as g
from componedor.graph_sharepoint import validar_id

CAMPOS = "id,name,size,eTag,cTag,lastModifiedDateTime,file,folder,parentReference"
POR_LOTE = 20  # el máximo de Graph en $batch
REINTENTOS = 3
ESPERA_MAXIMA_S = 30
PROFUNDIDAD = 3


@dataclass(frozen=True)
class Ficha:
    drive: str
    item: str
    nombre: str
    bytes: int | None
    etag: str | None
    ctag: str | None
    modificado: str | None  # como lo da Graph: "2026-12-10T08:15:00Z"
    quickxor: str | None  # file.hashes.quickXorHash (None si Graph no lo da)
    es_carpeta: bool = False
    ruta: str = ""  # relativa a la carpeta listada («sub/P.dxf»); vacía si no vino de `listar`
    en_biblioteca: str = ""  # desde la raíz de su biblioteca («Proyecto/00_bloques/P.dxf»): la de `sp:`
    padre: str = ""  # id de la carpeta que lo contiene (parentReference.id)


def _segura(url: str) -> bool:
    """Solo https. (Las pruebas, con su Graph falso en http://127.0.0.1, la reemplazan.)"""
    return isinstance(url, str) and url.startswith("https://")


def dormir(segundos: float) -> None:
    time.sleep(segundos)


def ruta_en_biblioteca(item: dict) -> str:
    """«Carpeta/Sub/nombre» desde la raíz de la biblioteca (`parentReference.path` = «/drives/<id>/root:/…»);
    "" para la raíz misma."""
    padre = (item.get("parentReference") or {}).get("path") or ""
    nombre = item.get("name", "")
    if "root:" not in padre:
        return ""  # la raíz de la biblioteca (o Graph no dio la ruta)
    carpeta = parse.unquote(padre.split("root:", 1)[1]).strip("/")
    return f"{carpeta}/{nombre}" if carpeta else nombre


def _ficha(item: dict, drive: str, ruta: str = "") -> Ficha:
    archivo = item.get("file") or {}
    hashes = archivo.get("hashes") or {}
    padre = item.get("parentReference") or {}
    return Ficha(drive or padre.get("driveId", ""), item.get("id", ""), item.get("name", ""),
                 item.get("size") if isinstance(item.get("size"), int) else None,
                 item.get("eTag"), item.get("cTag"), item.get("lastModifiedDateTime"),
                 hashes.get("quickXorHash"), "folder" in item, ruta, ruta_en_biblioteca(item),
                 padre.get("id") or "")


def _mensaje(codigo: int, texto: str) -> str:
    if codigo == 401:
        return "La sesión de Microsoft caducó o no es válida: vuelva a entrar («Entrar»)."
    if codigo == 403:
        return "Su cuenta no tiene permiso para ver eso en SharePoint."
    if codigo == 404:
        return "No existe en SharePoint, o su cuenta no tiene permiso sobre esa carpeta."
    return f"Graph respondió {codigo}: {texto}"


def _espera(cabeceras, intento: int) -> float:
    try:
        valor = float((cabeceras or {}).get("Retry-After"))
    except (TypeError, ValueError):
        valor = 2.0 ** intento
    return max(0.0, min(valor, ESPERA_MAXIMA_S))


def _pedir(token: str, url: str, cuerpo: dict | None = None) -> dict:
    """GET (o POST a $batch) con reintentos ante 429/503/504. ErrorGraph con el código si falla."""
    if not _segura(url):
        raise g.ErrorGraph("Dirección de Microsoft Graph no segura (se esperaba https).", 400)
    cabeceras = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    datos = None
    if cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")
        cabeceras["Content-Type"] = "application/json"
    for intento in range(REINTENTOS + 1):
        peticion = request.Request(url, data=datos, headers=cabeceras, method="POST" if datos else "GET")
        try:
            with request.urlopen(peticion, timeout=30) as respuesta:
                return json.loads(respuesta.read().decode("utf-8"))
        except error.HTTPError as e:
            if e.code in (429, 503, 504) and intento < REINTENTOS:
                dormir(_espera(e.headers, intento))
                continue
            try:
                texto = json.loads(e.read().decode("utf-8"))["error"]["message"]
            except (ValueError, KeyError, TypeError):
                texto = e.reason
            raise g.ErrorGraph(_mensaje(e.code, texto), e.code) from None
        except (error.URLError, TimeoutError, ConnectionError) as e:
            raise g.SinConexion(f"No se pudo conectar con Microsoft Graph: {getattr(e, 'reason', e)}") from None
    raise g.ErrorGraph("Microsoft Graph no respondió después de varios intentos.", 503)  # pragma: no cover


def ficha(token: str, drive: str, item: str) -> Ficha:
    validar_id(drive, "biblioteca")
    validar_id(item, "archivo")
    return _ficha(_pedir(token, f"{g.GRAPH}/drives/{drive}/items/{item}?$select={CAMPOS}"), drive)


def ficha_por_ruta(token: str, drive: str, ruta: str) -> Ficha:
    """La ficha del elemento que está HOY en `ruta` (desde la raíz de la biblioteca): para saber si un archivo
    que ya no existe con su id se subió de nuevo con el mismo nombre (R1b, decisión C). 404 si no hay nada."""
    validar_id(drive, "biblioteca")
    partes = [p for p in str(ruta).split("/") if p]
    if not partes or any(p in (".", "..") for p in partes):
        raise g.ErrorGraph("Ruta de SharePoint no válida.", 400)
    camino = "/".join(parse.quote(p, safe="") for p in partes)
    return _ficha(_pedir(token, f"{g.GRAPH}/drives/{drive}/root:/{camino}?$select={CAMPOS}"), drive)


def url_descarga(token: str, drive: str, item: str) -> str:
    """La dirección temporal para bajar el archivo (se baja sin el token)."""
    validar_id(drive, "biblioteca")
    validar_id(item, "archivo")
    # Sin $select: con «$select=…,@microsoft.graph.downloadUrl» SharePoint a veces no da la dirección.
    datos = _pedir(token, f"{g.GRAPH}/drives/{drive}/items/{item}")
    url = datos.get("@microsoft.graph.downloadUrl")
    if not url:
        que = "una carpeta" if "folder" in datos else "algo que no es un archivo (un acceso directo o un bloc)"
        raise g.ErrorGraph(f"No se puede descargar: SharePoint dice que es {que}.", 400)
    if not _segura(url):
        raise g.ErrorGraph("Dirección de descarga no segura (se esperaba https).", 400)
    return url


def fichas(token: str, drive: str, items: Iterable[str]) -> dict[str, Ficha | g.ErrorGraph]:
    """{item: Ficha o ErrorGraph}, de a 20 por pedido. Los 429/503 de un lote se reintentan."""
    validar_id(drive, "biblioteca")
    pendientes = [validar_id(i, "archivo") for i in dict.fromkeys(items)]
    salida: dict[str, Ficha | g.ErrorGraph] = {}
    for inicio in range(0, len(pendientes), POR_LOTE):
        lote = pendientes[inicio:inicio + POR_LOTE]
        for intento in range(REINTENTOS + 1):
            pedidos = [{"id": str(n), "method": "GET", "url": f"/drives/{drive}/items/{i}?$select={CAMPOS}"}
                       for n, i in enumerate(lote)]
            respuesta = _pedir(token, f"{g.GRAPH}/$batch", {"requests": pedidos})
            reintentar, espera = [], 0.0
            for r in respuesta.get("responses", []):
                try:
                    item = lote[int(r.get("id"))]
                except (TypeError, ValueError, IndexError):
                    continue
                estado = r.get("status")
                if estado == 200:
                    salida[item] = _ficha(r.get("body") or {}, drive)
                elif estado in (429, 503, 504) and intento < REINTENTOS:
                    reintentar.append(item)
                    espera = max(espera, _espera(r.get("headers"), intento))
                else:
                    texto = ((r.get("body") or {}).get("error") or {}).get("message", "")
                    salida[item] = g.ErrorGraph(_mensaje(int(estado or 0), texto), estado)
            for item in lote:  # sin respuesta en el lote: se pide otra vez
                if item not in salida and item not in reintentar and intento < REINTENTOS:
                    reintentar.append(item)
            if not reintentar:
                break
            dormir(espera)
            lote = reintentar
        for item in lote:
            salida.setdefault(item, g.ErrorGraph("Microsoft Graph no respondió por este archivo.", 503))
    return salida


def _hijos(token: str, drive: str, item: str) -> list[dict]:
    url = f"{g.GRAPH}/drives/{drive}/items/{item}/children?$select={CAMPOS}&$top=200"
    items: list[dict] = []
    while url:
        datos = _pedir(token, url)
        items.extend(datos.get("value", []))
        url = datos.get("@odata.nextLink")
        if url and not _segura(url):
            raise g.ErrorGraph("Página siguiente de Graph no segura (se esperaba https).", 400)
    return items


def listar(token: str, drive: str, carpeta: str, profundidad: int = PROFUNDIDAD,
           extensiones: tuple[str, ...] | None = None) -> list[Ficha]:
    """Los archivos de la carpeta `carpeta` (id) y de sus subcarpetas, hasta `profundidad` niveles debajo,
    con su ruta relativa («sub/P.dxf»). Con `extensiones`, solo esos (".dxf", ...). Ordenados por ruta.
    Solo cuenta lo que Graph marca como archivo (faceta «file»): los accesos directos no se bajan."""
    validar_id(drive, "biblioteca")
    validar_id(carpeta, "carpeta")
    salida: list[Ficha] = []
    nivel = [(carpeta, "")]
    for _ in range(profundidad + 1):
        siguiente = []
        for item, prefijo in nivel:
            for h in _hijos(token, drive, item):
                ruta = f"{prefijo}{h.get('name', '')}"
                if "folder" in h:
                    siguiente.append((validar_id(h.get("id"), "carpeta"), ruta + "/"))
                elif "file" not in h:
                    continue  # ni archivo ni carpeta: accesos directos, blocs de OneNote…
                elif extensiones is None or ruta.lower().endswith(extensiones):
                    salida.append(_ficha(h, drive, ruta))
        nivel = siguiente
    return sorted(salida, key=lambda f: f.ruta.lower())
