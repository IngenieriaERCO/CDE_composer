"""F5, R2a: guardar el plano en SharePoint (lado del servidor). Encima del mismo archivo con If-Match, la carpeta
propuesta (entregables del proyecto o la última usada), el nombre libre de la copia y la copia local sin conexión.

Datos sintéticos (contoso, «Proyecto Sintético»); Microsoft Graph está simulado y ninguna prueba sale a la red.
"""

import http.client
import json
from urllib import error, parse

import pytest
from conftest import ZONA_A1

from componedor import copia_local_plano, destino_plano
from componedor import graph_cliente as g
from componedor import graph_sharepoint as sp
from componedor.aplicacion_editor import AplicacionEditor
from componedor.carpetas_sharepoint import CarpetasRecientes
from componedor.configuracion import ConfigInvalida
from componedor.graph_configuracion import ConfigGraph, leer_config_graph
from componedor.servidor import CABECERA_TOKEN, ServidorEditor, ruta_conocida
from componedor.sharepoint_editor import ErrorSharePoint, SharePointEditor

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
DRIVE = "drvSintetico"


def _subido(ident, nombre, padre="carpetaA", ruta="/drives/drvSintetico/root:/Proyecto Sintético/02_Entregables",
            version=2):
    return {"id": ident, "name": nombre, "eTag": f'"{{{ident}}},{version}"', "webUrl": f"https://contoso.invalid/{ident}",
            "parentReference": {"driveId": DRIVE, "id": padre, "path": ruta}}


class Graph:
    """Graph simulado para guardar: archivos {id: (nombre, version)} y carpetas por ruta."""

    def __init__(self, monkeypatch):
        self.pedidos = []  # (método, url, cabeceras extra)
        self.version = {"plano1": 1}
        self.carpetas = {}  # ruta → item (como lo da Graph)
        self.hijos = []
        self.existentes = set()
        monkeypatch.setattr(g, "_pedir", self.pedir)
        monkeypatch.setattr(g, "_get", self.get)
        monkeypatch.setattr(g, "_todas_las_paginas", lambda token, url: [
            {"id": f"h{i}", "name": n, "file": {}, "parentReference": {"driveId": DRIVE}} for i, n in enumerate(self.hijos)])

    def pedir(self, token, url, datos=None, metodo=None, extra=None):
        self.pedidos.append((metodo, url, dict(extra or {})))
        if "/items/plano1/content" in url:
            esperado = f'"{{plano1}},{self.version["plano1"]}"'
            if extra and extra.get("If-Match") not in (esperado, "*"):
                raise g.ErrorGraph("Graph respondió 412: precondition failed", 412)
            self.version["plano1"] += 1
            return _subido("plano1", "plano.json", version=self.version["plano1"])
        nombre = parse.unquote(url.split(":/")[-2])
        if nombre in self.existentes and "conflictBehavior=fail" in url:
            raise g.ErrorGraph("Graph respondió 409: nameAlreadyExists", 409)
        return _subido("nuevo1", nombre, version=1)

    def get(self, token, url):
        self.pedidos.append(("GET", url, {}))
        ruta = parse.unquote(url.split("/root:/", 1)[1].split("?")[0]) if "/root:/" in url else None
        if ruta in self.carpetas:
            return self.carpetas[ruta]
        raise g.ErrorGraph("Graph respondió 404: itemNotFound", 404)


def _editor(tmp_path, cfg=CFG):
    return SharePointEditor(cfg, {}, token_fn=lambda c, interactivo: "tok",
                            recientes=CarpetasRecientes(tmp_path / "carpetas.json"))


ORIGEN = {"drive": DRIVE, "item": "plano1", "etag": '"{plano1},1"'}


# --- destino_plano (sin red) ------------------------------------------------------------------

def _ref(archivo, drive=DRIVE):
    return {"drive": drive, "archivo": archivo}


