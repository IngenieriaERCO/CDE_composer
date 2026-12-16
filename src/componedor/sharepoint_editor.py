"""SharePoint para el editor (lado del servidor local): sesión, explorar, traer y guardar.

Bloques y tablas (sharepoint_local.py): si el archivo ya está en la carpeta sincronizada (mismo nombre y
tamaño, una sola coincidencia), se usa ese y no se baja nada; si no, se baja a la carpeta LOCAL del equipo
(`%LOCALAPPDATA%/Componedor/sharepoint/bloques` o `/tablas`), nunca a la carpeta de bloques ni a la de
tablas: si son de OneDrive, la copia se subía a SharePoint y quedaba duplicada. Las ortofotos siguen
yendo a la subcarpeta `sharepoint` de su carpeta (pendiente). Nunca se pisa un archivo local distinto:
se guarda con otro nombre («plano (2).dxf»). El navegador solo manda ids de Graph o un enlace pegado;
las carpetas de destino las decide el servidor.
"""

import filecmp
import itertools
import re
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from componedor import graph_cliente as g
from componedor import graph_sharepoint as sp
from componedor import sharepoint_local
from componedor.graph_configuracion import ConfigGraph

EXTENSIONES = {"plano": (".json",), "bloque": (".dxf",), "tabla": (".xlsx",),
               "ortofoto": (".tif", ".tiff")}
COMPLEMENTOS = (".tfw", ".tifw", ".wld", ".prj")  # van al lado de la ortofoto, con su nombre
SUBCARPETA = "sharepoint"
TAMANO_MAXIMO_PLANO = 20 * 1024 * 1024
VIDA_TOKEN_S = 300
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*#%\x00-\x1f]')
_RESERVADOS = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)
_NUMERADO = re.compile(r" \(\d+\)$")
SIN_CONFIG = "componedor.json no tiene la sección «sharepoint»."


class ErrorSharePoint(Exception):
    """Un pedido de SharePoint que no se puede atender (código HTTP y mensaje en español)."""

    def __init__(self, estado_http: int, mensaje: str):
        super().__init__(mensaje)
        self.estado_http = estado_http
        self.mensaje = mensaje


def nombre_seguro(nombre, extensiones: tuple[str, ...]) -> str:
    """El nombre, apto para Windows y SharePoint y con una de las extensiones; si no, 400."""
    limpio = _PROHIBIDOS.sub("_", str(nombre or "")).strip().rstrip(". ")
    if (not limpio.lower().endswith(extensiones) or limpio.startswith(".") or len(limpio) > 180
            or _RESERVADOS.match(limpio)):
        raise ErrorSharePoint(400, f"El archivo «{nombre}» no sirve aquí: se esperaba "
                                   f"{' o '.join(extensiones)}.")
    return limpio


def _libre(ruta: Path) -> Path:
    base = _NUMERADO.sub("", ruta.stem)
    n = 2
    while ruta.exists():
        ruta = ruta.with_name(f"{base} ({n}){ruta.suffix}")
        n += 1
    return ruta


def colocar_sin_pisar(parcial: Path, destino: Path) -> Path:
    """Mueve `parcial` a `destino`; si ya hay uno igual, se usa ese; si es distinto, otro nombre."""
    if destino.is_file() and filecmp.cmp(parcial, destino, shallow=False):
        parcial.unlink()
        return destino
    destino = _libre(destino)
    parcial.rename(destino)
    return destino


def _error(e: Exception) -> ErrorSharePoint:
    nombres = {c.__name__ for c in type(e).__mro__}  # sin importar msal si no está instalado
    if "SesionRequerida" in nombres:
        return ErrorSharePoint(401, str(e))
    codigo = getattr(e, "codigo", None)
    if codigo == 404:
        return ErrorSharePoint(404, "No existe, o su cuenta no tiene permiso sobre esa carpeta.")
    if codigo == 403:
        return ErrorSharePoint(403, "Su cuenta no tiene permiso para eso en SharePoint.")
    if codigo == 409:
        return ErrorSharePoint(409, "Ya existe un archivo con ese nombre en la carpeta.")
    return ErrorSharePoint(400 if codigo == 400 else 502, str(e))


