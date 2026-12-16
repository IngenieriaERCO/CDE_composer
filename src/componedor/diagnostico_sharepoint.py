"""Subcomando `diagnostico-sharepoint` (F5, R1a): ¿el quickXorHash que calcula el Componedor coincide con el
que da Microsoft Graph? Solo lectura en SharePoint.

    python -m componedor.cli diagnostico-sharepoint "<enlace de una carpeta o archivo>" --config componedor.json

Toma los archivos más pequeños de la carpeta (y sus subcarpetas, hasta 3 niveles; por defecto 3 archivos), los
baja a la caché de este equipo (cache_sharepoint.py, verificando el tamaño) y dice, de cada uno, si el
quickXor coincide. NO muestra los valores. La segunda vez no baja nada: usa la caché (mismo cTag).

Si en algún archivo no coincide, la copia queda igual (el tamaño está bien) y ese archivo se reconocerá por
tamaño y cTag/eTag: nunca dará «DXF cambió» por esto.
"""

from collections.abc import Callable
from pathlib import Path

from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor import graph_sharepoint as sp
from componedor.cache_sharepoint import CacheSharePoint, ErrorCache
from componedor.configuracion import ConfigInvalida
from componedor.graph_configuracion import ConfigGraph, leer_config_graph

MAXIMO = 20


def _tamano(n: int | None) -> str:
    if n is None:
        return "tamaño desconocido"
    if n < 1024:
        return f"{n} bytes"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB".replace(".", ",")
    return f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


def diagnosticar(url: str, config: ConfigGraph, maximo: int = 3, token_fn: Callable | None = None,
                 cache: CacheSharePoint | None = None, resolver: Callable = sp.resolver_enlace) -> list[str]:
    """Las líneas del informe. Lanza ErrorGraph, ErrorCache o ErrorAutenticacion si algo falla."""
    if token_fn is None:
        from componedor.graph_autenticacion import obtener_token
        token_fn = obtener_token
    cache = cache or CacheSharePoint()
    token = token_fn(config)
    try:
        entrada = resolver(token, url)
    except g.ErrorGraph as e:  # el mensaje nunca trae la dirección
        raise g.ErrorGraph(f"No se pudo abrir el enlace: {e}", e.codigo) from None
    if entrada.es_carpeta:
        archivos = gl.listar(token, entrada.drive, entrada.id)
    else:
        archivos = [gl.ficha(token, entrada.drive, entrada.id)]
    archivos = sorted((a for a in archivos if not a.es_carpeta), key=lambda a: (a.bytes or 0, a.ruta.lower()))[:maximo]
    lineas = ["Solo lectura: no se escribe nada en SharePoint; lo bajado queda solo en la caché de este equipo.",
              f"Archivos revisados: {len(archivos)} (los más pequeños)."]
    coinciden = sin_valor = 0
    for n, f in enumerate(archivos, 1):
        try:
            copia = cache.traer(f, lambda f=f: gl.url_descarga(token, f.drive, f.item))
        except g.ErrorGraph as e:
            raise g.ErrorGraph(f"Archivo {n} ({f.ruta or f.nombre}): {e}", e.codigo) from None
        except ErrorCache as e:
            raise ErrorCache(f"Archivo {n} ({f.ruta or f.nombre}): {e}") from None
        if copia.quickxor_coincide is None:
            estado = "Graph no da su quickXor (se reconocerá por tamaño y cTag)"
            sin_valor += 1
        elif copia.quickxor_coincide:
            estado = "quickXor coincide"
            coinciden += 1
        else:
            estado = ("quickXor NO coincide: se usará el respaldo de tamaño y cTag/eTag (nunca dará «DXF cambió» "
                      "por esto)")
        origen = "bajado a la caché" if copia.bajada else "ya estaba en la caché (no se bajó)"
        lineas.append(f"  {n}. {f.ruta or f.nombre} ({_tamano(f.bytes)}): {estado}; {origen}.")
    con_valor = len(archivos) - sin_valor
    if archivos:
        lineas.append(f"quickXor: coincide en {coinciden} de {con_valor}"
                      + (f" ({sin_valor} sin quickXor de Graph)" if sin_valor else "") + ".")
    lineas.append(f"Caché de este equipo: {cache.base}")
    return lineas


def ejecutar_diagnostico(url: str, ruta_config: Path, maximo: int = 3, **opciones) -> int:
    """Código de salida para la CLI: 0 correcto; 1 error de sesión, de Graph o de la caché; 2 configuración."""
    if not 1 <= maximo <= MAXIMO:
        print(f"Error: --max va de 1 a {MAXIMO}.")
        return 2
    try:
        config = leer_config_graph(ruta_config)
    except ConfigInvalida as e:
        print(f"Error: {e}")
        return 2
    try:
        for linea in diagnosticar(url, config, maximo, **opciones):
            print(linea)
    except (g.ErrorGraph, ErrorCache) as e:
        print(f"Error: {e}")
        return 1
    except Exception as e:
        if "ErrorAutenticacion" in {c.__name__ for c in type(e).__mro__}:
            print(f"Error: {e}")
            return 1
        raise
    return 0
