"""F5, R2b: el PDF junto al plano en SharePoint (lado del servidor). La subida por partes con una sesión de Graph
(reintentos, retomar tras un corte, 409/412, cancelar), la revisión de los dos archivos antes de subir, la tarea de
subida en segundo plano, el PDF hermano al abrir un plano y las rutas nuevas.

Datos sintéticos; Microsoft Graph es el falso de `graph_falso.py` (http en 127.0.0.1) y ninguna prueba sale a la red.
La dirección temporal de la sesión no aparece en ningún mensaje: se comprueba, nunca se imprime.
"""

import http.client
import json
import time
from types import SimpleNamespace

import pytest
from conftest import ZONA_A1
from graph_falso import DRIVE, GraphFalso, habilitar

from componedor import destino_plano
from componedor import graph_cliente as g
from componedor import graph_sharepoint as sp
from componedor import graph_subida as gs
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.carpetas_sharepoint import CarpetasRecientes
from componedor.componer_editor import ComposicionEditor
from componedor.graph_configuracion import ConfigGraph
from componedor.servidor import CABECERA_TOKEN, ServidorEditor, ruta_conocida
from componedor.sharepoint_editor import ErrorSharePoint, SharePointEditor

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
PDF = b"%PDF-1.7\n" + bytes(range(256)) * 10  # 2569 bytes sintéticos


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    monkeypatch.setattr(gs, "dormir", lambda s: None)
    f.entregables = f.agregar_carpeta("c_entregables", "02_Entregables", f.raiz)
    yield f
    f.detener()


@pytest.fixture
def pdf(tmp_path):
    ruta = tmp_path / "resultados" / "plano.pdf"
    ruta.parent.mkdir()
    ruta.write_bytes(PDF)
    return ruta


def _sin_direccion(texto, falso):
    """Ningún mensaje nombra la sesión ni el servidor (la dirección temporal)."""
    texto = str(texto)
    return "/sesion/" not in texto and falso.base not in texto and "127.0.0.1" not in texto


def _hijo(falso, carpeta, nombre):
    return next((falso.items[h] for h in falso.items[carpeta].hijos if falso.items[h].nombre == nombre), None)


# --- destino_plano (sin red) ------------------------------------------------------------------

def test_nombre_del_pdf():
    assert destino_plano.nombre_pdf("plano.json") == "plano.pdf"
    assert destino_plano.nombre_pdf("Plano_v2.JSON") == "Plano_v2.pdf"


def test_nombre_libre_para_los_dos():
    existentes = ["plano.json", "plano_v2.pdf"]
    assert destino_plano.siguiente_libre("plano.json", existentes) == "plano_v2.json"
    assert destino_plano.siguiente_libre("plano.json", existentes, con_pdf=True) == "plano_v3.json"


# --- graph_subida contra el Graph falso ----------------------------------------------------------

def test_sube_en_partes_sin_token_y_da_la_ficha(falso, pdf):
    avance = []
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf")
    ficha = gs.subir_en_partes(direccion, pdf, DRIVE, lambda b, t: avance.append((b, t)), trozo=1000)
    nuevo = _hijo(falso, falso.entregables, "plano.pdf")
    assert nuevo.contenido == PDF and ficha["item"] == nuevo.id and ficha["nombre"] == "plano.pdf"
    assert ficha["etag"] and ficha["drive"] == DRIVE
    assert [(i, f, t) for i, f, t, _ in falso.partes] == [(0, 999, 2569), (1000, 1999, 2569), (2000, 2568, 2569)]
    assert not any(con_token for *_, con_token in falso.partes)  # las partes van sin el token
    crear = [p for p in falso.pedidos if "createUploadSession" in p[1]]
    assert len(crear) == 1 and crear[0][0] == "POST" and crear[0][2] is True  # la sesión se pide con el token
    assert avance[-1] == (2569, 2569) and falso.canceladas == 0


def test_el_trozo_es_multiplo_de_320_kib():
    assert gs.TROZO % (320 * 1024) == 0 and gs.TROZO == 10 * 1024 * 1024


