"""Subcomando `probar-graph`: inicia sesión y lista una carpeta de SharePoint (solo lectura).

    python -m componedor.cli probar-graph "<URL copiada del navegador>" --config componedor.json
"""

from pathlib import Path
from typing import Callable

from componedor.configuracion import ConfigInvalida
from componedor.graph_autenticacion import ErrorAutenticacion, obtener_token
from componedor.graph_cliente import (ErrorGraph, Elemento, interpretar_url, listar_carpeta,
                                      obtener_biblioteca, obtener_sitio, usuario_actual)
from componedor.graph_configuracion import ConfigGraph, leer_config_graph

LIMITE_LISTA = 50


def probar_graph(url: str, config: ConfigGraph,
                 token_fn: Callable[[ConfigGraph], str] | None = None) -> list[str]:
    """Devuelve las líneas del informe. Lanza ErrorAutenticacion o ErrorGraph si algo falla."""
    ubicacion = interpretar_url(url)
    token = (token_fn or obtener_token)(config)
    persona = usuario_actual(token)
    sitio = obtener_sitio(token, ubicacion)
    biblioteca = obtener_biblioteca(token, sitio["id"], ubicacion)
    elementos = listar_carpeta(token, biblioteca["id"], ubicacion.carpeta)
    lineas = [
        f"Sesión iniciada: {persona.get('displayName', '?')} ({persona.get('userPrincipalName', '?')})",
        f"Sitio: {sitio.get('displayName', '?')}",
        f"Biblioteca: {biblioteca.get('name', '?')}",
        f"Carpeta: /{ubicacion.carpeta}" if ubicacion.carpeta else "Carpeta: (raíz de la biblioteca)",
        f"Elementos: {len(elementos)}",
    ]
    lineas += [_linea(e) for e in sorted(elementos, key=lambda e: (not e.es_carpeta, e.nombre.lower()))[:LIMITE_LISTA]]
    if len(elementos) > LIMITE_LISTA:
        lineas.append(f"... y {len(elementos) - LIMITE_LISTA} más.")
    return lineas


def _linea(e: Elemento) -> str:
    if e.es_carpeta:
        return f"  [carpeta] {e.nombre}"
    return f"  {e.nombre} ({e.tamano or 0} bytes)"


def ejecutar_probar_graph(url: str, ruta_config: Path,
                          token_fn: Callable[[ConfigGraph], str] | None = None) -> int:
    """Código de salida para la CLI: 0 correcto; 1 error de sesión o de Graph; 2 configuración."""
    try:
        config = leer_config_graph(ruta_config)
    except ConfigInvalida as e:  # el mensaje ya viene en español
        print(f"Error: {e}")
        return 2
    try:
        for linea in probar_graph(url, config, token_fn):  # None: obtener_token real
            print(linea)
    except (ErrorAutenticacion, ErrorGraph) as e:
        print(f"Error: {e}")
        return 1
    return 0
