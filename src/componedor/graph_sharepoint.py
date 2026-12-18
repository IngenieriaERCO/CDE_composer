"""Microsoft Graph para el explorador de SharePoint del editor: sitios, bibliotecas, carpetas,
búsqueda, enlaces pegados, descarga y subida.

Subir el plano (F5, R2a): `subir` a una carpeta (sin pisar: 409 si ya existe; o reemplazando) y `subir_sobre`
un archivo por su id con «If-Match: <eTag>» (412 si alguien lo cambió después de abrirlo). Las dos devuelven
la ficha corta del archivo subido (`ficha_guardado`): id, nombre, eTag y su carpeta.

Todo se hace con el token delegado de la persona: solo ve y escribe lo que su cuenta puede.
"""

import base64
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib import error, parse, request

from componedor import graph_cliente as g

_ID = re.compile(r"^[A-Za-z0-9!_.,\-]{1,250}$")
_CAMPOS = "id,name,folder,size,webUrl,parentReference"
TROZO = 1024 * 1024


@dataclass(frozen=True)
class Entrada:
    id: str
    drive: str
    nombre: str
    es_carpeta: bool
    tamano: int | None
    donde: str = ""  # carpeta en que está, para mostrarla

    def datos(self) -> dict:
        return asdict(self)


def validar_id(valor, que: str) -> str:
    """Los ids van dentro de direcciones de Graph: solo se admiten sus caracteres."""
    if not isinstance(valor, str) or not _ID.match(valor) or valor.strip(".") == "":
        raise g.ErrorGraph(f"Identificador de {que} no válido.", 400)
    return valor


def _entrada(item: dict, drive: str | None = None) -> Entrada:
    padre = item.get("parentReference") or {}
    ruta = parse.unquote(parse.urlsplit(item.get("webUrl", "")).path)
    return Entrada(item["id"], drive or padre.get("driveId", ""), item.get("name", "?"),
                   "folder" in item, item.get("size"), ruta.rsplit("/", 1)[0])


def _sitio(s: dict) -> dict:
    return {"id": s["id"], "nombre": s.get("displayName") or s.get("name") or "?",
            "ruta": parse.urlsplit(s.get("webUrl", "")).path}


def sitios(token: str, texto: str = "") -> list[dict]:
    """Sitios que la persona puede ver. Sin texto: los que sigue y los que devuelve la búsqueda."""
    hallados: list[dict] = []
    if not texto:
        try:
            hallados += g._todas_las_paginas(token, f"{g.GRAPH}/me/followedSites")
        except g.ErrorGraph:
            pass  # sin sitios seguidos (o sin perfil): queda la búsqueda
    consulta = parse.quote(texto or "*")
    hallados += g._get(token, f"{g.GRAPH}/sites?search={consulta}").get("value", [])
    unicos = {s["id"]: _sitio(s) for s in hallados
              if s.get("id") and "/personal/" not in s.get("webUrl", "")}
    return sorted(unicos.values(), key=lambda s: s["nombre"].lower())


def bibliotecas(token: str, sitio_id: str) -> list[dict]:
    validar_id(sitio_id, "sitio")
    drives = g._todas_las_paginas(token, f"{g.GRAPH}/sites/{sitio_id}/drives?$select=id,name")
    return [{"id": d["id"], "nombre": d.get("name", "?")} for d in drives]


def hijos(token: str, drive: str, item: str | None = None) -> list[Entrada]:
    validar_id(drive, "biblioteca")
    base = f"items/{validar_id(item, 'carpeta')}" if item else "root"
    url = f"{g.GRAPH}/drives/{drive}/{base}/children?$select={_CAMPOS}&$top=200"
    return [_entrada(i, drive) for i in g._todas_las_paginas(token, url)]