def test_tras_un_corte_sigue_desde_donde_dice_la_sesion(falso, pdf):
    falso.fallos_sesion = [None, "corte"]
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf")
    gs.subir_en_partes(direccion, pdf, DRIVE, trozo=1000)
    assert _hijo(falso, falso.entregables, "plano.pdf").contenido == PDF
    assert any(m == "GET" and "/sesion/" in r for m, r, _ in falso.pedidos)  # preguntó nextExpectedRanges


def test_un_503_se_reintenta(falso, pdf):
    falso.fallos_sesion = [503, 503]
    direccion = gs.crear_sesion("tok", DRIVE, falso.raiz, "plano.pdf")
    gs.subir_en_partes(direccion, pdf, DRIVE, trozo=1000)
    assert _hijo(falso, falso.raiz, "plano.pdf").contenido == PDF


def test_la_sesion_en_la_raiz_y_encima_de_un_archivo(monkeypatch):
    pedidos = []

    def pedir(token, url, datos=None, metodo=None, extra=None):
        pedidos.append((url, json.loads(datos), extra))
        return {"uploadUrl": "https://contoso.invalid/sesion"}
    monkeypatch.setattr(g, "_pedir", pedir)
    monkeypatch.setattr(gs.gl, "_segura", lambda u: u.startswith("https://"))
    gs.crear_sesion("tok", "drvSintetico", "root", "Plano Uno.pdf")
    gs.crear_sesion("tok", "drvSintetico", None, "plano.pdf", reemplazar=True)
    gs.crear_sesion("tok", "drvSintetico", None, "plano.pdf", item="pdf1", etag='"{pdf1},2"')
    assert pedidos[0][0].endswith("/drives/drvSintetico/root:/Plano%20Uno.pdf:/createUploadSession")
    assert pedidos[0][1] == {"item": {"@microsoft.graph.conflictBehavior": "fail"}} and pedidos[0][2] is None
    assert pedidos[1][1] == {"item": {"@microsoft.graph.conflictBehavior": "replace"}}
    assert pedidos[2][0].endswith("/drives/drvSintetico/items/pdf1/createUploadSession")
    assert pedidos[2][2] == {"If-Match": '"{pdf1},2"'}
    with pytest.raises(g.ErrorGraph):
        gs.crear_sesion("tok", "drvSintetico", None, "sub/plano.pdf")


def test_si_falla_muchas_veces_se_cancela_y_no_nombra_la_direccion(falso, pdf):
    falso.fallos_sesion = [503] * (gs.REINTENTOS + 1)
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf")
    with pytest.raises(gs.SubidaFallida) as info:
        gs.subir_en_partes(direccion, pdf, DRIVE, trozo=1000)
    assert info.value.codigo == 503 and _sin_direccion(info.value, falso)
    assert falso.canceladas == 1 and not falso.sesiones
    assert _hijo(falso, falso.entregables, "plano.pdf") is None


def test_ya_existe_409_al_crear_la_sesion(falso, pdf):
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF viejo")
    with pytest.raises(g.ErrorGraph) as info:
        gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf")
    assert info.value.codigo == 409 and _sin_direccion(info.value, falso)
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf", reemplazar=True)
    gs.subir_en_partes(direccion, pdf, DRIVE)
    assert falso.items["i_pdf"].contenido == PDF


def test_encima_con_su_etag_y_412_si_cambio(falso, pdf):
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF viejo")
    etag = falso.json_item(falso.items["i_pdf"])["eTag"]
    direccion = gs.crear_sesion("tok", DRIVE, None, "plano.pdf", item="i_pdf", etag=etag)
    ficha = gs.subir_en_partes(direccion, pdf, DRIVE, trozo=1000)
    assert falso.items["i_pdf"].contenido == PDF and ficha["etag"] != etag
    with pytest.raises(g.ErrorGraph) as info:  # la versión de antes: alguien ya lo cambió
        gs.crear_sesion("tok", DRIVE, None, "plano.pdf", item="i_pdf", etag=etag)
    assert info.value.codigo == 412


def test_409_al_final_si_aparecio_otro_con_ese_nombre(falso, pdf):
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "plano.pdf")
    falso.agregar_archivo("i_otro", "plano.pdf", falso.entregables, b"%PDF de otro")
    with pytest.raises(gs.SubidaFallida) as info:
        gs.subir_en_partes(direccion, pdf, DRIVE, trozo=1000)
    assert info.value.codigo == 409 and falso.items["i_otro"].contenido == b"%PDF de otro"


