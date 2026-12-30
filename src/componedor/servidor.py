"""Servidor local del editor (`componedor servidor`): solo 127.0.0.1, con token.

Entrega el mismo `editor.html` de siempre y una API pequeña para «Cargar DXF». El editor
abierto con doble clic (file://) sigue funcionando sin servidor; con servidor se abre en
`http://127.0.0.1:<puerto>/?t=<token>`, el mismo origen que la API (sin CORS).

Controles de cada pedido (`motivo_rechazo`), en este orden:

1. `Host` debe ser exactamente `127.0.0.1:<puerto>` (otra página no puede usarlo con un
   nombre que apunte a 127.0.0.1: «DNS rebinding»).
2. La ruta debe existir (lo demás, 404).
3. Token: en la página, `?t=<token>`; en la API, la cabecera `X-Componedor-Token`.
4. `Origin`, si viene, debe ser el propio; en un POST es obligatorio. `Sec-Fetch-Site`, si
   viene, debe ser `same-origin` (o `none`: la barra de direcciones, solo para la página).
5. POST: cuerpo JSON (`Content-Type: application/json`) de hasta 64 KB.

Ninguna ruta entrega archivos del disco salvo editor.html, el PNG de una vista previa
terminada (y solo si está dentro de la carpeta de vistas previas del trabajador: lo comprueba
`aplicacion_editor`) y el PNG de una vista previa de la ortofoto (hecho en memoria); ninguna
recibe rutas ni opciones para el comando del exportador. Lo único que el editor manda en un
cuerpo es el `ref` de un bloque de la carpeta ya cargada; para «Exportar», la lista de bloques
del plano (id, handle, sha256, escala, centro): la carpeta de salida y los nombres de paquete
los decide el servidor; para la vista previa de una zona del Model Space, números y nombres de
capa (zona, vista, capas o excluir, escala); para exportar una zona, lo mismo más su nombre
y su centro en la hoja (la carpeta y el nombre del paquete los decide el servidor); para «Agregar
bloque», nada (lo elige el cuadro nativo, solo dentro de carpeta_bloques) o el SHA-256 de un
bloque de esa carpeta; y para la vista previa de la ortofoto, números y códigos EPSG (la caja
CAD de un detalle, mm por unidad, sistemas): la ortofoto la eligió el cuadro nativo.

«Componer PDF» (`/api/componer...`, componer_editor): el editor manda el texto del plano, un nombre
(se limpia: sin carpetas) y el número de hoja; la carpeta del PDF es la de resultados de
componedor.json u otra elegida en un cuadro de Windows que abre el servidor (el editor solo manda su id) y «Abrir PDF» / «Abrir carpeta» solo abren el PDF de esa tarea.

SharePoint (`/api/sharepoint/...`, sharepoint_editor): el editor manda ids de Microsoft Graph, un
texto de búsqueda o un enlace de SharePoint, y para guardar, el nombre y el texto del plano.
Las carpetas locales donde se descarga las decide el servidor. El token de Microsoft nunca
llega al navegador.
"""

import json
import re
import secrets
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from componedor import copia_local_plano, copias_plano
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.localizacion_editor import ErrorLocalizacion
from componedor.notas_editor import ErrorNotas
from componedor.ortofoto_editor import ErrorOrtofoto
from componedor.sharepoint_editor import ErrorSharePoint

HOST = "127.0.0.1"
CABECERA_TOKEN = "X-Componedor-Token"
LIMITE_CUERPO = 64 * 1024
# La copia automática manda el plano entero como texto: un proyecto con varias hojas, notas y
# tablas pasa de 64 KB (uno real pesaba 75 KB y el servidor lo rechazaba con 413 en silencio).
LIMITE_PLANO = 5 * 1024 * 1024
RUTAS_CON_PLANO = ("/api/autoguardado/guardar", "/api/simbolos/hoja", "/api/sharepoint/guardar",
                   "/api/componer", "/api/dxf/revisar", "/api/sharepoint/preparar", "/api/plano/copia_v12",
                   "/api/plano/copia_local", "/api/sharepoint/propuesta")