def buscar(token: str, texto: str, extensiones: tuple[str, ...]) -> list[Entrada]:
    """Archivos con esas extensiones (Microsoft Search: respeta los permisos de la persona)."""
    limpio = " ".join(re.sub(r'["():<>\\*=]', " ", texto or "").split())
    tipos = " OR ".join(f"filetype:{e.lstrip('.')}" for e in extensiones)
    consulta = f"{limpio} ({tipos})" if limpio else f"({tipos})"
    respuesta = g._post(token, f"{g.GRAPH}/search/query", {"requests": [{
        "entityTypes": ["driveItem"], "query": {"queryString": consulta}, "from": 0, "size": 100}]})
    contenedores = (respuesta.get("value") or [{}])[0].get("hitsContainers") or [{}]
    hallados: dict[str, Entrada] = {}
    for hit in contenedores[0].get("hits", []):
        recurso = hit.get("resource") or {}
        if recurso.get("id") and str(recurso.get("name", "")).lower().endswith(extensiones):
            hallados.setdefault(recurso["id"], _entrada(recurso))
    return list(hallados.values())


def resolver_enlace(token: str, url: str) -> Entrada:
    """El archivo o carpeta de un enlace pegado: la dirección del navegador (también la vista
    «…/Forms/AllItems.aspx?id=<ruta>&…», de la que solo cuenta `id`) o un vínculo de «Copiar vínculo».
    Ningún mensaje repite la dirección (puede traer un parámetro «share»)."""
    url = str(url).strip()
    partes = parse.urlsplit(url)
    if partes.scheme != "https" or not (partes.hostname or "").endswith(".sharepoint.com"):
        raise g.ErrorGraph(g.ENLACE_ESPERADO, 400)
    if g.ruta_de_url(url) is None:  # vínculo para compartir: Graph dice a qué apunta
        codigo = "u!" + base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")
        return _entrada(g._get(token, f"{g.GRAPH}/shares/{codigo}/driveItem"))
    ubicacion = g.interpretar_url(url)
    sitio = g.obtener_sitio(token, ubicacion)
    drive = g.obtener_biblioteca(token, sitio["id"], ubicacion)["id"]
    if ubicacion.carpeta:
        ruta = "/".join(parse.quote(p) for p in ubicacion.carpeta.split("/"))
        return _entrada(g._get(token, f"{g.GRAPH}/drives/{drive}/root:/{ruta}?$select={_CAMPOS}"),
                        drive)
    return _entrada(g._get(token, f"{g.GRAPH}/drives/{drive}/root?$select={_CAMPOS}"), drive)


def ficha_guardado(item: dict, drive: str) -> dict:
    """{drive, item, nombre, etag, carpeta, en_raiz, carpeta_texto}: de dónde vino (o adónde se subió) un plano,
    para volver a guardarlo encima con If-Match. `en_raiz`: está en la raíz de la biblioteca."""
    padre = item.get("parentReference") or {}
    ruta = padre.get("path") or ""
    en_raiz = ruta.endswith(("root:", "root:/"))
    texto = parse.unquote(ruta.split("root:", 1)[1]).strip("/").rsplit("/", 1)[-1] if "root:" in ruta else ""
    return {"drive": padre.get("driveId") or drive, "item": item.get("id", ""), "nombre": item.get("name", ""),
            "etag": item.get("eTag") or None, "carpeta": padre.get("id") or None, "en_raiz": en_raiz,
            "carpeta_texto": texto or padre.get("name") or ""}


def ficha_descarga(token: str, drive: str, item: str) -> dict:
    """{nombre, tamano, url, padre, guardado}: `url` es temporal y se baja sin el token; `guardado`, la ficha
    corta para volver a guardar el plano encima (`ficha_guardado`)."""
    validar_id(drive, "biblioteca")
    validar_id(item, "archivo")
    datos = g._get(token, f"{g.GRAPH}/drives/{drive}/items/{item}")
    url = datos.get("@microsoft.graph.downloadUrl")
    if not url:
        raise g.ErrorGraph("Eso no es un archivo que se pueda descargar.", 400)
    return {"nombre": datos.get("name", ""), "tamano": datos.get("size") or 0, "url": url,
            "padre": (datos.get("parentReference") or {}).get("id"), "guardado": ficha_guardado(datos, drive)}


