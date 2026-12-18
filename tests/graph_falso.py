"""Un Microsoft Graph FALSO para las pruebas: un servidor http en 127.0.0.1 (sin red) con una biblioteca
sintética. Imita lo que usa el Componedor en solo lectura: el sitio por su ruta, sus bibliotecas, un elemento
por su ruta («root:/…»), la ficha de un archivo (con su dirección de descarga), los hijos de una carpeta por
páginas, `$batch` y la descarga (que NO debe llevar el token).

Subidas (F5, R2a): `PUT …/items/<id>/content` con «If-Match» (412 si la versión no es la de hoy) y
`PUT …/items/<carpeta>:/<nombre>:/content?@microsoft.graph.conflictBehavior=fail|replace` (409 si ya existe y
es «fail»). Quedan en `subidas` (método, ruta, If-Match).

Sesiones de subida (R2b): `POST …/createUploadSession` (con If-Match o conflictBehavior) da una dirección propia de
este servidor («/sesion/<clave>», sin token); ahí van las partes (PUT con Content-Range), la consulta (GET,
`nextExpectedRanges`) y la cancelación (DELETE). `fallos_sesion` = [503, None, …]: lo que responde cada PUT de
parte (None = normal; «corte» = cierra la conexión sin responder). `partes` guarda (inicio, fin, total, con_token).

Fallos a pedido: `fallos[item] = [429, 503, ...]` (uno por pedido, con Retry-After: 0), `cortar[item] = n`
(la descarga se corta tras n bytes), `cambiar(item, contenido)` (otra versión: cambian cTag y eTag), `quitar(item)`
y `resubir(item, nuevo_id, contenido)` (otro id en la misma ruta).

El http:// solo existe aquí: las pruebas lo habilitan reemplazando `_segura` del código (`habilitar`).
"""

import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import parse

from componedor.quickxor import quickxor_de_bytes

DRIVE = "b!bibliotecaFalsa_01"
# Sitio y biblioteca inventados: «https://ejemplo.sharepoint.com/sites/SitioSintetico/Shared Documents».
DOMINIO = "ejemplo.sharepoint.com"
SITIO = "/sites/SitioSintetico"
SITIO_ID = "ejemplo.sharepoint.com,sitio-sintetico-01"
BIBLIOTECA = "Shared Documents"


@dataclass
class ItemFalso:
    id: str
    nombre: str
    padre: str | None
    carpeta: bool = False
    atajo: bool = False  # ni archivo ni carpeta (un acceso directo): sin faceta «file»
    contenido: bytes = b""
    version: int = 1
    quickxor: str | None = "auto"  # "auto": el verdadero; None: Graph no lo da; otro texto: uno falso
    hijos: list[str] = field(default_factory=list)


