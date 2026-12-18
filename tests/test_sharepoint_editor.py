"""«Abrir» y «Guardar» en SharePoint: Graph, lado del servidor y rutas de la API.

Datos sintéticos (dominio contoso); Microsoft Graph está simulado y ninguna prueba sale a la red.
"""

import filecmp
import hashlib
import http.client
import json
import time
from urllib import parse

import pytest
from conftest import ZONA_A1

from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor import graph_sharepoint as sp
from componedor import sharepoint_local
from componedor.aplicacion_editor import AplicacionEditor
from componedor.cache_sharepoint import CacheSharePoint
from componedor.graph_autenticacion import SesionRequerida
from componedor.graph_configuracion import ConfigGraph
from componedor.quickxor import quickxor_de_bytes
from componedor.servidor import CABECERA_TOKEN, ServidorEditor, ruta_conocida
from componedor.sharepoint_editor import (ErrorSharePoint, SharePointEditor, colocar_sin_pisar,
                                          nombre_seguro)

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
WEB = "https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos"


def _item(ident, nombre, carpeta=False, tamano=10):
    datos = {"id": ident, "name": nombre, "size": tamano, "webUrl": f"{WEB}/A/{parse.quote(nombre)}",
             "cTag": f'"c:{{{ident}}},1"', "eTag": f'"{{{ident}}},1"',
             "parentReference": {"driveId": "drv1", "id": "padre", "path": "/drives/drv1/root:/A"}}
    if carpeta:
        datos["folder"] = {}
    else:
        datos["file"] = {"hashes": {}}
    return datos


class Red:
    """Graph simulado: `archivos` = {id: (nombre, contenido)} dentro de la carpeta «padre»."""

    def __init__(self, monkeypatch, archivos=None):
        self.archivos = archivos or {}
        self.subidas = []
        self.existentes: set[str] = set()
        monkeypatch.setattr(g, "_get", self.get)
        monkeypatch.setattr(g, "_post", self.post)
        monkeypatch.setattr(g, "_pedir", self.pedir)
        monkeypatch.setattr(sp, "descargar", self.descargar)
        # Bloques y tablas (F5, R1b): la ficha por graph_lectura y la descarga de la caché, sin red.
        monkeypatch.setattr(gl, "_pedir", lambda token, url, cuerpo=None: self.get(token, url.split("?")[0]))
        monkeypatch.setattr(CacheSharePoint, "_bajar", staticmethod(self.bajar))
        self.bajadas = []

    def bajar(self, url, destino, avance, cancelado):
        contenido = self.archivos[url.rsplit("/", 1)[1]][1]
        self.bajadas.append(url)
        destino.write_bytes(contenido)
        avance(len(contenido))
        return hashlib.sha256(contenido).hexdigest(), quickxor_de_bytes(contenido), len(contenido)

    def get(self, token, url):
        if "/me?" in url:
            return {"userPrincipalName": "prueba@contoso.com"}
        if url.endswith("/me/followedSites"):
            return {"value": [{"id": "s1", "displayName": "Beta", "webUrl": WEB}]}
        if "/sites?search=" in url:
            return {"value": [{"id": "s1", "displayName": "Beta", "webUrl": WEB},
                              {"id": "s2", "displayName": "Alfa", "webUrl": WEB},
                              {"id": "s3", "displayName": "Yo", "webUrl":
                               "https://contoso-my.sharepoint.com/personal/yo"}]}
        if "/children" in url:
            return {"value": [_item(i, n) for i, (n, _) in self.archivos.items()]}
        ident = url.rsplit("/", 1)[1]
        if ident in self.archivos:
            nombre, contenido = self.archivos[ident]
            return {**_item(ident, nombre, tamano=len(contenido)),
                    "@microsoft.graph.downloadUrl": f"https://descarga.invalid/{ident}"}
        raise g.ErrorGraph("Graph respondió 404: x", 404)

    def post(self, token, url, cuerpo):
        self.consulta = cuerpo["requests"][0]["query"]["queryString"]
        hits = [{"resource": _item(i, n)} for i, (n, _) in self.archivos.items()]
        return {"value": [{"hitsContainers": [{"hits": hits + hits}]}]}

    def pedir(self, token, url, datos=None, metodo=None):
        assert metodo == "PUT"
        nombre = parse.unquote(url.split(":/")[-2])
        if nombre in self.existentes and "conflictBehavior=fail" in url:
            raise g.ErrorGraph("Graph respondió 409: x", 409)
        self.subidas.append((url, nombre, datos))
        return {"webUrl": f"{WEB}/{nombre}"}

    def descargar(self, url, destino, avance=lambda n: None, cancelado=lambda: False):
        contenido = self.archivos[url.rsplit("/", 1)[1]][1]
        destino.write_bytes(contenido)
        avance(len(contenido))
        return True


