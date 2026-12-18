"""La sección "sharepoint" de componedor.json: la app registrada en Microsoft Entra (ERCO).

    "sharepoint": {
      "cliente_id": "<Id. de aplicación (cliente)>",   (obligatorio: GUID de la app)
      "tenant_id":  "<Id. de directorio (inquilino)>", (obligatorio: GUID del inquilino)
      "permisos":   ["Sites.ReadWrite.All", "User.Read"] (opcional: permisos delegados de
                                                          Microsoft Graph; estos por defecto)
      "carpeta_datos":       "01_Project_Data"  (opcional; F5 R2a: la carpeta de datos del proyecto)
      "carpeta_entregables": "02_Entregables"   (opcional; su hermana, adónde se propone guardar el plano)
    }

No hay secreto: la app es de escritorio (cliente público) y cada persona inicia sesión con su
cuenta. Los ajustes sirven para todos los equipos, así que van en componedor.json.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from componedor.configuracion import ConfigInvalida, _leer_json

PERMISOS_POR_DEFECTO = ("Sites.ReadWrite.All", "User.Read")
CARPETA_DATOS = "01_Project_Data"
CARPETA_ENTREGABLES = "02_Entregables"
CLAVES = ("cliente_id", "tenant_id", "permisos", "carpeta_datos", "carpeta_entregables")
_NOMBRE_CARPETA = re.compile(r'^[^\\/:*?"<>|#%\x00-\x1f]{1,120}$')
GRAPH_AMBITO = "https://graph.microsoft.com/"
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_PERMISO = re.compile(r"^[A-Za-z][A-Za-z0-9._]*$")
# Los scopes que MSAL agrega solo; pedirlos a mano da error.
_RESERVADOS = {"openid", "profile", "offline_access"}


@dataclass(frozen=True)
class ConfigGraph:
    cliente_id: str
    tenant_id: str
    permisos: tuple[str, ...] = PERMISOS_POR_DEFECTO
    carpeta_datos: str = CARPETA_DATOS
    carpeta_entregables: str = CARPETA_ENTREGABLES

    @property
    def autoridad(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}"

    @property
    def ambitos(self) -> list[str]:
        return [GRAPH_AMBITO + p for p in self.permisos]


def leer_config_graph(ruta: Path | str) -> ConfigGraph:
    """Lee la sección "sharepoint" (y su ajuste de equipo, si lo hay). Error claro si falta."""
    ruta = Path(ruta)
    seccion = _leer_json(ruta).get("sharepoint")
    if seccion is None:
        raise ConfigInvalida(f"'{ruta}' no tiene la sección \"sharepoint\" "
                             "(Client ID y Tenant ID de la app en Microsoft Entra).")
    if not isinstance(seccion, dict):
        raise ConfigInvalida("\"sharepoint\" debe ser un objeto {...}.")
    problemas = [f"sharepoint.{clave}: clave desconocida (se admiten {', '.join(CLAVES)})."
                 for clave in sorted(set(seccion) - set(CLAVES))]
    cliente = seccion.get("cliente_id")
    tenant = seccion.get("tenant_id")
    if not isinstance(cliente, str) or not _GUID.match(cliente):
        problemas.append("sharepoint.cliente_id: se esperaba el GUID de la app.")
    if not isinstance(tenant, str) or not _GUID.match(tenant):
        problemas.append("sharepoint.tenant_id: se esperaba el GUID del inquilino.")
    permisos = seccion.get("permisos", list(PERMISOS_POR_DEFECTO))
    if (not isinstance(permisos, list) or not permisos
            or not all(isinstance(p, str) and _PERMISO.match(p) for p in permisos)):
        problemas.append("sharepoint.permisos: se esperaba una lista de nombres, p. ej. "
                         "[\"Sites.ReadWrite.All\"].")
    elif _RESERVADOS & set(permisos):
        problemas.append("sharepoint.permisos: no incluya openid, profile ni offline_access "
                         "(MSAL los agrega solo).")
    carpetas = {}
    for clave, defecto in (("carpeta_datos", CARPETA_DATOS), ("carpeta_entregables", CARPETA_ENTREGABLES)):
        valor = seccion.get(clave, defecto)
        if (not isinstance(valor, str) or not _NOMBRE_CARPETA.match(valor) or valor != valor.strip()
                or valor in (".", "..")):
            problemas.append(f"sharepoint.{clave}: se esperaba el nombre de UNA carpeta (sin «/»), "
                             f"p. ej. \"{defecto}\".")
        carpetas[clave] = valor
    if problemas:
        raise ConfigInvalida("Configuración de SharePoint incorrecta:\n- " + "\n- ".join(problemas))
    return ConfigGraph(cliente, tenant, tuple(permisos), carpetas["carpeta_datos"], carpetas["carpeta_entregables"])


def leer_config_graph_opcional(ruta: Path | str) -> ConfigGraph | None:
    """Como `leer_config_graph`, pero None si componedor.json no tiene la sección."""
    if _leer_json(Path(ruta)).get("sharepoint") is None:
        return None
    return leer_config_graph(ruta)