def test_una_sesion_que_no_es_segura_no_se_usa(monkeypatch):
    monkeypatch.setattr(g, "_pedir", lambda *a, **k: {"uploadUrl": "http://otro.invalid/sesion/abc"})
    with pytest.raises(g.ErrorGraph) as info:
        gs.crear_sesion("tok", "drvSintetico", None, "plano.pdf")
    assert info.value.codigo == 502 and "otro.invalid" not in str(info.value)


def test_el_mensaje_de_graph_con_una_direccion_no_se_repite():
    texto = gs._texto(500, {"error": {"message": "Vea https://contoso.invalid/sesion/abc"}})
    assert "http" not in texto and "contoso" not in texto
    assert gs._texto(503, {"error": {"message": "Ocupado."}}) == "SharePoint respondió 503 al subir el PDF: Ocupado."


def test_un_pdf_vacio_no_se_sube(falso, tmp_path):
    vacio = tmp_path / "vacio.pdf"
    vacio.write_bytes(b"")
    direccion = gs.crear_sesion("tok", DRIVE, falso.entregables, "vacio.pdf")
    with pytest.raises(gs.SubidaFallida):
        gs.subir_en_partes(direccion, vacio, DRIVE)
    assert falso.canceladas == 1


# --- ficha_en_carpeta ----------------------------------------------------------------------------

def test_ficha_en_carpeta(falso):
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF")
    ficha = sp.ficha_en_carpeta("tok", DRIVE, falso.entregables, "plano.pdf")
    assert ficha["item"] == "i_pdf" and ficha["etag"] == falso.json_item(falso.items["i_pdf"])["eTag"]
    assert sp.ficha_en_carpeta("tok", DRIVE, falso.entregables, "otro.pdf") is None
    assert sp.ficha_en_carpeta("tok", DRIVE, "root", "Proyecto Sintético") is None  # una carpeta no cuenta
    with pytest.raises(g.ErrorGraph):
        sp.ficha_en_carpeta("tok", DRIVE, "root", "a/b.pdf")


# --- SharePointEditor --------------------------------------------------------------------------

def _editor(tmp_path):
    return SharePointEditor(CFG, {}, token_fn=lambda c, interactivo: "tok",
                            recientes=CarpetasRecientes(tmp_path / "carpetas.json"))


def _terminar(e, ident, limite_s=20):
    fin = time.monotonic() + limite_s
    while (s := e.subida(ident))["estado"] == "en_curso":
        assert time.monotonic() < fin, "la subida no terminó"
        time.sleep(0.02)
    return s


def test_revisar_destino(falso, tmp_path):
    falso.agregar_archivo("i_plano", "plano.json", falso.entregables, b"{}")
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF")
    e = _editor(tmp_path)
    etag_plano = falso.json_item(falso.items["i_plano"])["eTag"]
    archivos = [{"nombre": "plano.json", "etag": etag_plano}, {"nombre": "plano.pdf", "etag": None}]
    assert e.revisar_destino(DRIVE, falso.entregables, archivos) == {"conflictos": ["plano.pdf"]}
    etag_pdf = falso.json_item(falso.items["i_pdf"])["eTag"]
    archivos[1]["etag"] = etag_pdf
    assert e.revisar_destino(DRIVE, falso.entregables, archivos) == {"conflictos": []}
    falso.cambiar("i_plano", b'{"otro": 1}')  # alguien lo cambió
    assert e.revisar_destino(DRIVE, falso.entregables, archivos) == {"conflictos": ["plano.json"]}
    assert e.revisar_destino(DRIVE, falso.entregables, [{"nombre": "nuevo.json"}, {"nombre": "nuevo.pdf"}]) == {
        "conflictos": []}


@pytest.mark.parametrize("archivos", [None, [], [{}, {}, {}], ["plano.json"], [{"nombre": "plano.exe"}]])
def test_revisar_destino_rechaza_lo_que_no_sirve(falso, tmp_path, archivos):
    with pytest.raises(ErrorSharePoint) as info:
        _editor(tmp_path).revisar_destino(DRIVE, falso.entregables, archivos)
    assert info.value.estado_http == 400