@pytest.mark.parametrize(("refs", "esperado"), [
    ([_ref("sp:Proyecto Sintético/01_Project_Data/00_bloques/VIA.dxf"),
      _ref("sp:Proyecto Sintético/01_Project_Data/02_Tablas/cantidades.xlsx")], (DRIVE, "Proyecto Sintético")),
    ([_ref("sp:Clientes/Obra Uno/01_project_data/b.dxf")], (DRIVE, "Clientes/Obra Uno")),  # sin distinguir mayúsculas
    ([_ref("sp:01_Project_Data/b.dxf")], (DRIVE, "")),  # el proyecto es la raíz de la biblioteca
    ([_ref("sp:Proyecto Sintético/01_Project_Data/b.dxf"), _ref("sp:Otra/suelta.xlsx")],
     (DRIVE, "Proyecto Sintético")),  # la que no tiene la carpeta de datos no cuenta
    ([_ref("sp:P1/01_Project_Data/b.dxf"), _ref("sp:P2/01_Project_Data/c.dxf")], None),  # dos proyectos
    ([_ref("sp:P1/01_Project_Data/b.dxf"), _ref("sp:P1/01_Project_Data/c.dxf", "otraBiblioteca")], None),
    ([_ref("sp:P1/b.dxf")], None),
    ([_ref("sp:P1/01_Project_Data")], None),  # el archivo mismo no es la carpeta
    ([{"drive": DRIVE, "archivo": "C:/local/01_Project_Data/b.dxf"}, "basura", None], None),
])
def test_prefijo_del_proyecto(refs, esperado):
    assert destino_plano.prefijo_proyecto(refs, "01_Project_Data") == esperado


def test_ruta_de_entregables():
    assert destino_plano.ruta_entregables("Proyecto Sintético", "02_Entregables") == "Proyecto Sintético/02_Entregables"
    assert destino_plano.ruta_entregables("", "02_Entregables") == "02_Entregables"


@pytest.mark.parametrize(("nombre", "existentes", "esperado"), [
    ("plano.json", [], "plano_v2.json"),
    ("plano.json", ["plano_v2.json", "PLANO_V3.JSON"], "plano_v4.json"),
    ("plano_v2.json", ["plano_v3.json"], "plano_v4.json"),
    ("plano_v9", [], "plano_v10.json"),
])
def test_siguiente_nombre_libre(nombre, existentes, esperado):
    assert destino_plano.siguiente_libre(nombre, existentes) == esperado


# --- configuración ----------------------------------------------------------------------------

def _config(tmp_path, seccion):
    ruta = tmp_path / "componedor.json"
    base = {"cliente_id": CFG.cliente_id, "tenant_id": CFG.tenant_id}
    ruta.write_text(json.dumps({"version": 1, "sharepoint": {**base, **seccion}}), encoding="utf-8")
    return ruta


def test_carpetas_por_defecto_y_cambiables(tmp_path):
    c = leer_config_graph(_config(tmp_path, {}))
    assert (c.carpeta_datos, c.carpeta_entregables) == ("01_Project_Data", "02_Entregables")
    c = leer_config_graph(_config(tmp_path, {"carpeta_datos": "Datos", "carpeta_entregables": "Emitidos"}))
    assert (c.carpeta_datos, c.carpeta_entregables) == ("Datos", "Emitidos")


@pytest.mark.parametrize("valor", ["a/b", "", " x", "..", 3, "a\\b"])
def test_carpeta_no_valida_se_rechaza(tmp_path, valor):
    with pytest.raises(ConfigInvalida, match="carpeta_entregables: se esperaba el nombre de UNA carpeta"):
        leer_config_graph(_config(tmp_path, {"carpeta_entregables": valor}))


# --- Graph: If-Match, carpeta por ruta y sin conexión -------------------------------------------

def test_subir_sobre_manda_if_match_y_devuelve_la_ficha(monkeypatch):
    red = Graph(monkeypatch)
    r = sp.subir_sobre("tok", DRIVE, "plano1", b"{}", '"{plano1},1"')
    assert red.pedidos[-1] == ("PUT", f"{g.GRAPH}/drives/{DRIVE}/items/plano1/content", {"If-Match": '"{plano1},1"'})
    assert r["item"] == "plano1" and r["etag"] == '"{plano1},2"' and r["carpeta"] == "carpetaA"
    assert r["carpeta_texto"] == "02_Entregables" and r["en_raiz"] is False
    sp.subir_sobre("tok", DRIVE, "plano1", b"{}", None)  # «Reemplazar de todos modos»: sin If-Match
    assert red.pedidos[-1][2] == {}


def test_ficha_en_la_raiz_de_la_biblioteca():
    f = sp.ficha_guardado(_subido("x", "p.json", padre="raiz", ruta=f"/drives/{DRIVE}/root:"), DRIVE)
    assert f["en_raiz"] is True and f["carpeta_texto"] == ""