def descargar(url: str, destino: Path, avance: Callable[[int], None] = lambda n: None,
              cancelado: Callable[[], bool] = lambda: False) -> bool:
    """Baja `url` a `destino` por trozos. False si se canceló. Nunca manda el token."""
    if not url.startswith("https://"):
        raise g.ErrorGraph("Dirección de descarga no válida.")
    bajados = 0
    try:
        with request.urlopen(url, timeout=60) as respuesta, open(destino, "wb") as salida:
            while trozo := respuesta.read(TROZO):
                if cancelado():
                    return False
                salida.write(trozo)
                bajados += len(trozo)
                avance(bajados)
    except (error.URLError, TimeoutError, ConnectionError) as e:
        raise g.ErrorGraph(f"Se interrumpió la descarga: {getattr(e, 'reason', e)}") from None
    return True


def subir(token: str, drive: str, carpeta: str, nombre: str, datos: bytes,
          reemplazar: bool = False) -> dict:
    """Sube un archivo a una carpeta; sin `reemplazar`, 409 si ya existe. Devuelve su ficha corta
    (`ficha_guardado`) y su webUrl en `url`."""
    validar_id(drive, "biblioteca")
    validar_id(carpeta, "carpeta")
    if "/" in nombre or "\\" in nombre:
        raise g.ErrorGraph("El nombre no puede llevar carpetas.", 400)
    conflicto = "replace" if reemplazar else "fail"
    url = (f"{g.GRAPH}/drives/{drive}/items/{carpeta}:/{parse.quote(nombre, safe='')}:/content"
           f"?@microsoft.graph.conflictBehavior={conflicto}")
    item = g._pedir(token, url, datos, "PUT")
    return {**ficha_guardado(item, drive), "url": item.get("webUrl", "")}


def subir_sobre(token: str, drive: str, item: str, datos: bytes, etag: str | None) -> dict:
    """Sube el contenido nuevo de un archivo por su id. Con `etag`, «If-Match»: si el archivo cambió desde
    entonces (otra persona u otro equipo lo guardó), Graph responde 412 y no se toca. Sin `etag`, lo reemplaza
    («Reemplazar de todos modos»). Devuelve su ficha corta, como `subir`."""
    validar_id(drive, "biblioteca")
    validar_id(item, "archivo")
    extra = {"If-Match": etag} if etag else None
    nuevo = g._pedir(token, f"{g.GRAPH}/drives/{drive}/items/{item}/content", datos, "PUT", extra)
    return {**ficha_guardado(nuevo, drive), "url": nuevo.get("webUrl", "")}


def ficha_en_carpeta(token: str, drive: str, carpeta: str | None, nombre: str) -> dict | None:
    """La ficha corta (`ficha_guardado`) del archivo `nombre` en esa carpeta (None o "root": la raíz), o None si no
    está. Solo lee (R2b: el PDF hermano del plano y la revisión antes de subir)."""
    validar_id(drive, "biblioteca")
    if not nombre or "/" in nombre or "\\" in nombre:
        raise g.ErrorGraph("El nombre no puede llevar carpetas.", 400)
    base = "root:" if carpeta in (None, "root") else f"items/{validar_id(carpeta, 'carpeta')}:"
    try:
        datos = g._get(token, f"{g.GRAPH}/drives/{drive}/{base}/{parse.quote(nombre, safe='')}")
    except g.ErrorGraph as e:
        if e.codigo == 404:
            return None
        raise
    return None if "folder" in datos else ficha_guardado(datos, drive)


def carpeta_por_ruta(token: str, drive: str, ruta: str) -> dict | None:
    """La carpeta que está en `ruta` (desde la raíz de la biblioteca): {id, nombre, padre, padre_texto,
    padre_en_raiz}, o None si no existe o no es una carpeta. Solo lee."""
    validar_id(drive, "biblioteca")
    partes = [p for p in str(ruta).split("/") if p]
    if not partes or any(p in (".", "..") for p in partes):
        raise g.ErrorGraph("Ruta de SharePoint no válida.", 400)
    camino = "/".join(parse.quote(p, safe="") for p in partes)
    try:
        datos = g._get(token, f"{g.GRAPH}/drives/{drive}/root:/{camino}?$select={_CAMPOS}")
    except g.ErrorGraph as e:
        if e.codigo == 404:
            return None
        raise
    if "folder" not in datos:
        return None
    padre = ficha_guardado(datos, drive)
    return {"id": datos.get("id", ""), "nombre": datos.get("name", ""), "padre": padre["carpeta"],
            "padre_texto": padre["carpeta_texto"], "padre_en_raiz": padre["en_raiz"]}