def test_subir_pdf_en_segundo_plano(falso, tmp_path, pdf):
    e = _editor(tmp_path)
    ident = e.subir_pdf(pdf, DRIVE, falso.entregables, "plano.pdf")["subida"]
    fin = _terminar(e, ident)
    assert fin["estado"] == "terminada" and fin["bytes"] == fin["total"] == len(PDF)
    origen = fin["resultado"]["origen"]
    assert fin["resultado"]["nombre"] == "plano.pdf" and falso.items[origen["item"]].contenido == PDF
    assert _sin_direccion(json.dumps(fin), falso)
    # Encima con su eTag: va; con el de antes, 412 con un texto en español y sin tocarlo.
    etag = origen["etag"]
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, None, "plano.pdf", origen["item"], etag)["subida"])
    assert fin["estado"] == "terminada"
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, None, "plano.pdf", origen["item"], etag)["subida"])
    assert fin["estado"] == "fallida" and fin["codigo"] == 412 and "cambió en SharePoint" in fin["error"]


def test_subir_pdf_si_ya_existe_y_si_se_corta(falso, tmp_path, pdf, monkeypatch):
    e = _editor(tmp_path)
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF")
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, falso.entregables, "plano.pdf")["subida"])
    assert fin["codigo"] == 409 and "Ya existe" in fin["error"] and falso.items["i_pdf"].contenido == b"%PDF"
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, falso.entregables, "plano.pdf", reemplazar=True)["subida"])
    assert fin["estado"] == "terminada" and falso.items["i_pdf"].contenido == PDF
    falso.fallos_sesion = [503] * (gs.REINTENTOS + 1)
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, falso.entregables, "otro.pdf")["subida"])
    assert fin["estado"] == "fallida" and _sin_direccion(fin["error"], falso)
    assert "respondió 503" in fin["error"] and "conexión" not in fin["error"]  # Graph respondió: no es la red

    def sin_red(*a, **k):
        raise g.SinConexion("Sin conexión con Microsoft Graph.")
    monkeypatch.setattr(gs, "crear_sesion", sin_red)
    fin = _terminar(e, e.subir_pdf(pdf, DRIVE, falso.entregables, "otro.pdf")["subida"])
    assert fin["codigo"] == 503 and "conexión" in fin["error"]


@pytest.mark.parametrize(("args", "texto"), [
    (("plano.json", None, None), "pdf"),  # solo .pdf
    (("plano.pdf", "i_x", None), "eTag"),  # encima sin su versión
    (("plano.pdf", "../x", '"{x},1"'), ""),
])
def test_subir_pdf_rechaza_lo_que_no_sirve(falso, tmp_path, pdf, args, texto):
    nombre, item, etag = args
    with pytest.raises(ErrorSharePoint) as info:
        _editor(tmp_path).subir_pdf(pdf, DRIVE, falso.entregables, nombre, item, etag)
    assert info.value.estado_http == 400 and texto.lower() in info.value.mensaje.lower()


def test_una_subida_que_no_existe(tmp_path):
    with pytest.raises(ErrorSharePoint) as info:
        _editor(tmp_path).subida("s-99")
    assert info.value.estado_http == 404


def test_pdf_hermano(falso, tmp_path):
    e = _editor(tmp_path)
    origen = {"drive": DRIVE, "item": "i_plano", "nombre": "plano.json", "carpeta": falso.entregables}
    assert e._pdf_hermano(origen) is None
    falso.agregar_archivo("i_pdf", "plano.pdf", falso.entregables, b"%PDF")
    assert e._pdf_hermano(origen)["item"] == "i_pdf"
    assert e._pdf_hermano(None) is None and e._pdf_hermano({"drive": DRIVE}) is None
    assert e._pdf_hermano(dict(origen, drive="no válido")) is None  # no se pudo leer: no impide abrir


def test_nombre_libre_con_el_pdf(falso, tmp_path):
    falso.agregar_archivo("i_plano", "plano.json", falso.entregables, b"{}")
    falso.agregar_archivo("i_pdf2", "plano_v2.pdf", falso.entregables, b"%PDF")
    e = _editor(tmp_path)
    assert e.nombre_libre(DRIVE, falso.entregables, "plano.json") == {"nombre": "plano_v2.json"}
    assert e.nombre_libre(DRIVE, falso.entregables, "plano.json", con_pdf=True) == {"nombre": "plano_v3.json"}


