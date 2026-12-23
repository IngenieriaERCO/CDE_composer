"""SharePoint para el editor (lado del servidor local): sesión, explorar, traer y guardar.

Bloques, tablas e imagen de localización (F5, R1b; v0.0.2): se bajan a la caché de este equipo (cache_sharepoint.py, una copia por id de
Graph, verificada) y el plano los nombra con `sp:` (su ruta desde la raíz de la biblioteca, más su biblioteca
y su id): la misma referencia para cualquier usuario. Nunca a la carpeta de bloques ni a la de tablas, ni se
toma una copia sincronizada con OneDrive. Las ortofotos siguen yendo a la subcarpeta `sharepoint` de su
carpeta (R4). Nunca se pisa un archivo local distinto: se guarda con otro nombre («plano (2).dxf»).

Dónde abre el explorador (carpetas_sharepoint.py): en la carpeta del último bloque (tabla, imagen o notas) que
se abrió; la primera vez, en el último sitio visitado. Se anota al terminar de traer un archivo, con las migas
del explorador si llevan a su carpeta, o con su carpeta si se llegó por la búsqueda o por un enlace.

Abrir un plano versión 12 (R1b-3, preparar_sharepoint.py): `preparar` baja a la caché los `sp:` que falten,
con una consulta `$batch`, y dice cuáles cambiaron, se reemplazaron o faltan. Sus fichas quedan en memoria para
«DXF cambió» (`fichas_para_revisar`).

El navegador solo manda ids de Graph o un enlace pegado; las carpetas de destino las decide el servidor.

Guardar el plano en SharePoint (R2a): sobre el mismo archivo con «If-Match» (412 si alguien lo cambió: el editor
pregunta «Guardar como copia» / «Reemplazar de todos modos» / «Cancelar»), o en una carpeta sin pisar (409).
`propuesta`: dónde abre el explorador al guardar (la carpeta de entregables del proyecto, deducida de los «sp:»
del plano, si existe; si no, la última carpeta donde se guardó). `nombre_libre`: el `_v2`, `_v3`… de la copia.
Sin conexión (503): el editor deja una copia en su carpeta (copia_local_plano.py); no hay cola.

El PDF junto al plano (R2b): `revisar_destino` lee antes las fichas del plano y del PDF de destino (si alguno cambió
o ya existe sin que el editor lo sepa: un solo cuadro para los dos); `subir_pdf` lo sube en segundo plano con una
sesión de subida (graph_subida.py), con su avance en `subida`. Al abrir un plano se lee también la ficha de su PDF
hermano (`origen_pdf`), para subirlo encima con If-Match. La dirección temporal de la sesión nunca sale de aquí.
"""

import filecmp
import itertools
import re
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from componedor import destino_plano, notas_archivo
from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor import graph_sharepoint as sp
from componedor import graph_subida as gs
from componedor import preparar_sharepoint as ps
from componedor.cache_sharepoint import CacheSharePoint, ErrorCache
from componedor.carpetas_sharepoint import CarpetasRecientes
from componedor.carpetas_sharepoint import camino as camino_limpio
from componedor.graph_configuracion import ConfigGraph
from componedor.limites_imagen import MAXIMO_BYTES as MAXIMO_BYTES_IMAGEN
from componedor.limites_imagen import demasiado_grande

EXTENSIONES = {"plano": (".json",), "bloque": (".dxf",), "tabla": (".xlsx",),
              "imagen": (".png", ".jpg", ".jpeg"),  # la de localización (plano versión 13)
              "notas": (".txt",),  # se copian al plano como texto: sin referencia
               "ortofoto": (".tif", ".tiff")}
COMPLEMENTOS = (".tfw", ".tifw", ".wld", ".prj")  # van al lado de la ortofoto, con su nombre
SUBCARPETA = "sharepoint"
TAMANO_MAXIMO_PLANO = 20 * 1024 * 1024
VIDA_TOKEN_S = 300
_PROHIBIDOS = re.compile(r'[<>:"/\\|?*#%\x00-\x1f]')
_RESERVADOS = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)
_NUMERADO = re.compile(r" \(\d+\)$")
SIN_CONFIG = "componedor.json no tiene la sección «sharepoint»."
A_CACHE = ("bloque", "tabla", "imagen", "notas")  # a la caché; el plano los nombra con «sp:» (menos las notas)
SIN_CONEXION = "No hay conexión con SharePoint (sin red, o Microsoft no responde)."
CAMBIO_EN_SHAREPOINT = ("El plano cambió en SharePoint después de abrirlo (otra persona u otro equipo lo "
                        "guardó): no se reemplazó.")