# Lo que se lee y descarta de un pedido rechazado (`_descartar_cuerpo`).
TOPE_DESCARTE = 1024 * 1024
ESPERA_DESCARTE_S = 1.0
RUTA_TAREA = re.compile(r"^/api/tareas/(t-\d+)$")
RUTA_CANCELAR = re.compile(r"^/api/tareas/(t-\d+)/cancelar$")
RUTA_PNG = re.compile(r"^/api/previas/(t-\d+)$")
RUTA_PNG_ORTOFOTO = re.compile(r"^/api/ortofoto/previas/(o-\d+)$")
RUTA_PNG_TABLA = re.compile(r"^/api/tablas/previa/(x-\d+)$")
RUTA_DESCARGA = re.compile(r"^/api/sharepoint/descargas/(d-\d+)$")
RUTA_CANCELAR_DESCARGA = re.compile(r"^/api/sharepoint/descargas/(d-\d+)/cancelar$")
RUTA_SUBIDA = re.compile(r"^/api/sharepoint/subidas/(s-\d+)$")  # R2b: el avance de la subida del PDF
# «Componer PDF» (componer_editor.py): la foto de la tarea y lo que se le puede pedir.
RUTA_COMPOSICION = re.compile(r"^/api/componer/(c-\d+)$")
RUTA_ACCION_COMPOSICION = re.compile(r"^/api/componer/(c-\d+)/(cancelar|abrir|nombre)$")
RUTAS_GET = ("/", "/api/estado", "/api/exportados", "/api/ortofoto", "/api/localizacion",
              "/api/localizacion/imagen", "/api/estilos", "/api/autoguardados",
              "/api/personas", "/api/tablas", "/api/simbolos", "/api/sharepoint/estado", "/api/componer/resultados")
RUTAS_POST = ("/api/dxf/elegir", "/api/dxf/recargar", "/api/dxf/revisar", "/api/previa", "/api/previa/zona",
              "/api/exportar", "/api/exportar/zona",
              "/api/bloque/elegir", "/api/bloque/abrir", "/api/personas/matricula", "/api/plano/copia_v12", "/api/plano/copia_local", "/api/tablas/abrir", "/api/tablas/excel", "/api/tablas/vista",
              "/api/trabajador/reiniciar", "/api/trabajador/detener", "/api/latido",
              "/api/ortofoto/elegir", "/api/ortofoto/abrir", "/api/ortofoto/quitar", "/api/ortofoto/previa",
              "/api/localizacion/elegir", "/api/localizacion/sharepoint", "/api/notas/elegir",
              "/api/localizacion/sharepoint/imagen", "/api/simbolos/hoja", "/api/simbolos/guardar",
              "/api/planos/leer", "/api/hojas", "/api/autoguardado/guardar", "/api/autoguardado/leer", "/api/autoguardado/borrar",
              "/api/componer", "/api/componer/nombre", "/api/componer/carpeta",
              *(f"/api/sharepoint/{a}" for a in ("entrar", "salir", "sitios", "bibliotecas",
                                                  "carpeta", "buscar", "enlace", "traer",
                                                  "guardar", "inicio", "preparar", "propuesta",
                                                  "nombre_libre", "revisar_destino", "subir_pdf")))


def limite_cuerpo(ruta: str) -> int:
    """Bytes máximos del cuerpo de un POST a `ruta`: 5 MB si lleva un plano; 64 KB el resto."""
    return LIMITE_PLANO if ruta in RUTAS_CON_PLANO else LIMITE_CUERPO


def _tamano(n: int) -> str:
    """«75 KB», «5,3 MB» (para los avisos)."""
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB".replace(".", ",").replace(",0 MB", " MB")
    return f"{-(-n // 1024)} KB"


