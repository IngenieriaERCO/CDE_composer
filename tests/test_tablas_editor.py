"""«Agregar tabla» (T3): el servidor (lista, abrir, vista previa) y la lógica del editor en Node
(tamaño, tirador, advertencias, guardar y leer la versión 9). Excel inventados."""

import json
import shutil
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openpyxl
import pymupdf
import pytest
from conftest import ZONA_A1
from test_tablas import cuadro, libro, requiere_narrow
from test_tablas_con_excel import excel_falso, guardadas_propias  # noqa: F401
from test_tablas_dibujos import SIN_EXCEL, _con_foto

import componedor
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.servidor import ServidorEditor
from componedor.tablas_excel import leer_tabla
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, png_tabla

NODE = shutil.which("node")
JS = Path(componedor.__file__).parent / "editor"


@pytest.fixture
def carpetas(tmp_path):
    tablas = tmp_path / "data" / "input" / "tablas"
    (tablas / "sub").mkdir(parents=True)
    libro(tablas / "003_CUADRO.xlsx", cuadro)
    libro(tablas / "sub" / "010_PLACA.xlsx", cuadro)
    libro(tablas / "000_INDICE_TABLAS.xlsx", cuadro)
    (tablas / "~$003_CUADRO.xlsx").write_bytes(b"temporal de Excel")
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "secreto.xlsx").write_bytes((tablas / "003_CUADRO.xlsx").read_bytes())
    return tmp_path


def app_de(carpetas, con_tablas=True):
    return AplicacionEditor(carpetas / "editor" / "editor.html", ZONA_A1, None,
                            carpeta_tablas=carpetas / "data" / "input" / "tablas" if con_tablas else None)


def test_lista_sin_000_ni_temporales(carpetas):
    r = app_de(carpetas).tablas.listar()
    assert r["problema"] is None
    assert [(t["nombre"], t["archivo_plano"]) for t in r["tablas"]] == [
        ("003_CUADRO", "../data/input/tablas/003_CUADRO.xlsx"), ("010_PLACA", "../data/input/tablas/sub/010_PLACA.xlsx")]
    sin = app_de(carpetas, con_tablas=False)
    assert sin.tablas.listar()["tablas"] == [] and "carpeta_tablas" in sin.tablas.listar()["problema"]
    assert sin.estado()["tablas"] == {"disponible": False} and app_de(carpetas).estado()["tablas"]["disponible"]


@requiere_narrow
def test_abrir_y_vista_previa(carpetas):
    app = app_de(carpetas)
    f = app.tablas.abrir("../data/input/tablas/003_CUADRO.xlsx")["tabla"]
    assert (f["nombre"], f["hoja"], f["hojas"], f["rango"]) == ("003_CUADRO", "Sheet", ["Sheet"], "A1:C5")
    assert f["natural_mm"][0] > 0 and f["letra_mm"] > 2 and len(f["sha256"]) == 64
    png = app.tablas.png(f["url"].rsplit("/", 1)[1])
    assert png.startswith(b"\x89PNG")
    assert app.tablas.abrir("../data/input/tablas/003_CUADRO.xlsx", rango="A1:B2")["tabla"]["rango"] == "A1:B2"


@pytest.mark.parametrize("archivo, codigo", [
    ("../secreto.xlsx", 400), ("../../x.xlsx", 400), ("C:/Windows/win.ini", 400), ("../data/input/tablas/no.xlsx", 404),
    ("", 400), (None, 400), (3, 400),
])
def test_abrir_solo_dentro_de_la_carpeta(carpetas, archivo, codigo):
    with pytest.raises(ErrorAplicacion) as e:
        app_de(carpetas).tablas.abrir(archivo)
    assert e.value.estado_http == codigo