# Tipos de error de red (urllib, requests de msal): sin importar msal ni requests.
_DE_RED = {"SinConexion", "URLError", "ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout",
           "TimeoutError"}
_ETAG = re.compile(r"^[\x20-\x7e]{1,300}$")  # va en una cabecera: nada de saltos de línea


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
    if nombres & _DE_RED:
        return ErrorSharePoint(503, SIN_CONEXION)
    codigo = getattr(e, "codigo", None)
    if codigo == 412:
        return ErrorSharePoint(412, CAMBIO_EN_SHAREPOINT)
    if codigo == 404:
        return ErrorSharePoint(404, "No existe, o su cuenta no tiene permiso sobre esa carpeta.")
    if codigo == 403:
        return ErrorSharePoint(403, "Su cuenta no tiene permiso para eso en SharePoint.")
    if codigo == 409:
        return ErrorSharePoint(409, "Ya existe un archivo con ese nombre en la carpeta.")
    return ErrorSharePoint(400 if codigo == 400 else 502, str(e))


class SharePointEditor:
    def __init__(self, config: ConfigGraph | None, carpetas: dict[str, Path | None] | None = None,
                 token_fn: Callable[[ConfigGraph, bool], str] | None = None, cache: CacheSharePoint | None = None,
                 recientes: CarpetasRecientes | None = None):
        self.config = config
        self.carpetas = dict(carpetas or {})
        self.cache = cache or CacheSharePoint()
        self.recientes = recientes or CarpetasRecientes()
        self._token_fn = token_fn
        self._token: tuple[str, float] | None = None
        self._descargas: dict[str, dict] = {}
        self._subidas: dict[str, dict] = {}
        self.fichas = ps.FichasRecientes()  # las de Graph de los últimos minutos (preparar y «DXF cambió»)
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
            return {"disponible": e.estado_http != 409, "motivo": motivo, "cuenta": None,
                    "sin_conexion": e.estado_http == 503}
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

    # --- dónde abre el explorador (carpetas.json de este equipo) -----------------------------------------

    def inicio(self, tipo) -> dict:
        """{camino}: las migas donde abre el explorador para ese tipo ([] = la lista de sitios)."""
        self._extensiones(tipo)
        return {"camino": self.recientes.inicio(tipo)}

    def _recordar(self, tipo, drive: str, padre: str, en_biblioteca: str, pedido) -> None:
        """Anota la carpeta del archivo que se abrió. Las migas del explorador valen si terminan en esa
        carpeta; si no (búsqueda, enlace), solo la carpeta. Nunca impide abrir el archivo."""
        limpio = camino_limpio(pedido)
        en_raiz = "/" not in en_biblioteca
        if limpio and not (limpio[-1]["drive"] == drive
                           and (limpio[-1]["item"] == padre or (en_raiz and limpio[-1]["item"] is None))):
            limpio = None
        if limpio is None and drive and padre:
            texto = en_biblioteca.rsplit("/", 2)[-2] if not en_raiz else "Biblioteca"
            limpio = [{"clase": "carpeta", "drive": drive, "item": None if en_raiz else padre, "texto": texto}]
        try:
            if limpio:
                self.recientes.recordar(tipo, limpio)
        except OSError:
            pass  # solo se pierde dónde abre la próxima vez

    @staticmethod
    def _extensiones(tipo) -> tuple[str, ...]:
        if tipo not in EXTENSIONES:
            raise ErrorSharePoint(400, "Tipo de archivo desconocido.")
        return EXTENSIONES[tipo]

    # --- traer ---------------------------------------------------------------------------------

    def traer(self, drive, item, tipo, al_terminar: Callable[[Path], dict] | None = None, camino=None) -> dict:
        """Empieza a traer un archivo en segundo plano. {"descarga": id}. `camino`: las migas del explorador."""
        extensiones = self._extensiones(tipo)
        if tipo in A_CACHE:
            return self._traer_a_cache(drive, item, tipo, extensiones, al_terminar, camino)
        ficha = self._con_token(lambda t: sp.ficha_descarga(t, drive, item))
        nombre = nombre_seguro(ficha["nombre"], extensiones)
        carpeta = None
        if tipo == "plano":
            if ficha["tamano"] > TAMANO_MAXIMO_PLANO:
                raise ErrorSharePoint(413, "El plano es demasiado grande (más de 20 MB).")
        else:
            if self.carpetas.get(tipo) is None:
                raise ErrorSharePoint(409, f"componedor.json no dice dónde guardar: {tipo}.")
            carpeta = Path(self.carpetas[tipo]) / SUBCARPETA  # la ortofoto (R4 la llevará a la caché)
        with self._candado:
            ident = f"d-{next(self._numeros)}"
            tarea = {"estado": "en_curso", "nombre": nombre, "bytes": 0, "total": ficha["tamano"],
                     "resultado": None, "error": None, "cancelar": False, "reutilizado": False}
            self._descargas[ident] = tarea
        threading.Thread(target=self._bajar, daemon=True,
                         args=(tarea, ident, drive, ficha, carpeta, tipo, al_terminar, camino)).start()
        return {"descarga": ident}

    def _traer_a_cache(self, drive, item, tipo, extensiones, al_terminar, camino) -> dict:
        """Bloques, tablas e imágenes: a la caché (por id, verificada; si ya está la misma versión, no se baja)."""
        try:
            sp.validar_id(drive, "biblioteca")
            sp.validar_id(item, "archivo")
        except g.ErrorGraph as e:
            raise ErrorSharePoint(400, str(e)) from None
        ficha = self._con_token(lambda t: gl.ficha(t, drive, item))
        if ficha.es_carpeta:
            raise ErrorSharePoint(400, f"«{ficha.nombre}» es una carpeta.")
        nombre = nombre_seguro(ficha.nombre, extensiones)  # otro tipo: 400 antes de bajar nada
        if tipo == "imagen" and (ficha.bytes or 0) > MAXIMO_BYTES_IMAGEN:
            raise ErrorSharePoint(413, demasiado_grande(ficha.nombre, ficha.bytes))
        if tipo == "notas" and (ficha.bytes or 0) > notas_archivo.MAXIMO_BYTES:
            raise ErrorSharePoint(413, notas_archivo.demasiado_grande(ficha.nombre, ficha.bytes))
        with self._candado:
            ident = f"d-{next(self._numeros)}"
            tarea = {"estado": "en_curso", "nombre": nombre, "bytes": 0, "total": ficha.bytes,
                     "resultado": None, "error": None, "cancelar": False, "reutilizado": False}
            self._descargas[ident] = tarea
        threading.Thread(target=self._bajar_a_cache, daemon=True,
                         args=(tarea, ficha, tipo, al_terminar, camino)).start()
        return {"descarga": ident}

    def _bajar_a_cache(self, tarea: dict, ficha: gl.Ficha, tipo: str, al_terminar, camino) -> None:
        try:
            copia = self.cache.traer(
                ficha, lambda: self._con_token(lambda t: gl.url_descarga(t, ficha.drive, ficha.item)),
                lambda n: tarea.update(bytes=n), lambda: tarea["cancelar"],
                ruta_sp=ficha.en_biblioteca or ficha.nombre)
            if tarea["cancelar"]:
                tarea["estado"] = "cancelada"
                return
            tarea["reutilizado"] = not copia.bajada
            tarea["bytes"] = tarea["total"] or tarea["bytes"]
            tarea["resultado"] = al_terminar(copia.ruta) if al_terminar else {}
            self._recordar(tipo, ficha.drive, ficha.padre, ficha.en_biblioteca, camino)
            tarea["estado"] = "terminada"
        except ErrorCache as e:
            tarea["estado"] = "cancelada" if tarea["cancelar"] else "fallida"
            tarea["error"] = str(e)
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            tarea["error"] = getattr(e, "mensaje", None) or str(e)
            tarea["estado"] = "fallida"

    def _bajar(self, tarea, ident, drive, ficha, carpeta, tipo, al_terminar, camino=None) -> None:
        try:
            if tipo == "plano":
                self._bajar_plano(tarea, ficha, camino)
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
            self._recordar_sitio(tipo, camino)
            tarea["estado"] = "terminada"
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            tarea["error"] = getattr(e, "mensaje", None) or str(e)
            tarea["estado"] = "fallida"

    def _recordar_sitio(self, tipo, camino) -> None:
        """Plano u ortofoto: solo el último sitio visitado (sus carpetas no se recuerdan)."""
        try:
            self.recientes.recordar(tipo, camino)
        except OSError:
            pass

    def _bajar_plano(self, tarea: dict, ficha: dict, camino=None) -> None:
        """El plano no se guarda en disco: se entrega su texto al editor, como al abrir uno local."""
        with tempfile.TemporaryDirectory() as temporal:
            parcial = Path(temporal) / "plano.json"
            if not self._descargar(tarea, ficha["url"], parcial):
                tarea["estado"] = "cancelada"
                return
            texto = parcial.read_text(encoding="utf-8-sig")
        # `origen` (R2a): para volver a guardarlo encima con If-Match (id, eTag y su carpeta); `origen_pdf` (R2b): la
        # ficha de su PDF hermano (mismo nombre, .pdf), o None.
        origen = ficha.get("guardado")
        tarea["resultado"] = {"nombre": tarea["nombre"], "texto": texto, "origen": origen,
                              "origen_pdf": self._pdf_hermano(origen)}
        self._recordar_sitio("plano", camino)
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

    # --- abrir un plano versión 12 (R1b-3) --------------------------------------------------------

    def preparar(self, referencias) -> dict:
        """Empieza a poner en la caché los archivos «sp:» de un plano. {"descarga": id}: la tarea dice cuántos
        van (`hechos` de `total`) y, al terminar, `resultado` = {"archivos": [...], "sin_conexion"}."""
        try:
            refs = ps.leer_referencias(referencias)
        except ps.ReferenciaInvalida as e:
            raise ErrorSharePoint(400, str(e)) from None
        with self._candado:
            ident = f"d-{next(self._numeros)}"
            tarea = {"estado": "en_curso", "nombre": "", "bytes": 0, "total": len(refs), "hechos": 0,
                     "resultado": None, "error": None, "cancelar": False, "reutilizado": False}
            self._descargas[ident] = tarea
        threading.Thread(target=self._preparar, args=(tarea, refs), daemon=True).start()
        return {"descarga": ident}

    def _preparar(self, tarea: dict, refs) -> None:
        try:
            tarea["resultado"] = ps.preparar(
                refs, lambda: self._pedir_token(False), self.cache, self.fichas,
                lambda n, nombre: tarea.update(hechos=n, nombre=nombre), lambda: tarea["cancelar"])
            tarea["estado"] = "cancelada" if tarea["cancelar"] else "terminada"
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            tarea["error"] = getattr(e, "mensaje", None) or str(e)
            tarea["estado"] = "fallida"

    def fichas_para_revisar(self, pares) -> dict:
        """Para «DXF cambió»: {(biblioteca, id): Ficha o el motivo por el que no se sabe}."""
        if self.config is None:
            return {p: SIN_CONFIG for p in pares}
        return ps.fichas_para_revisar(list(pares), lambda: self._pedir_token(False), self.fichas)

    # --- guardar -------------------------------------------------------------------------------

    def guardar(self, drive, carpeta, nombre, texto, reemplazar=False, item=None, etag=None, camino=None) -> dict:
        """Sube un plano.json. {nombre, url, origen}: `origen`, para el próximo «Guardar» encima.
        - Sobre el mismo archivo (`item`, el que se abrió o se guardó): con su `etag` («If-Match»); si cambió en
          SharePoint, 412 y no se toca. Con `reemplazar` (y sin eTag): lo reemplaza igual.
        - En la carpeta `carpeta`: sin pisar (409 si ya existe), salvo `reemplazar`.
        `camino`: las migas del explorador; se recuerda la carpeta para el próximo plano."""
        nombre = nombre_seguro(nombre, EXTENSIONES["plano"])
        if not isinstance(texto, str) or not texto:
            raise ErrorSharePoint(400, "No hay plano para guardar.")
        datos = texto.encode("utf-8")
        if item is not None:
            if not isinstance(item, str):
                raise ErrorSharePoint(400, "Archivo de SharePoint no válido.")
            if reemplazar is not True and not (isinstance(etag, str) and _ETAG.match(etag)):
                raise ErrorSharePoint(400, "Falta la versión del archivo (eTag) para guardar encima.")
            version = None if reemplazar is True else etag
            subido = self._con_token(lambda t: sp.subir_sobre(t, drive, item, datos, version))
        else:
            subido = self._con_token(lambda t: sp.subir(t, drive, carpeta, nombre, datos, reemplazar is True))
        url = subido.pop("url", "")
        self._recordar_guardado(subido, camino)
        return {"nombre": subido.get("nombre") or nombre, "url": url, "origen": subido}

    def _recordar_guardado(self, subido: dict, pedido) -> None:
        """La carpeta donde quedó el plano, para proponerla la próxima vez (carpetas.json, «guardar»). Las migas
        del explorador si terminan en esa carpeta; si no, solo la carpeta. Nunca impide guardar."""
        drive, carpeta, en_raiz = subido.get("drive"), subido.get("carpeta"), subido.get("en_raiz")
        limpio = camino_limpio(pedido)
        if limpio and not (limpio[-1]["drive"] == drive
                           and (limpio[-1]["item"] == carpeta or (en_raiz and limpio[-1]["item"] is None))):
            limpio = None
        if limpio is None and drive and carpeta:
            limpio = [{"clase": "carpeta", "drive": drive, "item": None if en_raiz else carpeta,
                       "texto": subido.get("carpeta_texto") or "Biblioteca"}]
        try:
            if limpio:
                self.recientes.recordar("guardar", limpio)
        except OSError:
            pass

    def propuesta(self, referencias) -> dict:
        """Dónde abre el explorador al guardar un plano: {camino, motivo}.
        1. La carpeta de entregables del proyecto (hermana de la de datos, deducida de los «sp:» del plano), si
           existe (no se crea). 2. Si no, la última carpeta donde se guardó un plano. 3. Si no, el último sitio."""
        if self.config is not None and isinstance(referencias, list) and len(referencias) <= 5000:
            hallado = destino_plano.prefijo_proyecto(referencias, self.config.carpeta_datos)
            if hallado:
                drive, prefijo = hallado
                ruta = destino_plano.ruta_entregables(prefijo, self.config.carpeta_entregables)
                try:
                    c = self._con_token(lambda t: sp.carpeta_por_ruta(t, drive, ruta))
                except (ErrorSharePoint, g.ErrorGraph):
                    c = None  # sin permiso o sin red: se propone la última carpeta
                if c:
                    padre = {"clase": "carpeta", "drive": drive, "item": None if c["padre_en_raiz"] else c["padre"],
                             "texto": c["padre_texto"] or "Biblioteca"}
                    entregables = {"clase": "carpeta", "drive": drive, "item": c["id"], "texto": c["nombre"]}
                    camino = camino_limpio([padre, entregables])
                    if camino:
                        return {"camino": camino, "motivo": "entregables"}
        return {"camino": self.recientes.inicio("guardar"), "motivo": "reciente"}

    def nombre_libre(self, drive, carpeta, nombre, con_pdf=False) -> dict:
        """«Guardar como copia»: {nombre}, el primer `<nombre>_vN.json` que no está en esa carpeta (con `con_pdf`,
        tampoco su .pdf: los dos van con el mismo nombre nuevo). De un PDF solo, `<nombre>_vN.pdf`."""
        nombre = nombre_seguro(nombre, (".json", ".pdf"))
        item = None if carpeta in (None, "root") else carpeta
        entradas = self._con_token(lambda t: sp.hijos(t, drive, item))
        return {"nombre": destino_plano.siguiente_libre(nombre, [e.nombre for e in entradas], con_pdf is True)}

    # --- el PDF junto al plano (R2b) ---------------------------------------------------------------

    def _pdf_hermano(self, origen: dict | None) -> dict | None:
        """La ficha del PDF con el nombre del plano en su carpeta, o None (no está, o no se pudo leer)."""
        if not origen or not origen.get("drive") or not origen.get("nombre"):
            return None
        try:
            return self._con_token(lambda t: sp.ficha_en_carpeta(
                t, origen["drive"], origen.get("carpeta") or "root", destino_plano.nombre_pdf(origen["nombre"])))
        except (ErrorSharePoint, g.ErrorGraph):
            return None

    def revisar_destino(self, drive, carpeta, archivos) -> dict:
        """Antes de subir el plano y su PDF: {conflictos: [nombres]}, los que ya están en la carpeta con otra versión
        que la que conoce el editor (`etag`; None = no conoce ninguna). Solo lee."""
        if not isinstance(archivos, list) or not 0 < len(archivos) <= 2:
            raise ErrorSharePoint(400, "Se esperaban el plano y, si va, su PDF.")
        conflictos = []
        for a in archivos:
            if not isinstance(a, dict):
                raise ErrorSharePoint(400, "Se esperaban el plano y, si va, su PDF.")
            nombre = nombre_seguro(a.get("nombre"), (".json", ".pdf"))
            conocido = a.get("etag") if isinstance(a.get("etag"), str) else None
            hoy = self._con_token(lambda t, n=nombre: sp.ficha_en_carpeta(t, drive, carpeta or "root", n))
            if hoy is not None and hoy.get("etag") != conocido:
                conflictos.append(nombre)
        return {"conflictos": conflictos}

    def subir_pdf(self, ruta: Path, drive, carpeta, nombre, item=None, etag=None, reemplazar=False) -> dict:
        """Empieza a subir el PDF en segundo plano: {"subida": id}. Encima de `item` con su `etag` (If-Match), o en la
        carpeta sin pisar (salvo `reemplazar`). El avance y el final, en `subida(id)`."""
        nombre = nombre_seguro(nombre, (".pdf",))
        try:
            sp.validar_id(drive, "biblioteca")
            if item is not None:
                sp.validar_id(item, "archivo")
            elif carpeta not in (None, "root"):
                sp.validar_id(carpeta, "carpeta")
        except g.ErrorGraph as e:
            raise ErrorSharePoint(400, str(e)) from None
        if item is not None and reemplazar is not True and not (isinstance(etag, str) and _ETAG.match(etag)):
            raise ErrorSharePoint(400, "Falta la versión del PDF (eTag) para subirlo encima.")
        ruta = Path(ruta)
        with self._candado:
            ident = f"s-{next(self._numeros)}"
            tarea = {"estado": "en_curso", "nombre": nombre, "bytes": 0, "total": ruta.stat().st_size,
                     "resultado": None, "error": None, "codigo": None}
            self._subidas[ident] = tarea
        version = None if reemplazar is True else etag
        threading.Thread(target=self._subir_pdf, daemon=True,
                         args=(tarea, ruta, drive, carpeta, nombre, item, version, reemplazar is True)).start()
        return {"subida": ident}

    def _subir_pdf(self, tarea, ruta, drive, carpeta, nombre, item, etag, reemplazar) -> None:
        try:
            token = self._pedir_token(False)
            direccion = gs.crear_sesion(token, drive, carpeta, nombre, item, etag, reemplazar)
            ficha = gs.subir_en_partes(direccion, ruta, drive, lambda b, total: tarea.update(bytes=b))
            del direccion  # temporal: no se guarda en ningún lado
            tarea["resultado"] = {"nombre": ficha.get("nombre") or nombre, "origen": ficha}
            tarea["estado"] = "terminada"
        except Exception as e:  # noqa: BLE001 - se informa al editor, no tumba el servidor
            codigo = getattr(e, "codigo", None) if isinstance(e, g.ErrorGraph) else getattr(e, "estado_http", None)
            sin_red = isinstance(e, g.SinConexion) or (isinstance(e, ErrorSharePoint) and e.estado_http == 503)
            if sin_red:
                codigo = 503
            tarea["codigo"] = codigo
            tarea["error"] = ("Se cortó la conexión con SharePoint: el PDF no se subió." if sin_red else {
                412: f"El PDF «{nombre}» cambió en SharePoint: no se reemplazó.",
                409: f"Ya existe «{nombre}» en esa carpeta.",
            }.get(codigo)) or (getattr(e, "mensaje", None) or str(e))
            tarea["estado"] = "fallida"

    def subida(self, ident) -> dict:
        """{estado, nombre, bytes, total, resultado, error, codigo} de una subida del PDF."""
        tarea = self._subidas.get(ident) if isinstance(ident, str) else None
        if tarea is None:
            raise ErrorSharePoint(404, "No existe esa subida.")
        return dict(tarea)