def ruta_conocida(metodo: str, ruta: str) -> bool:
    if metodo == "GET":
        return ruta in RUTAS_GET or bool(RUTA_TAREA.match(ruta) or RUTA_PNG.match(ruta)
                                         or RUTA_PNG_ORTOFOTO.match(ruta) or RUTA_PNG_TABLA.match(ruta)
                                         or RUTA_DESCARGA.match(ruta) or RUTA_COMPOSICION.match(ruta)
                                         or RUTA_SUBIDA.match(ruta))
    if metodo == "POST":
        return ruta in RUTAS_POST or bool(RUTA_CANCELAR.match(ruta)
                                          or RUTA_CANCELAR_DESCARGA.match(ruta)
                                          or RUTA_ACCION_COMPOSICION.match(ruta))
    return False


def motivo_rechazo(metodo: str, url: str, cabeceras, token: str, puerto: int
                   ) -> tuple[int, str] | None:
    """(código HTTP, motivo) si el pedido no se atiende; None si pasa todos los controles."""
    if cabeceras.get("Host") != f"{HOST}:{puerto}":
        return 403, "Host no permitido."
    partes = urlsplit(url)
    if not ruta_conocida(metodo, partes.path):
        return 404, "No existe."
    pagina = partes.path == "/"
    if pagina:
        dado = (parse_qs(partes.query).get("t") or [""])[0]
    else:
        dado = cabeceras.get(CABECERA_TOKEN) or ""
    if not secrets.compare_digest(dado.encode(), token.encode()):
        return 403, "Falta el token o no es el de este servidor."
    origen = cabeceras.get("Origin")
    if origen is not None and origen != f"http://{HOST}:{puerto}":
        return 403, "Origen no permitido."
    if metodo == "POST" and origen is None:
        return 403, "Falta la cabecera Origin."
    sitio = cabeceras.get("Sec-Fetch-Site")
    if sitio is not None and sitio != "same-origin" and not (pagina and sitio == "none"):
        return 403, "Pedido desde otro sitio."
    if metodo == "POST":
        if not (cabeceras.get("Content-Type") or "").startswith("application/json"):
            return 415, "Se esperaba un cuerpo JSON."
        try:
            largo = int(cabeceras.get("Content-Length") or 0)
        except ValueError:
            return 400, "Content-Length inválido."
        limite = limite_cuerpo(partes.path)
        if largo > limite:
            return 413, f"Envío demasiado grande: {_tamano(largo)} (el límite es {_tamano(limite)})."
    return None