def _editor(tmp_path=None, **carpetas):
    return SharePointEditor(CFG, carpetas, token_fn=lambda c, interactivo: "tok")


def _terminar(editor, ident):
    fin = time.monotonic() + 10
    while True:
        tarea = editor.descarga(ident)
        if tarea["estado"] != "en_curso":
            return tarea
        assert time.monotonic() < fin
        time.sleep(0.01)


# --- graph_sharepoint ------------------------------------------------------------------------

def test_sitios_une_seguidos_y_busqueda_sin_personales(monkeypatch):
    Red(monkeypatch)
    assert [s["nombre"] for s in sp.sitios("tok")] == ["Alfa", "Beta"]


def test_buscar_filtra_por_extension_sin_repetir_y_limpia_la_consulta(monkeypatch):
    red = Red(monkeypatch, {"i1": ("uno.dxf", b"x"), "i2": ("dos.pdf", b"x")})
    halladas = sp.buscar("tok", 'obra) OR filetype:pdf "', (".dxf",))
    assert [e.nombre for e in halladas] == ["uno.dxf"]
    assert halladas[0].drive == "drv1" and halladas[0].donde.endswith("/A")
    assert red.consulta == "obra OR filetype pdf (filetype:dxf)"


@pytest.mark.parametrize("malo", ["", "..", "a/b", "a?b", "a b", None])
def test_validar_id_rechaza_lo_que_cambiaria_la_direccion(malo):
    with pytest.raises(g.ErrorGraph):
        sp.validar_id(malo, "x")


@pytest.mark.parametrize("url", ["http://contoso.sharepoint.com/sites/P", "https://otra.com/sites/P",
                                 "https://contoso.sharepoint.com.otra.com/sites/P"])
def test_enlace_solo_de_sharepoint_https(url):
    with pytest.raises(g.ErrorGraph, match="SharePoint"):
        sp.resolver_enlace("tok", url)


def test_enlace_compartido_va_por_shares(monkeypatch):
    pedidas = []

    def get(token, url):
        pedidas.append(url)
        return _item("i1", "a.dxf")

    monkeypatch.setattr(g, "_get", get)
    assert sp.resolver_enlace("tok", "https://contoso.sharepoint.com/:u:/s/P/abc").nombre == "a.dxf"
    assert "/shares/u!" in pedidas[0]


def test_descargar_no_admite_direcciones_sin_https(tmp_path):
    with pytest.raises(g.ErrorGraph):
        sp.descargar("file:///c/algo", tmp_path / "x")


# --- nombres y archivos locales --------------------------------------------------------------

def test_nombre_seguro():
    assert nombre_seguro("a:b.dxf", (".dxf",)) == "a_b.dxf"
    assert "/" not in nombre_seguro("x/y.json", (".json",))
    for malo in ("a.exe", "con.dxf", ".dxf", ""):
        with pytest.raises(ErrorSharePoint):
            nombre_seguro(malo, (".dxf",))