# --- el PDF de una composición -----------------------------------------------------------------

def _composicion(tmp_path):
    return ComposicionEditor(tmp_path / "editor", tmp_path / "resultados", tmp_path / "formato.json")


def test_pdf_de_una_composicion(tmp_path, pdf):
    c = _composicion(tmp_path)
    c._tareas["t1"] = SimpleNamespace(datos={"hoja": None})
    c._tareas["t2"] = SimpleNamespace(datos={"hoja": 2})  # solo una hoja
    c._tareas["t3"] = SimpleNamespace(datos={"hoja": None})  # sin PDF
    c._pdf.update({"t1": pdf, "t2": pdf})
    assert c.pdf_de("t1") == pdf
    for ident, estado in (("t2", 409), ("t3", 409), ("nada", 404), (None, 400)):
        with pytest.raises(ErrorAplicacion) as info:
            c.pdf_de(ident)
        assert info.value.estado_http == estado
    pdf.unlink()
    with pytest.raises(ErrorAplicacion) as info:
        c.pdf_de("t1")
    assert info.value.estado_http == 404


# --- rutas del servidor --------------------------------------------------------------------------

@pytest.fixture
def servidor(tmp_path, falso):
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html>", encoding="utf-8")
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, None, sharepoint=_editor(tmp_path))
    s = ServidorEditor(app)
    s.iniciar()
    s.app = app
    yield s
    s.detener()
    app.cerrar()


def _pedir(s, metodo, ruta, cuerpo=None):
    c = http.client.HTTPConnection("127.0.0.1", s.puerto, timeout=20)
    c.request(metodo, ruta, json.dumps(cuerpo) if cuerpo is not None else None,
              {CABECERA_TOKEN: s.token, "Origin": s.origen, "Content-Type": "application/json"})
    r = c.getresponse()
    datos = json.loads(r.read())
    c.close()
    return r.status, datos


def test_rutas_nuevas(servidor, falso, pdf):
    for ruta in ("/api/sharepoint/revisar_destino", "/api/sharepoint/subir_pdf"):
        assert ruta_conocida("POST", ruta)
    assert ruta_conocida("GET", "/api/sharepoint/subidas/s-1")
    assert not ruta_conocida("GET", "/api/sharepoint/subidas/../x")
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/revisar_destino", {
        "drive": DRIVE, "carpeta": falso.entregables, "archivos": [{"nombre": "plano.json"}, {"nombre": "plano.pdf"}]})
    assert (estado, datos) == (200, {"conflictos": []})
    # Sin «Componer PDF» en este servidor no hay PDF que subir.
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/subir_pdf", {
        "tarea": "t1", "drive": DRIVE, "carpeta": falso.entregables, "nombre": "plano.pdf"})
    assert estado == 409
    assert _pedir(servidor, "GET", "/api/sharepoint/subidas/s-99")[0] == 404
    # Con una composición terminada: solo su id; el servidor busca el PDF.
    def pdf_de(t):
        if t != "t1":
            raise ErrorAplicacion(404, "No existe esa composición.")
        return pdf
    c = SimpleNamespace(pdf_de=pdf_de, cerrar=lambda: None)
    servidor.app.componer = c
    estado, datos = _pedir(servidor, "POST", "/api/sharepoint/subir_pdf", {
        "tarea": "t1", "drive": DRIVE, "carpeta": falso.entregables, "nombre": "plano.pdf"})
    assert estado == 200
    fin = time.monotonic() + 20
    while (r := _pedir(servidor, "GET", "/api/sharepoint/subidas/" + datos["subida"])[1])["estado"] == "en_curso":
        assert time.monotonic() < fin
        time.sleep(0.02)
    assert r["estado"] == "terminada" and _hijo(falso, falso.entregables, "plano.pdf").contenido == PDF
    assert _pedir(servidor, "POST", "/api/sharepoint/subir_pdf", {
        "tarea": "otra", "drive": DRIVE, "carpeta": falso.entregables, "nombre": "x.pdf"})[0] == 404
