"""Pestañas «Selección» y «Rótulo» del panel derecho (editor_pestanas_panel.js, fase E2c), en Node con
un DOM mínimo de mentira: la pestaña inicial, el cambio con clic y con las flechas (aria-selected,
tabindex, la clase «oculta» y aria-hidden de cada sección), y que las teclas que no son de pestañas
no hacen nada. Al final, que editor.html trae las dos secciones con los contenedores de siempre y que
la pestaña oculta no usa display:none (las cajas que crecen se miden con ella cerrada).
Etapa 2: cada pestaña recuerda su desplazamiento, el contador de advertencias en «Selección» y que
editor_ui.js pasa a «Selección» desde un solo lugar (pintarPropiedades)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.editor_html import MARCADORES

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
CARPETA = Path(componedor.__file__).parent / "editor"
MODULO = CARPETA / "editor_pestanas_panel.js"

# Lo justo del DOM: dos pestañas (role="tab", data-pestana, aria-controls) y sus dos secciones.
DOM_FALSO = """
class Clases { constructor() { this.s = new Set(); }
  toggle(c, si) { if (si) this.s.add(c); else this.s.delete(c); } contains(c) { return this.s.has(c); } }
class Elemento {
  constructor(atributos = {}) { this.atributos = { ...atributos }; this.oyentes = {}; this.classList = new Clases();
    this.tabIndex = 0; this.dataset = {}; this.enfocado = false; }
  getAttribute(a) { return a in this.atributos ? this.atributos[a] : null; }
  setAttribute(a, v) { this.atributos[a] = String(v); }
  removeAttribute(a) { delete this.atributos[a]; }
  addEventListener(tipo, f) { (this.oyentes[tipo] = this.oyentes[tipo] || []).push(f); }
  disparar(tipo, ev = {}) { const e = Object.assign({ preventDefault() { e.prevenido = true; } }, ev);
    (this.oyentes[tipo] || []).forEach((f) => f(e)); return e; }
  focus() { documento.enfocado = this; }
}
const pestana = (nombre, seccion) => { const p = new Elemento({ role: "tab", "aria-controls": seccion });
  p.dataset.pestana = nombre; p.nombre = nombre; return p; };
const pestanas = [pestana("seleccion", "seccion-seleccion"), pestana("rotulo", "seccion-rotulo")];
const secciones = { "seccion-seleccion": new Elemento(), "seccion-rotulo": new Elemento() };
// El panel que se desplaza (<aside class="panel derecha">) y la lista de advertencias que llena el editor.
const panel = { scrollTop: 0 };
const li = (clase) => { const e = new Elemento(); e.classList.toggle(clase, !!clase); return e; };
const avisos = { children: [li("ninguna")] };
let alCambiarAvisos = null;
class Observador { constructor(f) { alCambiarAvisos = f; } observe() {} }
const ponerAvisos = (n) => { avisos.children = n ? Array.from({ length: n }, () => li("aviso")) : [li("ninguna")];
  alCambiarAvisos && alCambiarAvisos([{ type: "childList" }]); };
const contador = () => ({ texto: pestanas[0].getAttribute("data-avisos"), titulo: pestanas[0].getAttribute("title"),
  descripcion: pestanas[0].getAttribute("aria-description"), rotulo: pestanas[1].getAttribute("data-avisos") });
const lista = { querySelectorAll: (sel) => (sel === '[role="tab"]' ? pestanas : []),
  closest: (sel) => (sel === ".panel" ? panel : null) };
const documento = { enfocado: null, querySelector: (sel) => (sel === ".pestanas-panel" ? lista : null),
  getElementById: (id) => (id === "advertencias" ? avisos : secciones[id] || null) };