@requiere_narrow
def test_por_http(carpetas):
    s = ServidorEditor(app_de(carpetas), 0)
    s.iniciar()
    try:
        h = {"X-Componedor-Token": s.token, "Origin": s.origen, "Content-Type": "application/json"}

        def pedir(ruta, cuerpo=None, cabeceras=h):
            datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
            with urllib.request.urlopen(urllib.request.Request(s.origen + ruta, datos, cabeceras)) as r:
                return r.read()
        assert len(json.loads(pedir("/api/tablas"))["tablas"]) == 2
        f = json.loads(pedir("/api/tablas/abrir", {"archivo": "../data/input/tablas/003_CUADRO.xlsx"}))["tabla"]
        assert pedir(f["url"]).startswith(b"\x89PNG")
        with pytest.raises(urllib.error.HTTPError) as e:
            pedir("/api/tablas", cabeceras={})
        assert e.value.code == 403
    finally:
        s.detener()


def test_un_excel_que_no_sirve_se_explica(carpetas):
    (carpetas / "data" / "input" / "tablas" / "roto.xlsx").write_text("x", encoding="utf-8")
    with pytest.raises(ErrorAplicacion, match="No se pudo leer el Excel") as e:
        app_de(carpetas).tablas.abrir("../data/input/tablas/roto.xlsx")
    assert e.value.estado_http == 400
    assert openpyxl  # (los Excel de prueba los arma openpyxl)


# --- editor_tablas.js en Node ---------------------------------------------------------------------