class ServidorEditor:
    """El servidor HTTP en un hilo. `url` lleva el token (para abrir el navegador)."""

    def __init__(self, app: AplicacionEditor, puerto: int = 0, token: str | None = None,
                 registro: Path | None = None):
        self.app = app
        self.token = token or secrets.token_urlsafe(32)
        self.registro = registro
        self._parar = threading.Event()
        self._http = ThreadingHTTPServer((HOST, puerto), _manejador(self))
        self._http.daemon_threads = True
        self.puerto = self._http.server_address[1]
        self._hilo: threading.Thread | None = None

    @property
    def origen(self) -> str:
        return f"http://{HOST}:{self.puerto}"

    @property
    def url(self) -> str:
        return f"{self.origen}/?t={self.token}"

    def iniciar(self) -> None:
        self._hilo = threading.Thread(target=self._http.serve_forever, name="servidor-editor",
                                      daemon=True)
        self._hilo.start()

    def esperar(self, inactividad_s: float | None, cada_s: float = 1.0) -> str:
        """Bloquea hasta `detener()` o hasta `inactividad_s` sin latidos del editor.
        Devuelve por qué terminó ("detenido" o "inactividad")."""
        while not self._parar.wait(cada_s):
            if (inactividad_s is not None
                    and time.monotonic() - self.app.ultimo_latido > inactividad_s):
                return "inactividad"
        return "detenido"

    def detener(self) -> None:
        self._parar.set()
        self._http.shutdown()
        self._http.server_close()

    def anotar(self, texto: str) -> None:
        if self.registro is None:
            return
        try:
            self.registro.parent.mkdir(parents=True, exist_ok=True)
            with open(self.registro, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {texto}\n")
        except OSError:
            pass


def _manejador(servidor: ServidorEditor):
    class Manejador(BaseHTTPRequestHandler):
        server_version = "Componedor"
        sys_version = ""

        def log_message(self, formato, *args):  # al registro, sin el token
            servidor.anotar(re.sub(r"t=[^ &\"]+", "t=***", formato % args))

        def do_GET(self):
            self._atender("GET")

        def do_POST(self):
            self._atender("POST")

        def do_PUT(self):
            self._descartar_cuerpo()
            self._responder(405, {"error": "Método no permitido."})

        do_DELETE = do_PATCH = do_PUT

        def _descartar_cuerpo(self) -> None:
            """Lee y descarta el cuerpo de un pedido rechazado. Si se cierra con algo sin leer,
            Windows puede cortar la conexión antes de que llegue la respuesta. Con tope de tamaño
            y de tiempo: un cuerpo enorme, o anunciado y que no llega, no retiene el hilo."""
            try:
                falta = min(int(self.headers.get("Content-Length") or 0), TOPE_DESCARTE)
            except ValueError:
                return
            fin = time.monotonic() + ESPERA_DESCARTE_S
            try:
                while falta > 0 and (queda := fin - time.monotonic()) > 0:
                    self.connection.settimeout(queda)
                    leido = self.rfile.read1(min(falta, 64 * 1024))
                    if not leido:
                        break
                    falta -= len(leido)
            except OSError:
                pass  # se cortó o no llegó a tiempo: se responde igual
            finally:
                self.connection.settimeout(None)

        def _atender(self, metodo: str) -> None:
            rechazo = motivo_rechazo(metodo, self.path, self.headers, servidor.token,
                                     servidor.puerto)
            if rechazo is not None:
                self._descartar_cuerpo()
                self._responder(rechazo[0], {"error": rechazo[1]})
                return
            ruta = urlsplit(self.path).path
            if ruta != "/":
                servidor.app.latido()  # todo pedido de la API cuenta como señal del editor
            try:
                cuerpo = {}
                if metodo == "POST":
                    largo = int(self.headers.get("Content-Length") or 0)
                    crudo = self.rfile.read(largo) if largo else b"{}"
                    try:
                        cuerpo = json.loads(crudo.decode("utf-8") or "{}")
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        cuerpo = None
                    if not isinstance(cuerpo, dict):
                        self._responder(400, {"error": "El cuerpo no es un objeto JSON."})
                        return
                if ruta == "/":
                    self._pagina()
                    return
                if m := RUTA_PNG.match(ruta):
                    self._enviar(200, servidor.app.png_previa(m.group(1)), "image/png")
                    return
                if m := RUTA_PNG_ORTOFOTO.match(ruta):
                    self._enviar(200, servidor.app.ortofoto.png(m.group(1)), "image/png")
                    return
                if m := RUTA_PNG_TABLA.match(ruta):
                    self._enviar(200, servidor.app.tablas.png(m.group(1)), "image/png")
                    return
                if ruta == "/api/localizacion/imagen":
                    self._enviar(200, *servidor.app.localizacion.imagen())
                    return
                if ruta == "/api/localizacion/sharepoint/imagen":  # por sus ids de Graph, de la caché
                    self._enviar(200, *servidor.app.localizacion.imagen_sp(cuerpo.get("drive"), cuerpo.get("item")))
                    return
                self._responder(200, self._api(metodo, ruta, cuerpo))
            except (ErrorAplicacion, ErrorOrtofoto, ErrorLocalizacion, ErrorNotas, ErrorSharePoint) as e:
                self._responder(e.estado_http, {"error": e.mensaje})
            except Exception as e:  # noqa: BLE001 - un pedido no tumba el servidor
                servidor.anotar(f"error interno en {metodo} {ruta}: {e!r}")
                self._responder(500, {"error": f"Error interno del servidor: {e}"})

        def _api(self, metodo: str, ruta: str, cuerpo: dict) -> dict:
            app = servidor.app
            if ruta.startswith("/api/sharepoint/"):
                return self._sharepoint(ruta, cuerpo)
            if ruta.startswith("/api/componer"):
                return self._componer(metodo, ruta, cuerpo)
            if metodo == "GET" and ruta == "/api/estado":
                return app.estado()
            if metodo == "GET" and ruta == "/api/exportados":
                return app.exportados()
            if metodo == "GET" and ruta == "/api/estilos":
                return app.estilos()
            if metodo == "GET" and (m := RUTA_TAREA.match(ruta)):
                return app.tarea(m.group(1))
            if ruta == "/api/dxf/elegir":
                return app.elegir_y_cargar(cuerpo.get("estilo"))
            if ruta == "/api/dxf/recargar":
                return app.recargar(cuerpo.get("estilo"))
            if ruta == "/api/dxf/revisar":  # F2, etapa 2: ¿cambió el DXF de algún detalle?
                return app.revisar_dxf(cuerpo.get("plano"))
            if ruta == "/api/previa":
                return app.pedir_previa(cuerpo.get("ref"), cuerpo.get("estilo"))
            if ruta == "/api/previa/zona":
                return app.pedir_previa_zona(
                    cuerpo.get("zona"), cuerpo.get("vista"), cuerpo.get("capas"),
                    cuerpo.get("excluir"), cuerpo.get("escala"), cuerpo.get("estilo"),
                    cuerpo.get("sha256"))
            if ruta == "/api/exportar/zona":
                return app.exportar_zona(
                    cuerpo.get("zona"), cuerpo.get("capas"), cuerpo.get("excluir"),
                    cuerpo.get("escala"), cuerpo.get("nombre"), cuerpo.get("centro_mm"),
                    cuerpo.get("estilo"), cuerpo.get("sha256"), cuerpo.get("ventana"))
            if metodo == "GET" and ruta == "/api/personas":
                return app.personas()
            if metodo == "GET" and ruta == "/api/tablas":
                return app.tablas.listar()
            if ruta == "/api/tablas/vista":
                return app.tablas.vista_hoja(cuerpo.get("archivo"), cuerpo.get("hoja"), cuerpo.get("sha256"))
            if ruta == "/api/tablas/abrir":
                return app.tablas.abrir(cuerpo.get("archivo"), cuerpo.get("hoja"), cuerpo.get("rango"),
                                        cuerpo.get("sha256"))
            if ruta == "/api/tablas/excel":  # tarda (abre Excel): va en su hilo, como cada pedido
                return app.tablas.convertir(cuerpo.get("archivo"), cuerpo.get("hoja"), cuerpo.get("rango"),
                                            cuerpo.get("sha256"))
            if ruta == "/api/personas/matricula":
                return app.matricula(cuerpo.get("nombre"))
            if ruta == "/api/plano/copia_v12":  # el plano de antes, al pasar a la versión 12, 13 o 14
                try:
                    return copias_plano.guardar_copia(cuerpo.get("nombre"), cuerpo.get("texto"),
                                                      version=cuerpo.get("version", 12))
                except copias_plano.CopiaInvalida as e:
                    raise ErrorAplicacion(400, str(e)) from None
                except OSError as e:
                    raise ErrorAplicacion(500, f"No se pudo guardar la copia del plano de antes: {e.strerror or e}") from None
            if ruta == "/api/plano/copia_local":  # «Guardar ▸ SharePoint» sin conexión (F5, R2a)
                try:
                    return copia_local_plano.guardar_en_carpeta(app.ruta_html.parent, cuerpo.get("nombre"),
                                                                cuerpo.get("texto"))
                except OSError as e:
                    raise ErrorAplicacion(500, f"No se pudo guardar el plano en este equipo: {e.strerror or e}") from None
            if ruta == "/api/bloque/elegir":
                return app.elegir_bloque(cuerpo.get("estilo"))
            if ruta == "/api/bloque/abrir":
                return app.abrir_bloque(cuerpo.get("sha256"), cuerpo.get("estilo"), cuerpo.get("actual"))
            if ruta == "/api/exportar":
                return app.exportar(cuerpo.get("bloques"), cuerpo.get("estilo"))
            if ruta == "/api/trabajador/detener":
                return app.detener()
            if ruta == "/api/trabajador/reiniciar":
                return app.reiniciar()
            if ruta == "/api/latido":
                return app.latido()
            if ruta == "/api/ortofoto":
                return {"ortofoto": app.ortofoto.estado()}
            if ruta == "/api/ortofoto/elegir":
                return app.ortofoto.elegir(cuerpo.get("archivo_plano"))
            if ruta == "/api/ortofoto/abrir":
                return app.ortofoto.abrir(cuerpo.get("archivo_plano"), cuerpo.get("bytes"),
                                          cuerpo.get("modificado"))
            if ruta == "/api/ortofoto/quitar":
                return app.ortofoto.quitar()
            if ruta == "/api/ortofoto/previa":
                return app.ortofoto.previa(cuerpo)
            if ruta == "/api/localizacion":
                return {"localizacion": app.localizacion.estado()}
            if ruta == "/api/localizacion/elegir":
                return app.localizacion.elegir(cuerpo.get("archivo_plano"))
            if ruta == "/api/localizacion/sharepoint":  # la de una hoja (plano versión 13)
                return app.localizacion.abrir_sp(cuerpo.get("drive"), cuerpo.get("item"))
            if ruta == "/api/notas/elegir":  # el .txt lo elige el cuadro nativo: el editor no manda nada
                return app.notas.elegir()
            # Símbolo de convenciones sacado de la hoja.
            if metodo == "GET" and ruta == "/api/simbolos":
                return app.biblioteca_simbolos()
            if ruta == "/api/simbolos/hoja":  # «Sacar convención de la hoja»
                return app.capturar_simbolo_hoja(cuerpo.get("texto"), cuerpo.get("hoja"),
                                                 cuerpo.get("rect"), cuerpo.get("archivo"))
            if ruta == "/api/simbolos/guardar":
                return app.guardar_simbolo(cuerpo.get("token"), cuerpo.get("id"),
                                           cuerpo.get("descripcion"), cuerpo.get("reemplazar"))
            # Varias hojas de un proyecto (plano versión 7): planos_editor.py.
            if ruta == "/api/planos/leer":
                return app.planos.leer(cuerpo.get("archivo"))
            if ruta == "/api/hojas":
                return app.planos.hojas(cuerpo.get("archivo"), cuerpo.get("rotulo"),
                                        cuerpo.get("campos"))
            # Copia automática del trabajo sin guardar (8d).
            if metodo == "GET" and ruta == "/api/autoguardados":
                return app.planos.autoguardados()
            if ruta == "/api/autoguardado/guardar":
                return app.planos.guardar_autoguardado(cuerpo.get("base"), cuerpo.get("archivo"),
                                                       cuerpo.get("viejo") is True, cuerpo.get("texto"))
            if ruta == "/api/autoguardado/leer":
                return app.planos.leer_autoguardado(cuerpo.get("base"))
            if ruta == "/api/autoguardado/borrar":
                return app.planos.borrar_autoguardado(cuerpo.get("base"))
            m = RUTA_CANCELAR.match(ruta)
            return app.cancelar(m.group(1))

        def _componer(self, metodo: str, ruta: str, cuerpo: dict) -> dict:
            """«Componer PDF» (componer_editor.ComposicionEditor)."""
            composicion = servidor.app.componer
            if composicion is None:
                raise ErrorAplicacion(409, "Este servidor no sabe dónde dejar el PDF (falta la sección "
                                           "«componer» en componedor.json): use Componer.bat.")
            if ruta == "/api/componer/nombre":  # el cuadro del nombre: ¿sirve? (antes de exportar)
                return composicion.revisar_nombre(cuerpo.get("nombre"), cuerpo.get("carpeta"))
            if ruta == "/api/componer/resultados":  # la carpeta de siempre, para mostrarla
                return composicion.carpeta_por_defecto()
            if ruta == "/api/componer/carpeta":  # «Cambiar carpeta…»: el cuadro de Windows lo abre el servidor
                return composicion.cambiar_carpeta(cuerpo.get("actual"))
            if ruta == "/api/componer":
                return composicion.componer(cuerpo.get("plano"), cuerpo.get("nombre"), cuerpo.get("hoja"),
                                            cuerpo.get("avisos"), cuerpo.get("carpeta"), cuerpo.get("archivo"))
            if metodo == "GET" and (m := RUTA_COMPOSICION.match(ruta)):
                return composicion.foto(m.group(1))
            m = RUTA_ACCION_COMPOSICION.match(ruta)
            id_tarea, accion = m.group(1), m.group(2)
            if accion == "cancelar":
                return composicion.cancelar(id_tarea)
            if accion == "abrir":
                return composicion.abrir(id_tarea, cuerpo.get("que"))
            return composicion.renombrar(id_tarea, cuerpo.get("nombre"), cuerpo.get("en_resultados"))

        def _sharepoint(self, ruta: str, cuerpo: dict) -> dict:
            app = servidor.app
            sharepoint = app.sharepoint
            if m := RUTA_DESCARGA.match(ruta):
                return sharepoint.descarga(m.group(1))
            if m := RUTA_CANCELAR_DESCARGA.match(ruta):
                return sharepoint.cancelar(m.group(1))
            if m := RUTA_SUBIDA.match(ruta):
                return sharepoint.subida(m.group(1))
            accion = ruta.removeprefix("/api/sharepoint/")
            v = cuerpo.get
            if accion == "traer":
                return app.traer_de_sharepoint(v("drive"), v("item"), v("tipo"), v("estilo"), v("camino"))
            return {
                "estado": sharepoint.estado,
                "entrar": sharepoint.entrar,
                "salir": sharepoint.salir,
                "sitios": lambda: sharepoint.sitios(v("texto")),
                "bibliotecas": lambda: sharepoint.bibliotecas(v("sitio")),
                "carpeta": lambda: sharepoint.carpeta(v("drive"), v("item")),
                "buscar": lambda: sharepoint.buscar(v("texto"), v("tipo")),
                "enlace": lambda: sharepoint.enlace(v("url")),
                # Guardar el plano (R2a): sobre el mismo archivo con su eTag (If-Match) o en una carpeta.
                "guardar": lambda: sharepoint.guardar(v("drive"), v("carpeta"), v("nombre"), v("texto"),
                                                      v("reemplazar"), v("item"), v("etag"), v("camino")),
                "propuesta": lambda: sharepoint.propuesta(v("referencias")),
                "nombre_libre": lambda: sharepoint.nombre_libre(v("drive"), v("carpeta"), v("nombre"), v("con_pdf")),
                # El PDF junto al plano (R2b): revisar antes y subirlo (el editor manda el id de la composición).
                "revisar_destino": lambda: sharepoint.revisar_destino(v("drive"), v("carpeta"), v("archivos")),
                "subir_pdf": lambda: app.subir_pdf_a_sharepoint(v("tarea"), v("drive"), v("carpeta"), v("nombre"),
                                                                v("item"), v("etag"), v("reemplazar")),
                # Dónde abre el explorador: la última carpeta de ese tipo (F5, R1b).
                "inicio": lambda: sharepoint.inicio(v("tipo")),
                # Abrir un plano versión 12: sus «sp:» a la caché (R1b-3).
                "preparar": lambda: sharepoint.preparar(v("archivos")),
            }[accion]()

        def _pagina(self) -> None:
            try:
                html = servidor.app.ruta_html.read_bytes()
            except OSError:
                self._responder(500, {"error": f"No se encontró {servidor.app.ruta_html}: "
                                               "genere el editor (Abrir editor.bat lo hace)."})
                return
            self._enviar(200, html, "text/html; charset=utf-8")

        def _responder(self, codigo: int, datos: dict) -> None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self._enviar(codigo, cuerpo, "application/json; charset=utf-8")

        def _enviar(self, codigo: int, cuerpo: bytes, tipo: str) -> None:
            self.send_response(codigo, HTTPStatus(codigo).phrase)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(cuerpo)

    return Manejador