class GraphFalso:
    def __init__(self, por_pagina: int = 2):
        self.items: dict[str, ItemFalso] = {}
        self.por_pagina = por_pagina
        self.pedidos: list[tuple[str, str, bool]] = []  # (método, ruta con consulta, ¿con token?)
        self.descargas: dict[str, int] = {}
        self.fallos: dict[str, list[int]] = {}
        self.cortar: dict[str, int] = {}
        self.subidas: list[tuple[str, str, str | None]] = []
        self._nuevos = 0
        self.sesiones: dict[str, dict] = {}
        self.fallos_sesion: list = []
        self.partes: list[tuple[int, int, int, bool]] = []
        self.canceladas = 0
        self.raiz = self.agregar_carpeta("raiz", "Proyecto Sintético", None)
        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), self._manejador())
        self._hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)

    # --- datos ---------------------------------------------------------------------------------

    def agregar_carpeta(self, ident: str, nombre: str, padre: str | None) -> str:
        self.items[ident] = ItemFalso(ident, nombre, padre, carpeta=True)
        if padre:
            self.items[padre].hijos.append(ident)
        return ident

    def agregar_archivo(self, ident: str, nombre: str, padre: str, contenido: bytes, quickxor="auto") -> str:
        self.items[ident] = ItemFalso(ident, nombre, padre, contenido=contenido, quickxor=quickxor)
        self.items[padre].hijos.append(ident)
        return ident

    def agregar_atajo(self, ident: str, nombre: str, padre: str) -> str:
        """Un acceso directo (tamaño 0, sin faceta «file» ni «folder»): no se puede descargar."""
        self.items[ident] = ItemFalso(ident, nombre, padre, atajo=True)
        self.items[padre].hijos.append(ident)
        return ident

    def cambiar(self, ident: str, contenido: bytes) -> None:
        it = self.items[ident]
        it.contenido, it.version = contenido, it.version + 1

    def quitar(self, ident: str) -> None:
        """Se borra en SharePoint: su id deja de existir."""
        it = self.items.pop(ident)
        if it.padre:
            self.items[it.padre].hijos.remove(ident)

    def resubir(self, viejo: str, nuevo: str, contenido: bytes) -> str:
        """Se borra y se sube otra vez con el mismo nombre en la misma carpeta: otro id, la misma ruta."""
        it = self.items[viejo]
        self.quitar(viejo)
        return self.agregar_archivo(nuevo, it.nombre, it.padre, contenido)

    def ruta_padre(self, it: ItemFalso) -> str:
        """Como Graph: «/drives/<id>/root:/Carpeta/Sub» (codificada); la carpeta del proyecto está en la raíz."""
        nombres, padre = [], it.padre
        while padre:
            nombres.insert(0, self.items[padre].nombre)
            padre = self.items[padre].padre
        return f"/drives/{DRIVE}/root:" + "".join("/" + parse.quote(n) for n in nombres)

    def json_item(self, it: ItemFalso) -> dict:
        datos = {"id": it.id, "name": it.nombre, "eTag": f'"{{{it.id}}},{it.version}"',
                 "cTag": f'"c:{{{it.id}}},{it.version}"', "lastModifiedDateTime": f"2026-12-{it.version:02d}T08:00:00Z",
                 "parentReference": {"driveId": DRIVE, "id": it.padre, "path": self.ruta_padre(it)}}
        if it.carpeta:
            datos["folder"] = {"childCount": len(it.hijos)}
            datos["size"] = 0
        elif it.atajo:
            datos["size"] = 0
            datos["remoteItem"] = {"id": "otro"}
        else:
            datos["size"] = len(it.contenido)
            qx = quickxor_de_bytes(it.contenido) if it.quickxor == "auto" else it.quickxor
            datos["file"] = {"mimeType": "application/octet-stream", "hashes": {"quickXorHash": qx} if qx else {}}
        return datos

    # --- servidor ------------------------------------------------------------------------------

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self._servidor.server_address[1]}"

    @property
    def graph(self) -> str:
        return self.base + "/v1.0"

    def iniciar(self) -> "GraphFalso":
        self._hilo.start()
        return self

    def detener(self) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()

    def responder(self, metodo: str, ruta: str, consulta: dict, cuerpo: dict | None, con_token: bool):
        """(estado, cabeceras, cuerpo json) de un pedido a Graph (también los de $batch)."""
        partes = [p for p in ruta.split("/") if p]
        if partes[:1] == ["v1.0"]:
            partes = partes[1:]
        if not con_token:
            return 401, {}, {"error": {"code": "InvalidAuthenticationToken", "message": "Falta el token."}}
        if metodo == "POST" and partes == ["$batch"]:
            respuestas = []
            for r in (cuerpo or {}).get("requests", []):
                sub = parse.urlsplit(r["url"])
                estado, cab, datos = self.responder("GET", sub.path, parse.parse_qs(sub.query), None, True)
                respuestas.append({"id": r["id"], "status": estado, "headers": cab, "body": datos})
            return 200, {}, {"responses": respuestas}
        if partes == ["me"]:  # quién inició sesión (inventado)
            return 200, {}, {"displayName": "Persona Sintética", "userPrincipalName": "prueba@ejemplo.com"}
        crudo = parse.unquote(ruta)
        if crudo.startswith(f"/v1.0/sites/{DOMINIO}:"):  # el sitio por su ruta
            if crudo.split(":", 1)[1].rstrip("/").lower() != SITIO.lower():
                return 404, {}, {"error": {"code": "itemNotFound", "message": "No existe el sitio."}}
            return 200, {}, {"id": SITIO_ID, "displayName": "Sitio Sintético", "webUrl": f"https://{DOMINIO}{SITIO}"}
        if partes[:3] == ["sites", SITIO_ID, "drives"]:
            web = f"https://{DOMINIO}{SITIO}/" + parse.quote(BIBLIOTECA)
            return 200, {}, {"value": [{"id": DRIVE, "name": "Documentos", "webUrl": web}]}
        if len(partes) >= 3 and partes[0] == "drives" and partes[2].startswith("root:"):
            # «root:/<ruta>» desde la raíz de la biblioteca, cuya única carpeta es la del proyecto
            if partes[1] != DRIVE:
                return 404, {}, {"error": {"code": "itemNotFound", "message": "No existe."}}
            nombres = [parse.unquote(n) for n in crudo.split("root:", 1)[1].strip("/:").split("/") if n]
            actual, hijos = None, [self.raiz]
            for nombre in nombres:
                actual = next((h for h in hijos if self.items[h].nombre == nombre), None)
                if actual is None:
                    return 404, {}, {"error": {"code": "itemNotFound", "message": "No existe."}}
                hijos = self.items[actual].hijos
            if actual is None:
                return 400, {}, {"error": {"code": "invalidRequest", "message": "Ruta vacía."}}
            return 200, {}, self.json_item(self.items[actual])
        if len(partes) == 5 and partes[0] == "drives" and partes[2] == "items" and partes[3].endswith(":"):
            # «items/<carpeta>:/<nombre>»: un archivo por su nombre dentro de una carpeta
            carpeta, nombre = partes[3].rstrip(":"), parse.unquote(partes[4])
            hijo = next((h for h in (self.items[carpeta].hijos if carpeta in self.items else [])
                         if self.items[h].nombre.lower() == nombre.lower()), None)
            if hijo is None:
                return 404, {}, {"error": {"code": "itemNotFound", "message": "No existe."}}
            return 200, {}, self.json_item(self.items[hijo])
        if len(partes) >= 4 and partes[0] == "drives" and partes[2] == "items":
            if partes[1] != DRIVE or partes[3] not in self.items:
                return 404, {}, {"error": {"code": "itemNotFound", "message": "No existe."}}
            ident = partes[3]
            if self.fallos.get(ident):
                return self.fallos[ident].pop(0), {"Retry-After": "0"}, {"error": {"code": "x", "message": "Ocupado."}}
            it = self.items[ident]
            if len(partes) == 4:
                datos = self.json_item(it)
                if "file" in datos:  # como Graph: la ficha de un archivo trae su dirección de descarga
                    datos["@microsoft.graph.downloadUrl"] = f"{self.base}/descarga/{it.id}"
                seleccion = (consulta.get("$select") or [""])[0]
                if seleccion:
                    datos = {k: v for k, v in datos.items() if k in seleccion.split(",")}
                return 200, {}, datos
            if partes[4:] == ["children"]:
                inicio = int((consulta.get("$skiptoken") or ["0"])[0])
                hijos = [self.json_item(self.items[h]) for h in it.hijos]
                pagina = {"value": hijos[inicio:inicio + self.por_pagina]}
                if inicio + self.por_pagina < len(hijos):
                    pagina["@odata.nextLink"] = (f"{self.graph}/drives/{DRIVE}/items/{ident}/children?"
                                                 f"$skiptoken={inicio + self.por_pagina}")
                return 200, {}, pagina
        return 400, {}, {"error": {"code": "invalidRequest", "message": f"Ruta desconocida: {ruta}"}}

    def subir(self, ruta: str, consulta: dict, contenido: bytes, si_coincide: str | None):
        """(estado, cuerpo json) de un PUT de contenido (F5, R2a)."""
        partes = [parse.unquote(p) for p in ruta.split("/") if p]
        if partes[:1] == ["v1.0"]:
            partes = partes[1:]
        if len(partes) < 5 or partes[0] != "drives" or partes[1] != DRIVE or partes[2] != "items" or partes[-1] != "content":
            return 400, {"error": {"code": "invalidRequest", "message": f"Subida desconocida: {ruta}"}}
        self.subidas.append(("PUT", ruta, si_coincide))
        if len(partes) == 5:  # encima de un archivo por su id
            it = self.items.get(partes[3])
            if it is None or it.carpeta:
                return 404, {"error": {"code": "itemNotFound", "message": "No existe."}}
            if si_coincide and si_coincide not in (self.json_item(it)["eTag"], "*"):
                return 412, {"error": {"code": "resourceModified", "message": "La versión cambió."}}
            self.cambiar(it.id, contenido)
            return 200, self.json_item(it)
        carpeta, nombre = partes[3].rstrip(":"), partes[4].rstrip(":")
        if carpeta not in self.items or not self.items[carpeta].carpeta:
            return 404, {"error": {"code": "itemNotFound", "message": "No existe la carpeta."}}
        conflicto = (consulta.get("@microsoft.graph.conflictBehavior") or ["fail"])[0]
        existente = next((h for h in self.items[carpeta].hijos if self.items[h].nombre.lower() == nombre.lower()), None)
        if existente:
            if conflicto != "replace":
                return 409, {"error": {"code": "nameAlreadyExists", "message": "Ya existe."}}
            self.cambiar(existente, contenido)
            return 200, self.json_item(self.items[existente])
        self._nuevos += 1
        ident = self.agregar_archivo(f"subido{self._nuevos}", nombre, carpeta, contenido)
        return 201, self.json_item(self.items[ident])

    def crear_sesion(self, ruta: str, cuerpo: dict | None, si_coincide: str | None):
        """(estado, json) de un createUploadSession (R2b)."""
        partes = [parse.unquote(p) for p in ruta.split("/") if p]
        if partes[:1] == ["v1.0"]:
            partes = partes[1:]
        conflicto = ((cuerpo or {}).get("item") or {}).get("@microsoft.graph.conflictBehavior", "fail")
        if len(partes) == 5:  # encima de un archivo por su id
            it = self.items.get(partes[3])
            if it is None:
                return 404, {"error": {"code": "itemNotFound", "message": "No existe."}}
            if si_coincide and si_coincide not in (self.json_item(it)["eTag"], "*"):
                return 412, {"error": {"code": "resourceModified", "message": "La versión cambió."}}
            destino = {"item": it.id}
        else:
            carpeta, nombre = partes[3].rstrip(":"), partes[4].rstrip(":")
            if carpeta not in self.items:
                return 404, {"error": {"code": "itemNotFound", "message": "No existe la carpeta."}}
            existe = any(self.items[h].nombre.lower() == nombre.lower() for h in self.items[carpeta].hijos)
            if existe and conflicto != "replace":
                return 409, {"error": {"code": "nameAlreadyExists", "message": "Ya existe."}}
            destino = {"carpeta": carpeta, "nombre": nombre, "conflicto": conflicto}
        clave = f"ses{len(self.sesiones) + 1}"
        self.sesiones[clave] = {"destino": destino, "datos": bytearray(), "total": None, "si_coincide": si_coincide}
        return 200, {"uploadUrl": f"{self.base}/sesion/{clave}", "expirationDateTime": "2026-12-31T00:00:00Z"}

    def parte(self, clave: str, rango: str, datos: bytes, con_token: bool):
        """(estado, json) de una parte de la sesión."""
        s = self.sesiones.get(clave)
        if s is None:
            return 404, {"error": {"code": "itemNotFound", "message": "La sesión no existe."}}
        inicio, resto = rango.replace("bytes ", "").split("-")
        fin, total = (int(x) for x in resto.split("/"))
        inicio = int(inicio)
        self.partes.append((inicio, fin, total, con_token))
        if con_token:
            return 401, {"error": {"code": "unauthenticated", "message": "La sesión no lleva token."}}
        if inicio != len(s["datos"]):
            return 416, {"error": {"code": "invalidRange", "message": "Rango fuera de orden."}}
        s["datos"].extend(datos)
        s["total"] = total
        if len(s["datos"]) < total:
            return 202, {"nextExpectedRanges": [f"{len(s['datos'])}-"]}
        d = s["destino"]
        contenido = bytes(s["datos"])
        del self.sesiones[clave]
        if "item" in d:
            self.cambiar(d["item"], contenido)
            return 200, self.json_item(self.items[d["item"]])
        existente = next((h for h in self.items[d["carpeta"]].hijos
                          if self.items[h].nombre.lower() == d["nombre"].lower()), None)
        if existente:
            if d["conflicto"] != "replace":
                return 409, {"error": {"code": "nameAlreadyExists", "message": "Ya existe."}}
            self.cambiar(existente, contenido)
            return 200, self.json_item(self.items[existente])
        self._nuevos += 1
        ident = self.agregar_archivo(f"subido{self._nuevos}", d["nombre"], d["carpeta"], contenido)
        return 201, self.json_item(self.items[ident])

    def _manejador(self):
        falso = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silencio
                pass

            def _enviar(self, estado, cabeceras, cuerpo: bytes, tipo="application/json"):
                self.send_response(estado)
                for k, v in cabeceras.items():
                    self.send_header(k, v)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def _graph(self, metodo):
                sub = parse.urlsplit(self.path)
                autorizacion = self.headers.get("Authorization") or ""
                con_token = autorizacion.startswith("Bearer ") and len(autorizacion) > len("Bearer ")
                falso.pedidos.append((metodo, self.path, con_token))
                if sub.path.startswith("/descarga/"):
                    return self._descarga(sub.path.rsplit("/", 1)[1], con_token)
                cuerpo = None
                if metodo == "POST":
                    largo = int(self.headers.get("Content-Length") or 0)
                    cuerpo = json.loads(self.rfile.read(largo) or b"{}")
                if metodo == "GET" and sub.path.startswith("/sesion/"):  # desde dónde sigue la sesión
                    s = falso.sesiones.get(sub.path.rsplit("/", 1)[1])
                    if s is None:
                        return self._enviar(404, {}, b"{}")
                    return self._enviar(200, {}, json.dumps({"nextExpectedRanges": [f"{len(s['datos'])}-"]}).encode())
                if metodo == "POST" and sub.path.endswith("/createUploadSession"):
                    if not con_token:
                        return self._enviar(401, {}, b'{"error": {"message": "Falta el token."}}')
                    estado, datos = falso.crear_sesion(sub.path, cuerpo, self.headers.get("If-Match"))
                    return self._enviar(estado, {}, json.dumps(datos).encode("utf-8"))
                estado, cab, datos = falso.responder(metodo, sub.path, parse.parse_qs(sub.query), cuerpo, con_token)
                self._enviar(estado, cab, json.dumps(datos).encode("utf-8"))

            def _descarga(self, ident, con_token):
                if con_token:  # la descarga nunca lleva el token
                    return self._enviar(400, {}, b'{"error": {"message": "La descarga no lleva token."}}')
                it = falso.items.get(ident)
                if it is None or it.carpeta:
                    return self._enviar(404, {}, b"{}")
                falso.descargas[ident] = falso.descargas.get(ident, 0) + 1
                datos = it.contenido
                if ident in falso.cortar:  # dice el tamaño entero y manda menos
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos[:falso.cortar[ident]])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                self._enviar(200, {}, datos, "application/octet-stream")

            def do_GET(self):
                self._graph("GET")

            def do_POST(self):
                self._graph("POST")

            def do_DELETE(self):
                sub = parse.urlsplit(self.path)
                if sub.path.startswith("/sesion/") and falso.sesiones.pop(sub.path.rsplit("/", 1)[1], None) is not None:
                    falso.canceladas += 1
                self._enviar(204, {}, b"")

            def do_PUT(self):
                sub = parse.urlsplit(self.path)
                if sub.path.startswith("/sesion/"):
                    contenido = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    falla = falso.fallos_sesion.pop(0) if falso.fallos_sesion else None
                    if falla == "corte":
                        self.close_connection = True
                        self.connection.shutdown(2)
                        return
                    if falla:
                        return self._enviar(falla, {}, b'{"error": {"message": "Ocupado."}}')
                    estado, datos = falso.parte(sub.path.rsplit("/", 1)[1], self.headers.get("Content-Range") or "",
                                                contenido, bool(self.headers.get("Authorization")))
                    return self._enviar(estado, {}, json.dumps(datos).encode("utf-8"))
                autorizacion = self.headers.get("Authorization") or ""
                falso.pedidos.append(("PUT", self.path, autorizacion.startswith("Bearer ")))
                contenido = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                estado, datos = falso.subir(sub.path, parse.parse_qs(sub.query), contenido,
                                            self.headers.get("If-Match"))
                self._enviar(estado, {}, json.dumps(datos).encode("utf-8"))

        return Manejador