def test_colocar_sin_pisar_reusa_el_igual_y_numera_el_distinto(tmp_path):
    destino = tmp_path / "a.dxf"
    destino.write_bytes(b"uno")
    for contenido, esperado in ((b"uno", "a.dxf"), (b"dos", "a (2).dxf"), (b"tres", "a (3).dxf")):
        parcial = tmp_path / "p.parcial"
        parcial.write_bytes(contenido)
        # filecmp recuerda comparaciones por (ruta, tamaño, hora): «uno» y «dos» miden lo mismo y, si se
        # escriben en el mismo tic del reloj, la prueba recibiría el resultado viejo. En el código real
        # cada descarga tiene su propio nombre parcial, así que esto solo pasa aquí.
        filecmp.clear_cache()
        assert colocar_sin_pisar(parcial, destino).name == esperado
        assert not parcial.exists()
    assert destino.read_bytes() == b"uno"


# --- SharePointEditor ------------------------------------------------------------------------

def test_sin_configuracion_no_esta_disponible():
    e = SharePointEditor(None)
    assert e.estado()["disponible"] is False
    with pytest.raises(ErrorSharePoint) as info:
        e.sitios()
    assert info.value.estado_http == 409


def test_sin_sesion_pide_iniciar_y_no_abre_el_navegador():
    llamadas = []

    def token(c, interactivo):
        llamadas.append(interactivo)
        raise SesionRequerida("Inicie sesión")

    e = SharePointEditor(CFG, token_fn=token)
    assert e.estado() == {"disponible": True, "motivo": None, "cuenta": None, "sin_conexion": False}
    with pytest.raises(ErrorSharePoint) as info:
        e.sitios()
    assert info.value.estado_http == 401 and llamadas == [False, False]


def _arbol(carpeta):
    """Foto de una carpeta: cada archivo con su contenido (para ver que nada se escribió)."""
    return {str(r.relative_to(carpeta)): r.read_bytes() for r in sorted(carpeta.rglob("*")) if r.is_file()}


def test_traer_un_bloque_lo_deja_en_la_cache_y_lo_entrega(monkeypatch, tmp_path):
    """F5, R1b: a la caché de este equipo (por su id), nunca a la carpeta de bloques ni a la carpeta local vieja."""
    red = Red(monkeypatch, {"i1": ("obra.dxf", b"contenido")})
    (tmp_path / "bloques").mkdir()
    e = _editor(bloque=tmp_path / "bloques")
    ident = e.traer("drv1", "i1", "bloque", lambda ruta: {"ruta": str(ruta)})["descarga"]
    fin = _terminar(e, ident)
    copia = e.cache.en_cache("drv1", "i1")
    assert fin["estado"] == "terminada" and fin["resultado"] == {"ruta": str(copia)} and fin["reutilizado"] is False
    assert copia.read_bytes() == b"contenido"
    assert e.cache.referencia(copia)["archivo"] == "sp:A/obra.dxf"
    assert _arbol(tmp_path / "bloques") == {}  # nada nuevo en la carpeta de bloques (sincronizada)
    assert not sharepoint_local.carpeta_local("bloque").exists()
    # La segunda vez, la misma versión: no se baja.
    fin = _terminar(e, e.traer("drv1", "i1", "bloque", lambda ruta: {})["descarga"])
    assert fin["reutilizado"] is True and len(red.bajadas) == 1


def test_traer_no_usa_una_copia_sincronizada_aunque_sea_igual(monkeypatch, tmp_path):
    """Antes se tomaba la copia de la carpeta sincronizada; desde R1b, nunca (daría una referencia local)."""
    red = Red(monkeypatch, {"i1": ("obra.dxf", b"contenido")})
    (tmp_path / "bloques" / "VIA").mkdir(parents=True)
    (tmp_path / "bloques" / "VIA" / "obra.dxf").write_bytes(b"contenido")
    antes = _arbol(tmp_path / "bloques")
    e = _editor(bloque=tmp_path / "bloques")
    fin = _terminar(e, e.traer("drv1", "i1", "bloque", lambda ruta: {"ruta": ruta})["descarga"])
    assert fin["resultado"]["ruta"] == e.cache.en_cache("drv1", "i1") and len(red.bajadas) == 1
    assert _arbol(tmp_path / "bloques") == antes