class SharePointEditor:
    def __init__(self, config: ConfigGraph | None, carpetas: dict[str, Path | None] | None = None,
                 token_fn: Callable[[ConfigGraph, bool], str] | None = None):
        self.config = config
        self.carpetas = dict(carpetas or {})
        self._token_fn = token_fn
        self._token: tuple[str, float] | None = None
        self._descargas: dict[str, dict] = {}
        self._numeros = itertools.count(1)
        self._candado = threading.Lock()

    # --- sesión --------------------------------------------------------------------------------

    def _pedir_token(self, interactivo: bool) -> str:
        if self.config is None:
            raise ErrorSharePoint(409, SIN_CONFIG)
        if not interactivo and self._token and time.monotonic() - self._token[1] < VIDA_TOKEN_S:
            return self._token[0]
        try:
            if self._token_fn:
                token = self._token_fn(self.config, interactivo)
            else:
                from componedor.graph_autenticacion import obtener_token
                token = obtener_token(self.config, interactivo=interactivo)
        except ImportError:
            raise ErrorSharePoint(409, "Falta instalar msal y truststore: en la carpeta del "
                                       "programa, pip install -e .") from None
        except Exception as e:  # noqa: BLE001 - sin red, navegador cerrado, etc.
            raise _error(e) from None
        self._token = (token, time.monotonic())
        return token

    def _con_token(self, accion: Callable[[str], object]):
        token = self._pedir_token(False)
        try:
            return accion(token)
        except g.ErrorGraph as e:
            raise _error(e) from None

    def estado(self) -> dict:
        if self.config is None:
            return {"disponible": False, "motivo": SIN_CONFIG, "cuenta": None}
        try:
            cuenta = self._con_token(g.usuario_actual).get("userPrincipalName")
        except ErrorSharePoint as e:
            motivo = None if e.estado_http == 401 else e.mensaje
            return {"disponible": e.estado_http != 409, "motivo": motivo, "cuenta": None}
        return {"disponible": True, "motivo": None, "cuenta": cuenta}

    def entrar(self) -> dict:
        """Abre el navegador para iniciar sesión si no hay una guardada."""
        self._token = None
        self._pedir_token(True)
        return self.estado()

    def salir(self) -> dict:
        """Borra la sesión de este equipo (para entrar con otra cuenta)."""
        self._token = None
        if self.config is not None:
            from componedor.graph_autenticacion import cerrar_sesion
            cerrar_sesion()
        return {"disponible": self.config is not None, "motivo": None, "cuenta": None}

    # --- explorar ------------------------------------------------------------------------------

    def sitios(self, texto=None) -> dict:
        return {"sitios": self._con_token(lambda t: sp.sitios(t, str(texto or "")[:200]))}

    def bibliotecas(self, sitio) -> dict:
        return {"bibliotecas": self._con_token(lambda t: sp.bibliotecas(t, sitio))}

    def carpeta(self, drive, item=None) -> dict:
        entradas = self._con_token(lambda t: sp.hijos(t, drive, item))
        return {"entradas": [e.datos() for e in entradas]}

    def buscar(self, texto, tipo) -> dict:
        extensiones = self._extensiones(tipo)
        entradas = self._con_token(lambda t: sp.buscar(t, str(texto or "")[:200], extensiones))
        return {"entradas": [e.datos() for e in entradas]}

    def enlace(self, url) -> dict:
        if not isinstance(url, str) or not 0 < len(url) <= 2000:
            raise ErrorSharePoint(400, "Falta el enlace.")
        return {"entrada": self._con_token(lambda t: sp.resolver_enlace(t, url)).datos()}

    @staticmethod
    def _extensiones(tipo) -> tuple[str, ...]:
        if tipo not in EXTENSIONES:
            raise ErrorSharePoint(400, "Tipo de archivo desconocido.")
        return EXTENSIONES[tipo]

    # --- traer ---------------------------------------------------------------------------------

    def traer(self, drive, item, tipo, al_terminar: Callable[[Path], dict] | None = None) -> dict:
        """Empieza a traer un archivo en segundo plano. {"descarga": id}."""
        extensiones = self._extensiones(tipo)
        ficha = self._con_token(lambda t: sp.ficha_descarga(t, drive, item))
        nombre = nombre_seguro(ficha["nombre"], extensiones)
        carpeta = sincronizado = None
        if tipo == "plano":
            if ficha["tamano"] > TAMANO_MAXIMO_PLANO:
                raise ErrorSharePoint(413, "El plano es demasiado grande (más de 20 MB).")
        else:
            if self.carpetas.get(tipo) is None:
                raise ErrorSharePoint(409, f"componedor.json no dice dónde guardar: {tipo}.")
            if tipo in sharepoint_local.CARPETAS:
                carpeta = sharepoint_local.carpeta_local(tipo)
                iguales = sharepoint_local.coincidencias(self.carpetas[tipo], nombre, ficha["tamano"])
                sincronizado = iguales[0] if len(iguales) == 1 else None  # varias: no se adivina
            else:
                carpeta = Path(self.carpetas[tipo]) / SUBCARPETA
        with self._candado:
            ident = f"d-{next(self._numeros)}"
            tarea = {"estado": "en_curso", "nombre": nombre, "bytes": 0, "total": ficha["tamano"],
                     "resultado": None, "error": None, "cancelar": False, "reutilizado": sincronizado is not None}
            self._descargas[ident] = tarea
        if sincronizado is not None:
            threading.Thread(target=self._usar, daemon=True, args=(tarea, sincronizado, al_terminar)).start()
            return {"descarga": ident}
        threading.Thread(target=self._bajar, daemon=True,
                         args=(tarea, ident, drive, ficha, carpeta, tipo, al_terminar)).start()
        return {"descarga": ident}

    @staticmethod
    def _usar(tarea, ruta: Path, al_terminar) -> None:
        """El archivo ya estaba en la carpeta sincronizada: se entrega ese, sin bajar nada."""
        try:
            tarea["bytes"] = tarea["total"]
            tarea["resultado"] = al_terminar(ruta) if al_terminar else {}
            tarea["estado"] = "terminada"
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            tarea["error"] = getattr(e, "mensaje", None) or str(e)
            tarea["estado"] = "fallida"

    def _bajar(self, tarea, ident, drive, ficha, carpeta, tipo, al_terminar) -> None:
        try:
            if tipo == "plano":
                self._bajar_plano(tarea, ficha)
                return
            carpeta.mkdir(parents=True, exist_ok=True)
            parcial = carpeta / f".{ident}-{time.time_ns()}.parcial"
            try:
                if not self._descargar(tarea, ficha["url"], parcial):
                    tarea["estado"] = "cancelada"
                    return
                ruta = colocar_sin_pisar(parcial, carpeta / tarea["nombre"])
            finally:
                parcial.unlink(missing_ok=True)
            if tipo == "ortofoto":
                self._complementos(drive, ficha, ruta)
            tarea["resultado"] = al_terminar(ruta) if al_terminar else {}
            tarea["estado"] = "terminada"
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            tarea["error"] = getattr(e, "mensaje", None) or str(e)
            tarea["estado"] = "fallida"

    def _bajar_plano(self, tarea: dict, ficha: dict) -> None:
        """El plano no se guarda en disco: se entrega su texto al editor, como al abrir uno local."""
        with tempfile.TemporaryDirectory() as temporal:
            parcial = Path(temporal) / "plano.json"
            if not self._descargar(tarea, ficha["url"], parcial):
                tarea["estado"] = "cancelada"
                return
            texto = parcial.read_text(encoding="utf-8-sig")
        tarea["resultado"] = {"nombre": tarea["nombre"], "texto": texto}
        tarea["estado"] = "terminada"

    @staticmethod
    def _descargar(tarea: dict, url: str, destino: Path) -> bool:
        return sp.descargar(url, destino, lambda n: tarea.update(bytes=n),
                            lambda: tarea["cancelar"])

    def _complementos(self, drive: str, ficha: dict, ruta: Path) -> None:
        """Los archivos de georreferencia junto a la ortofoto (.tfw, .prj…), si se pueden ver."""
        if not ficha.get("padre"):
            return
        base = Path(ficha["nombre"]).stem.lower()
        try:
            for v in self._con_token(lambda t: sp.hijos(t, drive, ficha["padre"])):
                sufijo = v.nombre.lower().removeprefix(base)
                if v.es_carpeta or sufijo not in COMPLEMENTOS or ruta.with_suffix(sufijo).exists():
                    continue
                dato = self._con_token(lambda t, i=v.id: sp.ficha_descarga(t, drive, i))
                sp.descargar(dato["url"], ruta.with_suffix(sufijo))
        except (ErrorSharePoint, g.ErrorGraph):
            return  # sin permiso sobre la carpeta: el GeoTIFF suele traer su georreferencia

    def descarga(self, ident: str) -> dict:
        tarea = self._descargas.get(ident)
        if tarea is None:
            raise ErrorSharePoint(404, "No existe esa descarga.")
        return {k: v for k, v in tarea.items() if k != "cancelar"}

    def cancelar(self, ident: str) -> dict:
        if ident in self._descargas:
            self._descargas[ident]["cancelar"] = True
        return {}

    # --- guardar -------------------------------------------------------------------------------

    def guardar(self, drive, carpeta, nombre, texto, reemplazar=False) -> dict:
        """Sube un plano.json. 409 si ya existe y no se pidió reemplazar."""
        nombre = nombre_seguro(nombre, EXTENSIONES["plano"])
        if not isinstance(texto, str) or not texto:
            raise ErrorSharePoint(400, "No hay plano para guardar.")
        url = self._con_token(lambda t: sp.subir(t, drive, carpeta, nombre, texto.encode("utf-8"),
                                                 reemplazar is True))
        return {"nombre": nombre, "url": url}
