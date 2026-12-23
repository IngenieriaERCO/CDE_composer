"""«Abrir» y «Guardar»: la lógica del explorador (editor_sharepoint.js, en Node) y la barra."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.editor_html import MARCADORES

NODE = shutil.which("node")
CARPETA_JS = Path(componedor.__file__).parent / "editor"


def js(codigo: str):
    script = (f"const P = require({json.dumps(str(CARPETA_JS / 'editor_sharepoint.js'))});"
              f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8",
                       check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")


@con_node
def test_visibles_carpetas_primero_y_solo_el_tipo_pedido():
    codigo = """const e = [{nombre: "b10.dxf"}, {nombre: "nota.pdf"}, {nombre: "Zeta", es_carpeta: true},
        {nombre: "B2.DXF"}, {nombre: "Alfa", es_carpeta: true}];
      return [P.visibles(e, "bloque", false).map((x) => x.nombre), P.visibles(e, "plano", true).map((x) => x.nombre)];"""
    assert js(codigo) == [["Alfa", "Zeta", "B2.DXF", "b10.dxf"], ["Alfa", "Zeta"]]


@con_node
def test_nombre_de_guardado_tamano_y_porcentaje():
    codigo = """return [P.nombreDeGuardado("plano: 1/2"), P.nombreDeGuardado("a.JSON"), P.nombreDeGuardado(" .. "),
      P.tamanoTexto(500), P.tamanoTexto(3 * 1024 * 1024), P.porcentaje(5, 10), P.porcentaje(5, 0)];"""
    assert js(codigo) == ["plano_ 1_2.json", "a.json", "", "1 KB", "3,0 MB", 50, None]


@con_node
def test_cada_tipo_usa_un_boton_que_existe_en_la_barra():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    for boton in js("return Object.values(P.TIPOS).map((t) => t.boton).filter(Boolean);"):
        assert f'id="{boton}"' in html


def test_la_barra_tiene_abrir_y_guardar_y_los_de_antes_quedan_ocultos():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    barra = html[:html.index("</header>")]
    ocultos = barra[barra.index('class="origenes-locales" hidden'):]
    visibles = barra[:barra.index('class="origenes-locales" hidden')]
    assert re.search(r'id="btn-menu-abrir"', visibles) and re.search(r'id="btn-menu-guardar"', visibles)
    for ident in ("btn-abrir", "btn-guardar", "btn-agregar-bloque", "btn-agregar-tabla",
                  "btn-cargar-ortofoto"):
        assert f'id="{ident}"' in ocultos and f'id="{ident}"' not in visibles
    assert MARCADORES["/*@@JS_PANEL_ABRIR@@*/"] == "editor_panel_abrir.js"



def test_ya_no_hay_panel_del_proyecto_ni_aviso_al_abrir_de_este_equipo():
    """F5, R1b (ajuste): sin «Proyecto de SharePoint»; «Este equipo» abre como siempre, sin aviso."""
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    assert "panel-proyecto" not in html and "PANEL_PROYECTO" not in html
    assert "editor_panel_proyecto.js" not in MARCADORES.values()
    abrir = (CARPETA_JS / "editor_panel_abrir.js").read_text(encoding="utf-8")
    assert "confirm(P.AVISO_LOCAL" not in abrir and "EditorPanelProyecto" not in abrir
    assert '"inicio"' in abrir and "caminoDe(pila)" in abrir