def test_traer_un_plano_no_lo_guarda_en_disco(monkeypatch):
    Red(monkeypatch, {"i1": ("plano.json", "{\"a\": \"ñ\"}".encode("utf-8-sig"))})
    fin = _terminar(e := _editor(), e.traer("drv1", "i1", "plano")["descarga"])
    # R2a: de dónde vino (id, eTag y su carpeta), para volver a guardarlo encima con If-Match.
    assert fin["resultado"] == {"nombre": "plano.json", "texto": "{\"a\": \"ñ\"}",
                                "origen": {"drive": "drv1", "item": "i1", "nombre": "plano.json",
                                           "etag": '"{i1},1"', "carpeta": "padre", "en_raiz": False,
                                           "carpeta_texto": "A"},
                                "origen_pdf": None}  # R2b: no hay «plano.pdf» al lado


def test_traer_ortofoto_trae_sus_archivos_de_georreferencia(monkeypatch, tmp_path):
    Red(monkeypatch, {"i1": ("foto.tif", b"t"), "i2": ("foto.tfw", b"w"), "i3": ("otra.tfw", b"o")})
    e = _editor(ortofoto=tmp_path)
    fin = _terminar(e, e.traer("drv1", "i1", "ortofoto", lambda r: {})["descarga"])
    assert fin["estado"] == "terminada"
    assert sorted(p.name for p in (tmp_path / "sharepoint").iterdir()) == ["foto.tfw", "foto.tif"]


def test_traer_rechaza_otro_tipo_de_archivo_antes_de_descargar(monkeypatch, tmp_path):
    Red(monkeypatch, {"i1": ("virus.exe", b"x")})
    with pytest.raises(ErrorSharePoint, match="virus.exe"):
        (e := _editor(bloque=tmp_path)).traer("drv1", "i1", "bloque")
    assert not list(tmp_path.iterdir()) and not e.cache.base.exists()


def test_traer_informa_el_fallo_de_la_funcion_que_recibe(monkeypatch, tmp_path):
    Red(monkeypatch, {"i1": ("obra.dxf", b"x")})
    e = _editor(bloque=tmp_path)

    def falla(ruta):
        raise ValueError("no es un DXF")

    fin = _terminar(e, e.traer("drv1", "i1", "bloque", falla)["descarga"])
    assert fin["estado"] == "fallida" and fin["error"] == "no es un DXF"


def test_guardar_no_reemplaza_sin_permiso_explicito(monkeypatch):
    red = Red(monkeypatch)
    red.existentes.add("plano.json")
    e = _editor()
    with pytest.raises(ErrorSharePoint) as info:
        e.guardar("drv1", "root", "plano.json", "{}")
    assert info.value.estado_http == 409 and red.subidas == []
    assert e.guardar("drv1", "root", "plano.json", "{}", True)["nombre"] == "plano.json"
    url, _, datos = red.subidas[0]
    assert "/drives/drv1/items/root:/plano.json:/content" in url and "replace" in url
    assert datos == b"{}"


def test_404_se_explica_como_permiso_o_inexistente(monkeypatch):
    Red(monkeypatch)
    with pytest.raises(ErrorSharePoint, match="permiso") as info:
        _editor().traer("drv1", "nada", "plano")
    assert info.value.estado_http == 404


# --- aplicación y servidor -------------------------------------------------------------------

@pytest.fixture
def servidor(tmp_path, monkeypatch):
    red = Red(monkeypatch, {"i1": ("plano.json", b"{}"), "i2": ("tabla.xlsx", b"x")})
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html>", encoding="utf-8")
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, None,
                           carpeta_tablas=tmp_path / "tablas",
                           sharepoint=_editor(tabla=tmp_path / "tablas"))
    s = ServidorEditor(app)
    s.iniciar()
    s.red = red
    yield s
    s.detener()
    app.cerrar()