def habilitar(monkeypatch, falso: GraphFalso) -> None:
    """Apunta el Componedor a este Graph falso (http en 127.0.0.1) solo durante la prueba."""
    from componedor import cache_sharepoint, graph_cliente, graph_lectura

    local = falso.base + "/"
    monkeypatch.setattr(graph_cliente, "GRAPH", falso.graph)
    monkeypatch.setattr(graph_lectura, "_segura", lambda u: isinstance(u, str) and u.startswith(local))
    monkeypatch.setattr(cache_sharepoint, "_segura", lambda u: isinstance(u, str) and u.startswith(local))
    monkeypatch.setattr(graph_lectura, "dormir", lambda s: None)


def proyecto_sintetico(falso: GraphFalso) -> dict[str, str]:
    """La carpeta del proyecto con 00_bloques (dos DXF, uno en una subcarpeta, y un homónimo en otra) y
    02_Tablas (un Excel). Contenidos sintéticos. {nombre corto: id}."""
    bloques = falso.agregar_carpeta("c_bloques", "00_bloques", falso.raiz)
    sub = falso.agregar_carpeta("c_sub", "sub", bloques)
    otra = falso.agregar_carpeta("c_otra", "otra", bloques)
    tablas = falso.agregar_carpeta("c_tablas", "02_Tablas", falso.raiz)
    return {
        "bloques": bloques, "tablas": tablas,
        "planta": falso.agregar_archivo("i_planta", "PLANTA_EJEMPLO.dxf", bloques, b"0\nSECTION\n" + b"planta " * 300),
        "corte": falso.agregar_archivo("i_corte", "CORTE_A.dxf", sub, b"0\nSECTION\n" + b"corte " * 200),
        "homonimo": falso.agregar_archivo("i_homonimo", "PLANTA_EJEMPLO.dxf", otra, b"0\nSECTION\nOTRA"),
        "tabla": falso.agregar_archivo("i_tabla", "cantidades.xlsx", tablas, b"PK\x03\x04" + b"x" * 500),
    }