const estado = () => ({
  activa: control.activa(),
  seleccionadas: pestanas.map((p) => p.getAttribute("aria-selected")),
  tabindex: pestanas.map((p) => p.tabIndex),
  ocultas: Object.keys(secciones).filter((k) => secciones[k].classList.contains("oculta")),
  aria_hidden: Object.keys(secciones).map((k) => secciones[k].getAttribute("aria-hidden")),
  foco: documento.enfocado ? documento.enfocado.nombre : null,
});
const tecla = (i, key) => pestanas[i].disparar("keydown", { key });
const control = P.conectar(documento, Observador);
"""


def js(codigo: str):
    script = (f"const P = require({json.dumps(str(MODULO))});" + DOM_FALSO +
              f"const salida = (function () {{ {codigo} }})();"
              "process.stdout.write(JSON.stringify(salida));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8",
                       check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


SELECCION = {"activa": "seleccion", "seleccionadas": ["true", "false"], "tabindex": [0, -1],
             "ocultas": ["seccion-rotulo"], "aria_hidden": ["false", "true"]}
ROTULO = {"activa": "rotulo", "seleccionadas": ["false", "true"], "tabindex": [-1, 0],
          "ocultas": ["seccion-seleccion"], "aria_hidden": ["true", "false"]}


def _sin_foco(e):
    return {k: v for k, v in e.items() if k != "foco"}


def test_al_abrir_queda_seleccion():
    e = js("return estado();")
    assert _sin_foco(e) == SELECCION
    assert e["foco"] is None  # al abrir no se roba el foco


def test_clic_cambia_de_pestana_y_vuelve():
    r = js('pestanas[1].disparar("click"); const a = estado(); pestanas[0].disparar("click"); return [a, estado()];')
    assert _sin_foco(r[0]) == ROTULO
    assert _sin_foco(r[1]) == SELECCION


def test_clic_en_la_activa_no_cambia_nada():
    assert _sin_foco(js('pestanas[0].disparar("click"); return estado();')) == SELECCION


@pytest.mark.parametrize("desde, tecla, esperado", [
    (0, "ArrowRight", "rotulo"),
    (1, "ArrowRight", "seleccion"),  # da la vuelta
    (0, "ArrowLeft", "rotulo"),      # da la vuelta
    (1, "ArrowLeft", "seleccion"),
    (1, "Home", "seleccion"),
    (0, "End", "rotulo"),
])
def test_flechas_inicio_y_fin(desde, tecla, esperado):
    r = js(f'control.mostrar(pestanas[{desde}].nombre); const e = tecla({desde}, "{tecla}"); '
           'return [estado(), !!e.prevenido];')
    estado, prevenido = r
    assert estado["activa"] == esperado
    assert estado["foco"] == esperado  # el foco va con la pestaña
    assert _sin_foco(estado) == (ROTULO if esperado == "rotulo" else SELECCION)
    assert prevenido  # la flecha no desplaza el panel


@pytest.mark.parametrize("tecla", ["ArrowUp", "ArrowDown", "Enter", " ", "Tab", "a"])
def test_otras_teclas_no_cambian_nada(tecla):
    r = js(f'const e = tecla(0, {json.dumps(tecla)}); return [estado(), !!e.prevenido];')
    assert _sin_foco(r[0]) == SELECCION
    assert r[1] is False


def test_mostrar_desde_el_codigo():
    r = js('const a = control.mostrar("rotulo"); const b = control.mostrar("no-existe"); return [a, b, estado()];')
    assert r[0] is True and r[1] is False
    assert _sin_foco(r[2]) == ROTULO  # un nombre que no existe no cambia nada
    assert r[2]["foco"] is None  # sin «enfocar» no mueve el foco


def test_destino_tecla():
    r = js('return [P.destinoTecla("ArrowRight", 0, 2), P.destinoTecla("ArrowLeft", 0, 2), '
           'P.destinoTecla("End", 0, 3), P.destinoTecla("Home", 2, 3), P.destinoTecla("ArrowDown", 0, 2), '
           'P.destinoTecla("ArrowRight", 0, 0)];')
    assert r == [1, 1, 2, 0, None, None]


# --- etapa 2: desplazamiento por pestaña --------------------------------------------------------------

def test_cada_pestana_recuerda_su_desplazamiento():
    r = js('panel.scrollTop = 300; pestanas[1].disparar("click"); const a = panel.scrollTop;'
           'panel.scrollTop = 900; pestanas[0].disparar("click"); const b = panel.scrollTop;'
           'pestanas[1].disparar("click"); const c = panel.scrollTop;'
           'tecla(1, "ArrowLeft"); const d = panel.scrollTop; return [a, b, c, d];')
    # «Rótulo» la primera vez arriba (0); al volver, cada una donde estaba (también con las flechas).
    assert r == [0, 300, 900, 300]


def test_mostrar_la_misma_pestana_no_mueve_el_panel():
    r = js('panel.scrollTop = 450; control.mostrar("seleccion"); pestanas[0].disparar("click"); return panel.scrollTop;')
    assert r == 450


def test_desplazamiento_desde_el_codigo():
    # Lo que hace el editor al seleccionar un detalle con «Rótulo» abierta: vuelve a «Selección» donde estaba.
    r = js('panel.scrollTop = 120; control.mostrar("rotulo"); panel.scrollTop = 700; control.mostrar("seleccion");'
           'return [panel.scrollTop, control.activa()];')
    assert r == [120, "seleccion"]


# --- etapa 2: contador de advertencias -------------------------------------------------------------

def test_contador_sin_advertencias_no_se_ve():
    assert js("return contador();") == {"texto": None, "titulo": None, "descripcion": None, "rotulo": None}


def test_contador_sigue_a_la_lista():
    r = js("ponerAvisos(3); const a = contador(); ponerAvisos(1); const b = contador();"
           "ponerAvisos(0); const c = contador(); return [a, b, c];")
    assert r[0] == {"texto": "3", "titulo": "3 advertencias", "descripcion": "3 advertencias", "rotulo": None}
    assert r[1] == {"texto": "1", "titulo": "1 advertencia", "descripcion": "1 advertencia", "rotulo": None}
    assert r[2] == {"texto": None, "titulo": None, "descripcion": None, "rotulo": None}


def test_contador_cambia_de_pestana_no_lo_borra():
    r = js('ponerAvisos(2); pestanas[1].disparar("click"); pestanas[0].disparar("click"); return contador().texto;')
    assert r == "2"


def test_contar_advertencias_y_texto():
    r = js('return [P.contarAdvertencias(null), P.contarAdvertencias({ children: [li("ninguna")] }),'
           'P.contarAdvertencias({ children: [li("aviso"), li("fuerte"), li("")] }), P.textoContador(0), P.textoContador(2)];')
    assert r == [0, 0, 3, {"texto": "", "titulo": ""}, {"texto": "2", "titulo": "2 advertencias"}]


def test_sin_pestanas_en_la_pagina_no_falla():
    r = js('return P.conectar({ querySelector: () => null, getElementById: () => null });')
    assert r is None


# --- editor.html y editor.css ------------------------------------------------------------------------

def _html():
    return (CARPETA / "editor.html").read_text(encoding="utf-8")


def _seccion(html, ident):
    inicio = html.index(f'<section id="{ident}"')
    return html[inicio:html.index("</section>", inicio)]


def test_html_dos_secciones_con_los_contenedores_de_siempre():
    html = _html()
    derecha = html[html.index('<aside class="panel derecha">'):]
    derecha = derecha[:derecha.index("</aside>")]
    seleccion, rotulo = _seccion(derecha, "seccion-seleccion"), _seccion(derecha, "seccion-rotulo")
    for ident in ["propiedades", "panel-rosa", "panel-ortofoto", "lista-plano", "advertencias"]:
        assert f'id="{ident}"' in seleccion, ident
        assert f'id="{ident}"' not in rotulo, ident
    for ident in ["panel-rotulo", "bloque-localizacion", "bloque-notas", "bloque-convenciones",
                  "btn-sacar-convencion", "panel-notas", "panel-convenciones", "panel-localizacion"]:
        assert f'id="{ident}"' in rotulo, ident
        assert f'id="{ident}"' not in seleccion, ident
    # Cada id una sola vez en toda la página.
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_html_pestanas_con_roles_y_estado_inicial():
    html = _html()
    lista = html[html.index('role="tablist"'):]
    lista = lista[:lista.index("</div>")]
    pestanas = re.findall(r"<button([^>]*)>([^<]*)</button>", lista)
    assert [t for _, t in pestanas] == ["Selección", "Rótulo"]
    (a, _), (b, _) = pestanas
    assert 'role="tab"' in a and 'aria-selected="true"' in a and 'aria-controls="seccion-seleccion"' in a
    assert 'role="tab"' in b and 'aria-selected="false"' in b and 'aria-controls="seccion-rotulo"' in b
    assert 'tabindex="-1"' in b and "tabindex" not in a
    assert 'role="tabpanel"' in _seccion(html, "seccion-seleccion")
    rotulo = html[html.index('<section id="seccion-rotulo"'):]
    assert "oculta" in rotulo[:rotulo.index(">")] and 'aria-hidden="true"' in rotulo[:rotulo.index(">")]


def test_editor_ui_pasa_a_seleccion_desde_un_solo_lugar():
    ui = (CARPETA / "editor_ui.js").read_text(encoding="utf-8")
    llamada = 'window.EditorPestanasPanel.mostrar("seleccion")'
    assert ui.count(llamada) == 1
    inicio = ui.index("  function pintarPropiedades() {")
    fin = ui.index("\n  function ", inicio + 10)
    assert inicio < ui.index(llamada) < fin  # dentro de pintarPropiedades, no en cada sitio que selecciona
    assert "EditorPestanasPanel" not in ui[:inicio - 400] + ui[fin:]


def test_en_el_plano_lleva_las_propiedades_a_la_vista():
    ui = (CARPETA / "editor_ui.js").read_text(encoding="utf-8")
    inicio = ui.index("  function seleccionarDesdeLista(id) {")
    ayuda = ui[inicio:ui.index("\n  }", inicio)]
    assert "seleccionar(id);" in ayuda
    assert ayuda.index("seleccionar(id);") < ayuda.index('getElementById("propiedades").scrollIntoView({ block: "start" })')
    lista = ui[ui.index("  function pintarListaPlano() {"):]
    lista = lista[:lista.index("\n  function ")]
    # Detalles, tablas y rosas: los tres renglones de «En el plano» pasan por ahí.
    assert lista.count("seleccionarDesdeLista(") == 3
    assert "() => seleccionar(" not in lista


def test_html_un_script_con_su_marcador():
    html = _html()
    assert MARCADORES["/*@@JS_PESTANAS_PANEL@@*/"] == "editor_pestanas_panel.js"
    assert html.count("/*@@JS_PESTANAS_PANEL@@*/") == 1
    # Después del <aside> derecho: al cargar, las pestañas ya están en la página.
    assert html.index("/*@@JS_PESTANAS_PANEL@@*/") > html.index('<aside class="panel derecha">')


def test_css_la_pestana_oculta_no_usa_display_none():
    css = (CARPETA / "editor.css").read_text(encoding="utf-8")
    reglas = re.findall(r"\.seccion-pestana\.oculta\s*\{([^}]*)\}", css)
    assert reglas, "falta la regla de la pestaña oculta"
    for r in reglas:
        assert "display" not in r
        assert "visibility: hidden" in r and "height: 0" in r and "overflow: hidden" in r