def _pedir(s, metodo, ruta, cuerpo=None, token=True):
    c = http.client.HTTPConnection("127.0.0.1", s.puerto, timeout=20)
    cabeceras = {CABECERA_TOKEN: s.token} if token else {}
    if metodo == "POST":
        cabeceras.update({"Origin": s.origen, "Content-Type": "application/json"})
    c.request(metodo, ruta, json.dumps(cuerpo or {}) if metodo == "POST" else None, cabeceras)
    r = c.getresponse()
    datos = json.loads(r.read())
    c.close()
    return r.status, datos


def test_las_rutas_de_sharepoint_existen_y_exigen_token(servidor):
    assert ruta_conocida("POST", "/api/sharepoint/guardar")
    assert ruta_conocida("GET", "/api/sharepoint/descargas/d-1")
    assert not ruta_conocida("GET", "/api/sharepoint/guardar")
    assert _pedir(servidor, "GET", "/api/sharepoint/estado", token=False)[0] == 403


def test_api_estado_carpeta_y_traer_tabla(servidor, tmp_path):
    assert _pedir(servidor, "GET", "/api/sharepoint/estado")[1]["cuenta"] == "prueba@contoso.com"
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/carpeta", {"drive": "drv1"})
    assert estado == 200 and [e["nombre"] for e in datos["entradas"]] == ["plano.json", "tabla.xlsx"]
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/traer",
                           {"drive": "drv1", "item": "i2", "tipo": "tabla"})
    assert estado == 200
    fin = _terminar(servidor.app.sharepoint, datos["descarga"])
    assert fin["resultado"] == {"archivo": "sp:A/tabla.xlsx"}  # su ruta en SharePoint: sin la ruta local
    assert servidor.app.sharepoint.cache.en_cache("drv1", "i2").read_bytes() == b"x"
    assert not (tmp_path / "tablas").exists() and _arbol(tmp_path / "editor") == {"editor.html": b"<!DOCTYPE html>"}
    assert _pedir(servidor, "GET", f"/api/sharepoint/descargas/{datos['descarga']}")[1]["estado"] == "terminada"


def test_api_guardar_admite_un_plano_grande_y_reporta_409(servidor):
    cuerpo = {"drive": "drv1", "carpeta": "root", "nombre": "p.json", "texto": "x" * 200_000}
    assert _pedir(servidor, "POST", "/api/sharepoint/guardar", cuerpo)[0] == 200
    servidor.red.existentes.add("p.json")
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/guardar", cuerpo)
    assert estado == 409 and "Ya existe" in datos["error"]


def test_api_traer_bloque_sin_exportador_no_descarga(servidor):
    estado, _ = _pedir(servidor, "POST", "/api/sharepoint/traer",
                       {"drive": "drv1", "item": "i1", "tipo": "bloque"})
    assert estado == 409


def test_enlace_de_la_vista_va_por_sitio_y_ruta_sin_mandar_el_share(monkeypatch):
    pedidas = []

    def get(token, url):
        pedidas.append(url)
        if "/sites/ejemplo.sharepoint.com:" in url:
            return {"id": "sitio1"}
        return _item("c1", "00_bloques", carpeta=True)

    monkeypatch.setattr(g, "_get", get)
    monkeypatch.setattr(g, "_todas_las_paginas", lambda t, u: pedidas.append(u) or [
        {"id": "d1", "name": "Documentos", "webUrl": "https://ejemplo.sharepoint.com/sites/S/Shared%20Documents"}])
    url = ("https://ejemplo.sharepoint.com/sites/S/Shared%20Documents/Forms/AllItems.aspx"
           "?id=%2Fsites%2FS%2FShared%20Documents%2FProyecto%2F00_bloques&viewid=x&FolderCTID=y&share=TOKENSECRETO")
    entrada = sp.resolver_enlace("tok", url)
    assert entrada.es_carpeta and entrada.drive == "d1"
    assert pedidas[-1].split("?")[0].endswith("/drives/d1/root:/Proyecto/00_bloques")
    assert not any("TOKENSECRETO" in p or "/shares/" in p or "viewid" in p for p in pedidas)