def test_carpeta_por_ruta(monkeypatch):
    red = Graph(monkeypatch)
    red.carpetas["Proyecto Sintético/02_Entregables"] = {
        "id": "ent1", "name": "02_Entregables", "folder": {},
        "parentReference": {"driveId": DRIVE, "id": "proy1", "path": f"/drives/{DRIVE}/root:/Proyecto Sintético"}}
    red.carpetas["Proyecto Sintético/archivo"] = {"id": "f1", "name": "archivo", "file": {}}
    assert sp.carpeta_por_ruta("tok", DRIVE, "Proyecto Sintético/02_Entregables") == {
        "id": "ent1", "nombre": "02_Entregables", "padre": "proy1", "padre_texto": "Proyecto Sintético",
        "padre_en_raiz": False}
    assert "Proyecto%20Sint%C3%A9tico/02_Entregables" in red.pedidos[-1][1]
    assert sp.carpeta_por_ruta("tok", DRIVE, "Proyecto Sintético/archivo") is None  # no es una carpeta
    assert sp.carpeta_por_ruta("tok", DRIVE, "No/Existe") is None
    with pytest.raises(g.ErrorGraph):
        sp.carpeta_por_ruta("tok", DRIVE, "a/../b")


def test_sin_red_es_sin_conexion(monkeypatch):
    def sin_red(*a, **k):
        raise error.URLError("sin red")

    monkeypatch.setattr(g.request, "urlopen", sin_red)
    with pytest.raises(g.SinConexion):
        g._pedir("tok", f"{g.GRAPH}/me")


# --- SharePointEditor.guardar ----------------------------------------------------------------

