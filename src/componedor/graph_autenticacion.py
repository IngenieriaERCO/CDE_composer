"""Inicio de sesión de la persona con Microsoft Entra (cliente público, flujo interactivo).

La primera vez se abre el navegador para iniciar sesión con la cuenta corporativa. Los tokens
se guardan en una caché por usuario de Windows, FUERA del repositorio:
%LOCALAPPDATA%\\Componedor\\graph_cache.json. Las siguientes veces se renuevan en silencio.
"""

import os
from pathlib import Path

import msal
import truststore

from componedor.graph_configuracion import ConfigGraph


class ErrorAutenticacion(Exception):
    """No se pudo obtener el token (cancelado, sin permiso, error de Entra)."""


def ruta_cache_predeterminada() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Componedor" / "graph_cache.json"


def usar_almacen_de_windows() -> None:
    """Que Python confíe en los certificados de Windows, no solo en los de `certifi`.

    En ERCO el filtro Netskope vuelve a firmar el tráfico HTTPS con su propia CA, que TI instala en
    Windows pero que `certifi` (el paquete de `requests`/`msal`) no trae: sin esto, el inicio de
    sesión falla con «CERTIFICATE_VERIFY_FAILED». La verificación sigue activa. Se puede llamar
    varias veces."""
    truststore.inject_into_ssl()


def obtener_token(config: ConfigGraph, ruta_cache: Path | None = None) -> str:
    """Devuelve un access token de Microsoft Graph para la persona que usa la app."""
    usar_almacen_de_windows()
    ruta = ruta_cache or ruta_cache_predeterminada()
    cache = msal.SerializableTokenCache()
    if ruta.is_file():
        cache.deserialize(ruta.read_text(encoding="utf-8"))
    app = msal.PublicClientApplication(config.cliente_id, authority=config.autoridad,
                                       token_cache=cache)
    resultado = None
    cuentas = app.get_accounts()
    if cuentas:
        resultado = app.acquire_token_silent(config.ambitos, account=cuentas[0])
    if not resultado or "access_token" not in resultado:
        resultado = app.acquire_token_interactive(scopes=config.ambitos)
    if cache.has_state_changed:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(cache.serialize(), encoding="utf-8")
    if "access_token" not in resultado:
        detalle = resultado.get("error_description") or resultado.get("error") or "sin detalle"
        raise ErrorAutenticacion(f"No se pudo iniciar sesión en Microsoft: {detalle}")
    return resultado["access_token"]
