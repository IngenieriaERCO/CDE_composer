"""Llamadas de solo lectura a Microsoft Graph para SharePoint: sitio, biblioteca y carpeta.

Recibe la URL que se copia del navegador (un sitio o una carpeta de «Documentos compartidos») y
la convierte en: host, ruta del sitio, biblioteca y carpeta dentro de la biblioteca.
"""

import json
from dataclasses import dataclass
from urllib import error, parse, request

GRAPH = "https://graph.microsoft.com/v1.0"


class ErrorGraph(Exception):
    """Graph respondió con error o la URL no se entiende."""


@dataclass(frozen=True)
class Ubicacion:
    host: str          # p. ej. contoso.sharepoint.com
    sitio: str         # p. ej. /sites/Prueba
    biblioteca: str    # p. ej. Documentos compartidos (vacío: la URL no la trae)
    carpeta: str       # p. ej. Carpeta A/Sub (vacío: la raíz de la biblioteca)


@dataclass(frozen=True)
class Elemento:
    nombre: str
    es_carpeta: bool
    tamano: int | None


def interpretar_url(url: str) -> Ubicacion:
    """Separa una URL de SharePoint en sitio, biblioteca y carpeta. Error si no es de un sitio."""
    partes = parse.urlsplit(url.strip())
    if partes.scheme != "https" or not partes.netloc:
        raise ErrorGraph("Se esperaba una URL https de SharePoint.")
    # La URL de «Documentos compartidos» trae la ruta real en el parámetro id.
    ruta = parse.parse_qs(partes.query).get("id", [partes.path])[0]
    segmentos = [s for s in parse.unquote(ruta).split("/") if s]
    if len(segmentos) < 2 or segmentos[0].lower() not in ("sites", "teams"):
        raise ErrorGraph("La URL debe apuntar a un sitio, p. ej. https://<dominio>/sites/<sitio>/...")
    sitio = f"/{segmentos[0]}/{segmentos[1]}"
    resto = segmentos[2:]
    if not resto:
        return Ubicacion(partes.netloc, sitio, "", "")
    biblioteca = resto[0]
    carpeta = resto[1:]
    if carpeta[:1] == ["Forms"]:  # vista de la biblioteca (AllItems.aspx), sin carpeta
        carpeta = []
    return Ubicacion(partes.netloc, sitio, biblioteca, "/".join(carpeta))


def _get(token: str, url: str) -> dict:
    peticion = request.Request(url, headers={"Authorization": f"Bearer {token}",
                                             "Accept": "application/json"})
    try:
        with request.urlopen(peticion, timeout=30) as respuesta:
            return json.loads(respuesta.read().decode("utf-8"))
    except error.HTTPError as e:
        try:
            mensaje = json.loads(e.read().decode("utf-8"))["error"]["message"]
        except (ValueError, KeyError, TypeError):
            mensaje = e.reason
        raise ErrorGraph(f"Graph respondió {e.code}: {mensaje}") from None
    except error.URLError as e:
        raise ErrorGraph(f"No se pudo conectar con Microsoft Graph: {e.reason}") from None


def _todas_las_paginas(token: str, url: str) -> list[dict]:
    items: list[dict] = []
    while url:
        datos = _get(token, url)
        items.extend(datos.get("value", []))
        url = datos.get("@odata.nextLink")
    return items


def obtener_sitio(token: str, ubicacion: Ubicacion) -> dict:
    """Sitio de SharePoint: {id, displayName, webUrl}."""
    ruta = parse.quote(ubicacion.sitio)
    return _get(token, f"{GRAPH}/sites/{ubicacion.host}:{ruta}")


def obtener_biblioteca(token: str, sitio_id: str, ubicacion: Ubicacion) -> dict:
    """Biblioteca (drive) cuya dirección web termina en el nombre de la URL. Sin nombre: la
    biblioteca predeterminada del sitio."""
    if not ubicacion.biblioteca:
        return _get(token, f"{GRAPH}/sites/{sitio_id}/drive")
    drives = _todas_las_paginas(token, f"{GRAPH}/sites/{sitio_id}/drives?$select=id,name,webUrl")
    buscada = f"{ubicacion.sitio}/{ubicacion.biblioteca}".lower()
    for drive in drives:
        web = parse.unquote(parse.urlsplit(drive.get("webUrl", "")).path).rstrip("/").lower()
        if web == buscada:
            return drive
    nombres = ", ".join(d.get("name", "?") for d in drives) or "ninguna"
    raise ErrorGraph(f"No se encontró la biblioteca «{ubicacion.biblioteca}». "
                     f"Bibliotecas del sitio: {nombres}.")


def listar_carpeta(token: str, drive_id: str, carpeta: str) -> list[Elemento]:
    """Elementos directos de una carpeta de la biblioteca (raíz si carpeta es vacío)."""
    if carpeta:
        ruta = "/".join(parse.quote(p) for p in carpeta.split("/"))
        url = f"{GRAPH}/drives/{drive_id}/root:/{ruta}:/children"
    else:
        url = f"{GRAPH}/drives/{drive_id}/root/children"
    url += "?$select=name,folder,size&$top=200"
    return [Elemento(i.get("name", "?"), "folder" in i, i.get("size"))
            for i in _todas_las_paginas(token, url)]


def usuario_actual(token: str) -> dict:
    """Quién inició sesión: {displayName, userPrincipalName}."""
    return _get(token, f"{GRAPH}/me?$select=displayName,userPrincipalName")
