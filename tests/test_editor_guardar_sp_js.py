"""F5, R2a: la lógica de «Guardar ▸ SharePoint» del editor (editor_sharepoint.js, en Node): de dónde vino el plano,
cuándo se guarda ENCIMA (con su eTag), el cuadro de conflicto y el aviso sin conexión. Datos sintéticos."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
CARPETA_JS = Path(componedor.__file__).parent / "editor"
con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

ORIGEN = {"drive": "drvSintetico", "item": "plano1", "etag": '"{plano1},1"', "carpeta": "carpetaA", "en_raiz": False,
          "carpeta_texto": "02_Entregables", "nombre": "Plano.json", "otra": "se quita"}


def js(codigo: str):
    script = (f"const P = require({json.dumps(str(CARPETA_JS / 'editor_sharepoint.js'))});"
              f"const ORIGEN = {json.dumps(ORIGEN)};"
              f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@con_node
def test_origen_limpio_solo_con_sus_claves():
    r = js("""return [P.origenLimpio(ORIGEN), P.origenLimpio(Object.assign({}, ORIGEN, {etag: ""})),
      P.origenLimpio(Object.assign({}, ORIGEN, {carpeta: null})),
      P.origenLimpio(Object.assign({}, ORIGEN, {carpeta: null, en_raiz: true})), P.origenLimpio(null)];""")
    esperado = {k: v for k, v in ORIGEN.items() if k != "otra"}
    assert r[0] == esperado and r[1] is None and r[2] is None
    assert r[3] == {**esperado, "carpeta": None, "en_raiz": True} and r[4] is None


@con_node
def test_la_carpeta_del_plano_abierto_es_donde_abre_el_explorador():
    r = js("""return [P.pilaOrigen(ORIGEN), P.pilaOrigen(Object.assign({}, ORIGEN, {carpeta: null, en_raiz: true,
      carpeta_texto: ""})), P.pilaOrigen(null)];""")
    assert r == [[{"clase": "carpeta", "drive": "drvSintetico", "item": "carpetaA", "texto": "02_Entregables"}],
                 [{"clase": "carpeta", "drive": "drvSintetico", "item": None, "texto": "Biblioteca"}], []]


@con_node
def test_encima_solo_en_su_carpeta_y_con_su_nombre():
    r = js("""const aqui = {drive: "drvSintetico", item: "carpetaA"};
      const raiz = Object.assign({}, ORIGEN, {carpeta: "raizReal", en_raiz: true});
      return [P.mismoArchivo(ORIGEN, aqui, "plano.JSON"), P.mismoArchivo(ORIGEN, aqui, "Plano_v2.json"),
        P.mismoArchivo(ORIGEN, {drive: "drvSintetico", item: "otra"}, "Plano.json"),
        P.mismoArchivo(ORIGEN, {drive: "otraBiblioteca", item: "carpetaA"}, "Plano.json"),
        P.mismoArchivo(raiz, {drive: "drvSintetico", item: null}, "Plano.json"),
        P.mismoArchivo(null, aqui, "Plano.json")];""")
    assert r == [True, False, False, False, True, False]


@con_node
def test_referencias_para_la_propuesta():
    plano = {"version": 12, "dxf": [{"id": "a", "archivo": "sp:P/01_Project_Data/a.dxf", "drive": "d1", "item": "i1"},
                                    {"id": "b", "archivo": "C:/local/b.dxf"}],
             "hojas": [{"tablas": [{"archivo": "sp:P/01_Project_Data/t.xlsx", "drive": "d1", "item": "i2"}]}]}
    r = js(f"return P.referenciasParaPropuesta({json.dumps(plano)});")
    assert r == [{"drive": "d1", "archivo": "sp:P/01_Project_Data/a.dxf"},
                 {"drive": "d1", "archivo": "sp:P/01_Project_Data/t.xlsx"}]


@con_node
def test_cuadro_de_conflicto_con_los_tres_botones():
    r = js("""return [P.preguntaConflicto("Plano.json", 412), P.preguntaConflicto("Plano.json", 409)];""")
    for cuadro in r:
        assert [b["texto"] for b in cuadro["botones"]] == ["Guardar como copia", "Reemplazar de todos modos", "Cancelar"]
        assert [b["valor"] for b in cuadro["botones"]] == ["copia", "reemplazar", "cancelar"]
    assert "cambió en SharePoint después de que usted lo abrió" in r[0]["texto"]
    assert r[1]["texto"] == "Ya existe «Plano.json» en esa carpeta."


@con_node
def test_aviso_sin_conexion():
    texto = js('return P.textoSinConexion("Plano (2).json");')
    assert "NO se guardó allí" in texto and "«Plano (2).json»" in texto and "Guardar ▸ SharePoint" in texto


def test_el_panel_usa_el_etag_y_los_tres_caminos():
    """La pantalla (editor_panel_abrir.js) se prueba en Edge; aquí, que usa lo de arriba y no el confirm() de antes."""
    panel = (CARPETA_JS / "editor_panel_abrir.js").read_text(encoding="utf-8")
    for texto in ("P.mismoArchivo(", "P.preguntaConflicto(", "\"nombre_libre\"", "\"propuesta\"", "copiaLocal(",
                  "UI().antesDeGuardar(", "UI().ponerOrigenSp(r.origen)", "e.sin_conexion"):
        assert texto in panel, texto
    assert "window.confirm(\"Ya existe" not in panel