def js(codigo, entrada=None):
    script = (f"const T = require({json.dumps(str(JS / 'editor_tablas.js'))});"
              f"const P8 = require({json.dumps(str(JS / 'editor_proyecto.js'))});"
              "const entrada = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              f"Promise.resolve((() => {{ {codigo} }})()).then((r) => process.stdout.write(JSON.stringify(r)));")
    r = subprocess.run([NODE, "-e", script], input=json.dumps(entrada), capture_output=True, text=True,
                       encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


pytestmark_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
T1 = {"id": "T1", "archivo": "../t.xlsx", "centro": [300, 200], "ancho": 100, "alto": None,
      "info": {"natural_mm": [200, 100], "letra_mm": 2.78, "avisos": ["A1: algo"]}}


@pytestmark_node
def test_tamano_escala_letra_y_tirador():
    r = js("const t = entrada; return [T.alto(t), T.rect(t), T.escala(t), T.letra(t), T.anchoPorTirador(t, [400, 200]),"
           " T.anchoPorTirador(t, [300, 260]), T.anchoPorTirador(t, [301, 200]), T.anchoInicial([1000, 100], [0, 0, 500, 500]),"
           " T.alto(Object.assign({}, t, {info: null, alto: 33}))];", T1)
    assert r[:4] == [50, [250, 175, 350, 225], 0.5, 1.39]
    assert r[4] == 200 and r[5] == 240 and r[6] == 10  # el centro no se mueve; mínimo 10 mm
    assert r[7] == 450 and r[8] == 33


@pytestmark_node
def test_advertencias():
    otra = dict(T1, id="T2", centro=[320, 210])
    fuera = dict(T1, id="T3", centro=[650, 300])
    r = js("return T.advertencias(entrada.t, [{id: 'det', pagina: [240, 170, 260, 180]}], entrada.z);",
           {"t": [T1, otra, fuera, dict(T1, id="T4", info={"error": "no se pudo"})], "z": list(ZONA_A1)})
    textos = [(a["nivel"], a["texto"]) for a in r]
    assert ("muy_fuerte", "No se pudo leer la tabla 'T4': no se pudo") in textos
    assert any(n == "muy_fuerte" and "'T3' se sale del área de dibujo" in t for n, t in textos)
    assert any(n == "aviso" and "letra de 1,39 mm" in t for n, t in textos)
    assert any(n == "fuerte" and "'T1' se pisa con 'det'" in t for n, t in textos)
    assert any(n == "fuerte" and "Las tablas 'T1' y 'T2' se pisan" in t for n, t in textos)
    assert any(n == "aviso" and t == "Tabla 'T1': A1: algo" for n, t in textos)


@pytestmark_node
def test_guardar_y_leer():
    r = js("const g = T.paraGuardar(entrada); const l = T.leer([g]); return [g, l, T.leer([{id: 'x'}]).errores,"
           " T.idLibre('003_PRES03_CUADRO_DE', ['003_PRES03']), T.idLibre('Tabla', [])];", T1)
    g, leido, errores, libre, simple = r
    assert g == {"id": "T1", "archivo": "../t.xlsx", "centro_mm": [300, 200], "ancho_mm": 100, "alto_mm": 50}
    assert leido["errores"] == [] and leido["tablas"][0]["centro"] == [300, 200] and leido["tablas"][0]["info"] is None
    assert errores and libre == "003_PRES03_2" and simple == "Tabla"


@pytestmark_node
def test_proyecto_version_9_solo_con_tablas():
    r = js("""const datos = {formato: 'f.json', zonas: [], detalles: []};
      const hoja = (tablas) => ({nombre: 'Hoja 1', colocaciones: [], tablas, extra: {}});
      const con = P8.objetoProyecto([hoja([T.paraGuardar(entrada)])], datos, {});
      const sin = P8.objetoProyecto([hoja([])], datos, {});
      return [con.version, con.hojas[0].tablas.length, sin.version, 'tablas' in sin.hojas[0]];""", T1)
    assert r == [9, 1, 8, False]


# --- Tablas con imágenes o dibujos: las convierte Excel, de fondo (lote D) -----------------------------

CUADRO = "../data/input/tablas/003_CUADRO.xlsx"


@requiere_narrow
def test_sin_dibujos_la_ficha_es_la_de_siempre(carpetas, excel_falso):  # noqa: F811
    pedidos = excel_falso()
    app = app_de(carpetas)
    f = app.tablas.abrir(CUADRO)["tabla"]
    tabla, fuentes = leer_tabla(carpetas / "data/input/tablas/003_CUADRO.xlsx"), cargar_fuentes()
    m = maquetar_tabla(tabla, None, fuentes)
    assert app.tablas.png(f["url"].rsplit("/", 1)[1]) == png_tabla(m, fuentes)
    assert f["avisos"] == m.avisos and f["excel"] is None and f["letra_mm"] == round(m.letra_min_mm, 4)
    assert app.tablas.convertir(CUADRO)["tabla"] | {"url": 0} == f | {"url": 0} and pedidos() == []


@requiere_narrow
def test_con_dibujos_primero_la_de_siempre_y_luego_la_de_excel(carpetas, excel_falso):  # noqa: F811
    pedidos = excel_falso()
    app = app_de(carpetas)
    antes = app.tablas.abrir(CUADRO)["tabla"]
    _con_foto(carpetas / "data/input/tablas/003_CUADRO.xlsx")
    f = app.tablas.abrir(CUADRO)["tabla"]
    assert f["excel"] == "pendiente" and pedidos() == []  # abrir nunca espera a Excel
    x = app.tablas.convertir(CUADRO, f["hoja"], f["rango"], f["sha256"])["tabla"]
    assert x["excel"] == "convertida" and len(pedidos()) == 1
    assert x["natural_mm"] == f["natural_mm"] == antes["natural_mm"]  # el sitio y el tamaño no cambian
    a, b = (app.tablas.png(y["url"].rsplit("/", 1)[1]) for y in (f, x))
    assert a != b and pymupdf.Pixmap(a).irect == pymupdf.Pixmap(b).irect
    assert app.tablas.abrir(CUADRO)["tabla"] | {"url": 0} == x | {"url": 0} and len(pedidos()) == 1  # guardada: de una vez


@requiere_narrow
def test_sin_excel_convertir_dice_por_que_y_se_ve_la_de_siempre(carpetas, excel_falso):  # noqa: F811
    excel_falso(SIN_EXCEL)
    _con_foto(carpetas / "data/input/tablas/003_CUADRO.xlsx")
    app = app_de(carpetas)
    with pytest.raises(ErrorAplicacion, match="Excel no está instalado en este equipo") as e:
        app.tablas.convertir(CUADRO)
    assert e.value.estado_http == 409 and str(carpetas) not in str(e.value)
    assert app.tablas.abrir(CUADRO)["tabla"]["excel"] == "pendiente"
    with pytest.raises(ErrorAplicacion):
        app.tablas.convertir("../secreto.xlsx")


@requiere_narrow
def test_dibujos_fuera_del_rango_se_avisan(carpetas, excel_falso):  # noqa: F811
    pedidos = excel_falso()
    _con_foto(carpetas / "data/input/tablas/003_CUADRO.xlsx", "H20")
    f = app_de(carpetas).tablas.abrir(CUADRO)["tabla"]
    assert f["excel"] is None and "1 imagen o dibujo queda fuera del rango A1:C5" in f["avisos"][-1]
    assert app_de(carpetas).tablas.abrir(CUADRO, rango="A1:M40")["tabla"]["excel"] == "pendiente" and pedidos() == []


@requiere_narrow
def test_mientras_convierte_el_servidor_atiende_lo_demas(carpetas, excel_falso, tmp_path):  # noqa: F811
    seguir = tmp_path / "seguir"
    excel_falso(f"import time\nfin = time.time() + 60\nwhile not pathlib.Path({str(seguir)!r}).exists() and time.time() < fin:"
                f" time.sleep(0.05)\n" + SIN_EXCEL)
    _con_foto(carpetas / "data/input/tablas/003_CUADRO.xlsx")
    s = ServidorEditor(app_de(carpetas), 0)
    s.iniciar()

    def pedir(ruta, cuerpo=None):
        h = {"X-Componedor-Token": s.token, "Origin": s.origen, "Content-Type": "application/json"}
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        try:
            with urllib.request.urlopen(urllib.request.Request(s.origen + ruta, datos, h), timeout=90) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        with ThreadPoolExecutor(1) as hilo:
            tarda = hilo.submit(pedir, "/api/tablas/excel", {"archivo": CUADRO})
            try:
                assert pedir("/api/estado")[0] == 200
                assert pedir("/api/tablas/abrir", {"archivo": CUADRO})[1]["tabla"]["excel"] == "pendiente"
                assert not tarda.done()
            finally:
                seguir.write_text("", encoding="utf-8")
            assert tarda.result()[0] == 409
    finally:
        s.detener()


@pytestmark_node
def test_cola_de_conversiones_de_a_una():
    r = js("""const orden = [], F = (n) => ({n, excel: 'pendiente', sha256: 's', avisos: ['v'], src: 'v', letra_mm: 1});
      let activas = 0, max = 0, pintadas = 0;
      const a = F('a'), b = F('b'), c = F('c'), d = F('d'), quitada = F('q'), sin = {n: 'x', excel: null};
      const poner = T.colaExcel(async (f) => {
        orden.push(f.n); max = Math.max(max, ++activas);
        await new Promise((r) => setTimeout(r, 5));
        activas--;
        if (f.n === 'b') throw new Error('No hay Excel.');
        return {sha256: f.n === 'd' ? 'otro' : 's', excel: 'convertida', avisos: [], src: 'nueva', letra_mm: 2, natural_mm: [9, 9]};
      }, () => pintadas++, (f) => f !== quitada);
      for (const f of [a, a, b, quitada, sin, null, {error: 'x'}, c, d]) poner(f);
      return poner(null).then(() => ({orden, max, pintadas, a, b, c, d, quitada}));""")
    assert r["orden"] == ["a", "b", "c", "d"] and r["max"] == 1 and r["pintadas"] == 4
    assert r["a"] == {"n": "a", "excel": "convertida", "sha256": "s", "avisos": [], "src": "nueva", "letra_mm": 2}
    assert (r["b"]["excel"], r["b"]["motivo"], r["b"]["src"]) == ("fallida", "No hay Excel.", "v")
    assert r["c"]["src"] == "nueva" and r["d"]["excel"] == "fallida" and r["quitada"]["excel"] == "pendiente"


@pytestmark_node
def test_lo_que_dice_una_tabla_con_dibujos():
    info = T1["info"] | {"excel": "fallida", "motivo": "«t.xlsx» no se pudo convertir con Excel: no hay."}
    r = js("return [T.advertencias([entrada], [], [0, 0, 841, 594])].concat(['pendiente', 'fallida', 'convertida', null]"
           ".map((excel) => T.textoExcel({excel})), T.textoExcel(null));", T1 | {"info": info})
    (falla,) = [a for a in r[0] if a["nivel"] == "muy_fuerte"]
    assert falla["corto"] == "La tabla 'T1' tiene dibujos: «t.xlsx» no se pudo convertir con Excel: no hay (no deja componer)."
    assert "no hay." in falla["texto"] and "Volver a leer el Excel" in falla["texto"]
    assert "Convirtiendo" in r[1] and "Sin sus dibujos" in r[2] and r[3:] == ["", "", ""]


# --- Elegir el rango: la hoja con sus encabezados (servidor) y la lógica del rango (Node) -----------

@requiere_narrow
def test_vista_de_la_hoja_para_elegir_el_rango(carpetas):
    v = app_de(carpetas).tablas.vista_hoja("../data/input/tablas/003_CUADRO.xlsx")["vista"]
    assert (v["hoja"], v["hojas"], v["rango_auto"]) == ("Sheet", ["Sheet"], "A1:C5")
    # A1 hasta 2 columnas y 2 filas más que la tabla.
    assert [c["nombre"] for c in v["columnas"]] == ["A", "B", "C", "D", "E"]
    assert [f["n"] for f in v["filas"]] == [1, 2, 3, 4, 5, 6, 7]
    oculta = [f for f in v["filas"] if f["oculta"]]
    assert [f["n"] for f in oculta] == [5] and oculta[0]["desde"] == oculta[0]["hasta"]  # una línea, sin alto
    assert v["combinadas"] == [[1, 1, 3, 1]]
    a, b = v["columnas"][0], v["columnas"][1]
    assert a["desde"] == 0 and a["hasta"] == b["desde"] and b["hasta"] > b["desde"]
    assert abs(v["columnas"][-1]["hasta"] - v["ancho_mm"]) < 0.01 and abs(v["filas"][-1]["hasta"] - v["alto_mm"]) < 0.01
    assert v["url"].startswith("/api/tablas/previa/")
    with pytest.raises(ErrorAplicacion):
        app_de(carpetas).tablas.vista_hoja("../secreto.xlsx")


@pytestmark_node
def test_rango_escrito_y_arrastrado():
    vista = {"columnas": [{"n": 1, "desde": 0, "hasta": 20, "oculta": False}, {"n": 2, "desde": 20, "hasta": 20, "oculta": True},
                          {"n": 3, "desde": 20, "hasta": 50, "oculta": False}],
             "filas": [{"n": f, "desde": (f - 1) * 5, "hasta": f * 5, "oculta": False} for f in range(1, 5)],
             "combinadas": [[1, 1, 3, 1]]}
    r = js("const v = entrada; return [T.letraColumna(1), T.letraColumna(26), T.letraColumna(27), T.letraColumna(703),"
           " T.numeroColumna('AA'), T.leerRango('$a$1 : h13'), T.leerRango('B3'), T.leerRango('A0:B2').error,"
           " T.leerRango('hola').error, T.textoRango({c0: 2, f0: 3, c1: 28, f1: 9}),"
           " T.expandirCombinadas({c0: 2, f0: 1, c1: 2, f1: 2}, v.combinadas),"
           " T.rangoDeArrastre(v, [25, 7], [45, 18]), T.rangoDeArrastre(v, [45, 18], [-5, -3]),"
           " T.rectDeRango(v, {c0: 3, f0: 2, c1: 3, f1: 3}), T.rectDeRango(v, {c0: 9, f0: 1, c1: 9, f1: 1})];", vista)
    assert r[:5] == ["A", "Z", "AA", "AAA", 27]
    assert r[5] == {"c0": 1, "f0": 1, "c1": 8, "f1": 13} and r[6] == {"c0": 2, "f0": 3, "c1": 2, "f1": 3}
    assert "filas empiezan en 1" in r[7] and "A1:H13" in r[8] and r[9] == "B3:AB9"
    assert r[10] == {"c0": 1, "f0": 1, "c1": 3, "f1": 2}  # tocar la combinada A1:C1 la incluye entera
    assert r[11] == {"c0": 3, "f0": 2, "c1": 3, "f1": 4}  # la columna oculta (B) nunca queda bajo el puntero
    assert r[12] == {"c0": 1, "f0": 1, "c1": 3, "f1": 4}  # fuera de la vista: la primera y la última
    assert r[13] == {"x0": 20, "y0": 5, "x1": 50, "y1": 15} and r[14] is None