def test_guardar_encima_con_su_etag(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    r = _editor(tmp_path).guardar(DRIVE, "carpetaA", "plano.json", "{}", item="plano1", etag='"{plano1},1"')
    assert red.pedidos[-1][2] == {"If-Match": '"{plano1},1"'}
    assert r["nombre"] == "plano.json" and r["origen"]["etag"] == '"{plano1},2"' and "url" not in r["origen"]


def test_si_cambio_en_sharepoint_412_y_no_se_toca(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    red.version["plano1"] = 5  # otra persona lo guardó
    e = _editor(tmp_path)
    with pytest.raises(ErrorSharePoint, match="cambió en SharePoint después de abrirlo") as info:
        e.guardar(DRIVE, "carpetaA", "plano.json", "{}", item="plano1", etag='"{plano1},1"')
    assert info.value.estado_http == 412 and red.version["plano1"] == 5
    r = e.guardar(DRIVE, "carpetaA", "plano.json", "{}", reemplazar=True, item="plano1")  # «Reemplazar de todos modos»
    assert red.pedidos[-1][2] == {} and r["origen"]["etag"] == '"{plano1},6"'


@pytest.mark.parametrize("etag", [None, "", '"x"\r\nX-Otra: 1', 5])
def test_encima_sin_etag_valido_no_se_sube(monkeypatch, tmp_path, etag):
    red = Graph(monkeypatch)
    with pytest.raises(ErrorSharePoint) as info:
        _editor(tmp_path).guardar(DRIVE, "carpetaA", "plano.json", "{}", item="plano1", etag=etag)
    assert info.value.estado_http == 400 and red.pedidos == []


def test_en_una_carpeta_sin_pisar_y_recuerda_la_carpeta(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    red.existentes.add("plano.json")
    e = _editor(tmp_path)
    with pytest.raises(ErrorSharePoint) as info:
        e.guardar(DRIVE, "carpetaA", "plano.json", "{}")
    assert info.value.estado_http == 409
    camino = [{"clase": "sitio", "id": "s1", "texto": "Sitio Sintético"},
              {"clase": "carpeta", "drive": DRIVE, "item": "carpetaA", "texto": "02_Entregables"}]
    r = e.guardar(DRIVE, "carpetaA", "otro.json", "{}", camino=camino)
    assert "conflictBehavior=fail" in red.pedidos[-1][1] and r["origen"]["item"] == "nuevo1"
    assert e.propuesta([])["camino"] == camino  # la próxima vez abre aquí
    assert e.inicio("plano")["camino"] == [camino[0]]  # abrir un plano sigue dejando solo el sitio


def test_sin_migas_recuerda_solo_la_carpeta(monkeypatch, tmp_path):
    Graph(monkeypatch)
    e = _editor(tmp_path)
    e.guardar(DRIVE, "carpetaA", "otro.json", "{}", camino=[{"clase": "carpeta", "drive": DRIVE, "item": "otra",
                                                            "texto": "Otra"}])  # migas de otra carpeta: no valen
    assert e.propuesta([])["camino"] == [{"clase": "carpeta", "drive": DRIVE, "item": "carpetaA",
                                          "texto": "02_Entregables"}]


def test_sin_conexion_es_503(tmp_path):
    def token(c, interactivo):
        raise g.SinConexion("No se pudo conectar con Microsoft Graph: sin red")

    e = SharePointEditor(CFG, {}, token_fn=token, recientes=CarpetasRecientes(tmp_path / "c.json"))
    with pytest.raises(ErrorSharePoint) as info:
        e.guardar(DRIVE, "carpetaA", "plano.json", "{}")
    assert info.value.estado_http == 503 and "No hay conexión" in info.value.mensaje
    assert e.estado()["sin_conexion"] is True


def test_un_error_de_red_de_msal_tambien_es_sin_conexion(tmp_path):
    class ConnectionError(OSError):  # como requests.exceptions.ConnectionError (msal)
        pass

    def token(c, interactivo):
        raise ConnectionError("Max retries exceeded")

    e = SharePointEditor(CFG, {}, token_fn=token, recientes=CarpetasRecientes(tmp_path / "c.json"))
    assert e.estado()["sin_conexion"] is True


# --- propuesta y nombre libre ------------------------------------------------------------------

REFS = [_ref("sp:Proyecto Sintético/01_Project_Data/00_bloques/VIA.dxf")]


def test_propone_la_carpeta_de_entregables_del_proyecto(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    red.carpetas["Proyecto Sintético/02_Entregables"] = {
        "id": "ent1", "name": "02_Entregables", "folder": {},
        "parentReference": {"driveId": DRIVE, "id": "proy1", "path": f"/drives/{DRIVE}/root:/Proyecto Sintético"}}
    r = _editor(tmp_path).propuesta(REFS)
    assert r == {"motivo": "entregables", "camino": [
        {"clase": "carpeta", "drive": DRIVE, "item": "proy1", "texto": "Proyecto Sintético"},
        {"clase": "carpeta", "drive": DRIVE, "item": "ent1", "texto": "02_Entregables"}]}


def test_con_otros_nombres_de_carpeta(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    red.carpetas["Obra/Emitidos"] = {"id": "e2", "name": "Emitidos", "folder": {},
                                     "parentReference": {"driveId": DRIVE, "id": "o1", "path": f"/drives/{DRIVE}/root:/Obra"}}
    cfg = ConfigGraph(CFG.cliente_id, CFG.tenant_id, carpeta_datos="Datos", carpeta_entregables="Emitidos")
    r = _editor(tmp_path, cfg).propuesta([_ref("sp:Obra/Datos/b.dxf")])
    assert r["motivo"] == "entregables" and r["camino"][-1]["item"] == "e2"


def test_si_no_existe_entregables_no_se_crea_y_propone_la_ultima(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    e = _editor(tmp_path)
    assert e.propuesta(REFS) == {"motivo": "reciente", "camino": []}
    assert all(m == "GET" for m, _, _ in red.pedidos)  # solo lee: no crea carpetas


def test_nombre_libre_de_la_copia(monkeypatch, tmp_path):
    red = Graph(monkeypatch)
    red.hijos = ["plano.json", "plano_v2.json"]
    assert _editor(tmp_path).nombre_libre(DRIVE, "carpetaA", "plano.json") == {"nombre": "plano_v3.json"}


# --- copia local sin conexión ------------------------------------------------------------------

def test_copia_local_sin_pisar(tmp_path):
    assert copia_local_plano.guardar_en_carpeta(tmp_path, "plano.json", "{}") == {"archivo": "plano.json"}
    assert copia_local_plano.guardar_en_carpeta(tmp_path, "plano.json", "{}") == {"archivo": "plano.json"}  # igual
    assert copia_local_plano.guardar_en_carpeta(tmp_path, "plano.json", "{\"a\": 1}") == {"archivo": "plano (2).json"}
    assert (tmp_path / "plano.json").read_text(encoding="utf-8") == "{}"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["plano (2).json", "plano.json"]  # sin temporales


@pytest.mark.parametrize(("nombre", "texto"), [("../fuera.json", "{}"), ("plano.txt", "{}"), ("plano.json", "")])
def test_copia_local_rechaza_lo_que_no_sirve(tmp_path, nombre, texto):
    with pytest.raises(ErrorSharePoint) as info:
        copia_local_plano.guardar_en_carpeta(tmp_path / "editor", nombre, texto)
    assert info.value.estado_http == 400 and not (tmp_path / "fuera.json").exists()


# --- rutas del servidor ------------------------------------------------------------------------

@pytest.fixture
def servidor(tmp_path, monkeypatch):
    red = Graph(monkeypatch)
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html>", encoding="utf-8")
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, None, sharepoint=_editor(tmp_path))
    s = ServidorEditor(app)
    s.iniciar()
    s.red = red
    yield s
    s.detener()
    app.cerrar()


def _pedir(s, ruta, cuerpo):
    c = http.client.HTTPConnection("127.0.0.1", s.puerto, timeout=20)
    c.request("POST", ruta, json.dumps(cuerpo),
              {CABECERA_TOKEN: s.token, "Origin": s.origen, "Content-Type": "application/json"})
    r = c.getresponse()
    datos = json.loads(r.read())
    c.close()
    return r.status, datos


def test_rutas_nuevas(servidor, tmp_path):
    for ruta in ("/api/plano/copia_local", "/api/sharepoint/propuesta", "/api/sharepoint/nombre_libre"):
        assert ruta_conocida("POST", ruta)
    estado, datos = _pedir(servidor, "/api/plano/copia_local", {"nombre": "plano.json", "texto": "x" * 200_000})
    assert estado == 200 and datos == {"archivo": "plano.json"}
    assert (tmp_path / "editor" / "plano.json").stat().st_size == 200_000
    estado, datos = _pedir(servidor, "/api/sharepoint/guardar", {
        "drive": DRIVE, "carpeta": "carpetaA", "nombre": "plano.json", "texto": "{}", "item": "plano1",
        "etag": '"{plano1},1"'})
    assert estado == 200 and datos["origen"]["etag"] == '"{plano1},2"'
    estado, datos = _pedir(servidor, "/api/sharepoint/guardar", {
        "drive": DRIVE, "carpeta": "carpetaA", "nombre": "plano.json", "texto": "{}", "item": "plano1",
        "etag": '"{plano1},1"'})  # la versión de antes: alguien (aquí, el mismo) ya guardó encima
    assert estado == 412 and "cambió en SharePoint" in datos["error"]
    # Sin carpeta de entregables: la última donde se guardó (la de arriba).
    assert _pedir(servidor, "/api/sharepoint/propuesta", {"referencias": REFS}) == (200, {"motivo": "reciente", "camino": [
        {"clase": "carpeta", "drive": DRIVE, "item": "carpetaA", "texto": "02_Entregables"}]})


# --- de punta a punta contra el Graph falso (http en 127.0.0.1) ------------------------------------

def test_contra_el_graph_falso_por_http(monkeypatch, tmp_path):
    from graph_falso import DRIVE as BIBLIOTECA
    from graph_falso import GraphFalso, habilitar

    falso = GraphFalso().iniciar()
    try:
        habilitar(monkeypatch, falso)
        falso.agregar_carpeta("datos", "01_Project_Data", falso.raiz)
        falso.agregar_carpeta("ent", "02_Entregables", falso.raiz)
        e = SharePointEditor(CFG, {}, token_fn=lambda c, i: "tok", recientes=CarpetasRecientes(tmp_path / "c.json"))
        prop = e.propuesta([{"drive": BIBLIOTECA, "archivo": "sp:Proyecto Sintético/01_Project_Data/00_bloques/a.dxf"}])
        assert prop["motivo"] == "entregables"
        assert [(n["item"], n["texto"]) for n in prop["camino"]] == [("raiz", "Proyecto Sintético"),
                                                                     ("ent", "02_Entregables")]
        r = e.guardar(BIBLIOTECA, "ent", "plano.json", '{"v": 1}')
        item, etag = r["origen"]["item"], r["origen"]["etag"]
        assert r["origen"]["carpeta"] == "ent" and r["origen"]["carpeta_texto"] == "02_Entregables"
        r2 = e.guardar(BIBLIOTECA, "ent", "plano.json", '{"v": 2}', item=item, etag=etag)
        assert falso.subidas[-1][2] == etag and falso.items[item].contenido == b'{"v": 2}'
        falso.cambiar(item, b"lo de otra persona")
        with pytest.raises(ErrorSharePoint) as info:
            e.guardar(BIBLIOTECA, "ent", "plano.json", '{"v": 3}', item=item, etag=r2["origen"]["etag"])
        assert info.value.estado_http == 412 and falso.items[item].contenido == b"lo de otra persona"
        with pytest.raises(ErrorSharePoint) as info:
            e.guardar(BIBLIOTECA, "ent", "plano.json", "{}")
        assert info.value.estado_http == 409
        assert e.nombre_libre(BIBLIOTECA, "ent", "plano.json") == {"nombre": "plano_v2.json"}
        e.guardar(BIBLIOTECA, "ent", "plano.json", '{"v": 4}', reemplazar=True, item=item)
        assert falso.items[item].contenido == b'{"v": 4}' and falso.subidas[-1][2] is None
    finally:
        falso.detener()
