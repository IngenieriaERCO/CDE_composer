"""Grupos plegables del panel «Selección» (editor_grupos.js, v0.0.2 lote B), en Node con un DOM mínimo de mentira:
qué grupos salen y en qué orden, cuáles empiezan abiertos, que se recuerdan al rearmar el panel, y que el cursor no
se pierde (Enter, Tab, clic en otro control, repintado a media escritura) ni se queda donde estorba (clic fuera del
panel, casillas con el ratón). Al final, que editor_ui.js conserva los botones de siempre en su lugar.
El navegador de verdad se prueba en Edge, fuera de git."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.editor_html import MARCADORES

NODE = shutil.which("node")
CARPETA = Path(componedor.__file__).parent / "editor"
MODULO = CARPETA / "editor_grupos.js"
con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

# Lo justo del DOM: árbol, foco, eventos con captura y selectores por etiqueta («input, button»).
DOM_FALSO = """
class Event { constructor(tipo, o = {}) { Object.assign(this, { type: tipo }, o); this.parado = false; }
  stopImmediatePropagation() { this.parado = true; } }
globalThis.Event = Event;
class Nodo {
  constructor(t) { this.tagName = t.toUpperCase(); this.children = []; this.parentNode = null; this.oyentes = []; this.id = "";
    this.propio = ""; this.type = t === "input" ? "text" : ""; this.value = ""; this.disabled = false; this.open = false; this.datos = {}; }
  setAttribute(a, v) { this.datos[a] = v; }
  set textContent(v) { this.propio = v; }
  get textContent() { return this.propio + this.children.map((h) => h.textContent).join(""); }
  append(...n) { for (const h of n) { h.parentNode = this; this.children.push(h); } }
  replaceChildren(...n) {
    const a = doc.activeElement;
    if (this.contains(a) && a !== this) { // como Edge: al quitar un campo a medio escribir avisa su cambio
      if (a.sinAplicar) { a.sinAplicar = false; a.dispatchEvent(new Event("change")); }
      doc.activeElement = doc.body;
    }
    for (const h of this.children) h.parentNode = null;
    this.children = []; this.append(...n); }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  todos() { return this.children.flatMap((h) => [h, ...h.todos()]); }
  querySelectorAll(s) { const t = s.toUpperCase().split(", "); return this.todos().filter((n) => t.includes(n.tagName)); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  closest(s) { const t = s.toUpperCase().split(", "); for (let n = this; n; n = n.parentNode) if (t.includes(n.tagName)) return n; return null; }
  addEventListener(tipo, f, captura = false) { this.oyentes.push({ tipo, f, captura }); }
  dispatchEvent(ev) { ev.target = this; const camino = []; for (let n = this; n; n = n.parentNode) camino.push(n);
    const correr = (n, cap) => { for (const o of n.oyentes) if (!ev.parado && o.tipo === ev.type && o.captura === cap) o.f(ev); };
    for (const n of [...camino].reverse()) correr(n, true);
    for (const n of camino) correr(n, false); }
  focus() { if (!this.disabled && doc.contains(this)) doc.activeElement = this; }
  blur() { if (this.sinAplicar) { this.sinAplicar = false; this.dispatchEvent(new Event("change")); }
    if (doc.activeElement === this) doc.activeElement = doc.body; this.dispatchEvent(new Event("focusout")); }
  select() { this.seleccionado = true; }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  click() { this.dispatchEvent(new Event("click")); if (this.tagName === "SUMMARY") this.parentNode.open = !this.parentNode.open; }
}
const doc = new Nodo("documento"); doc.body = new Nodo("body"); doc.append(doc.body);
doc.createElement = (t) => new Nodo(t); doc.activeElement = doc.body;
const panel = new Nodo("div"), hoja = new Nodo("svg"); doc.body.append(panel, hoja);
let tareas = []; const control = G.crear(doc, panel, (f) => tareas.push(f));
const turno = () => { const t = tareas; tareas = []; t.forEach((f) => f()); };
const hecho = [];
// Un objeto con dos medidas, una casilla y dos botones; cada cambio vuelve a armar el panel, como el editor.
const nuevo = (id) => ({ id, x: "1", y: "2", marcada: false });
const fila = (o, k, etiqueta) => { const f = new Nodo("div"), l = new Nodo("label"), i = new Nodo("input"); l.textContent = etiqueta; i.value = o[k];
  i.addEventListener("change", () => { o[k] = i.value; hecho.push(o.id + "." + k + "=" + i.value); pintar(o); }); f.append(l, i); return f; };
const boton = (o, t, id = "") => { const b = new Nodo("button"); b.textContent = t; b.id = id; b.addEventListener("click", () => { hecho.push(t); pintar(o); }); return b; };
const casilla = (o) => { const c = new Nodo("input"); c.type = "checkbox"; c.id = "marca"; c.addEventListener("change", () => pintar(o)); return c; };
const pintar = (o) => control.pintar(o, o.id, [boton(o, "Quitar"), ...control.armar({ orden: [boton(o, "Traer al frente")],
  posicion: [fila(o, "x", "X (mm)"), fila(o, "y", "Y (mm)")], titulo: [casilla(o)], ventana: [] })]);
const campo = (k) => panel.querySelectorAll("input")[k];
const titulo = (t) => panel.querySelectorAll("summary").find((s) => s.textContent === t);
const conTexto = (t) => panel.querySelectorAll("button").find((b) => b.textContent === t);
const escribir = (n, v) => { n.value = v; n.sinAplicar = true; n.dispatchEvent(new Event("input")); };
const tecla = (n, key, shiftKey = false) => n.dispatchEvent(new Event("keydown", { key, shiftKey }));
const pulsar = (n, x = 0) => n.dispatchEvent(new Event("pointerdown", { button: 0, clientX: x, clientY: 0 }));
const soltar = (x = 0) => panel.dispatchEvent(new Event("pointerup", { button: 0, clientX: x, clientY: 0 }));
const enFoco = () => { const a = doc.activeElement; return a.tagName === "INPUT" && !a.id ? a.parentNode.querySelector("label").textContent : a.id || a.propio || a.tagName; };
const abiertos = () => panel.querySelectorAll("details").map((d) => d.datos["data-grupo"] + (d.open ? "+" : "-"));
const a = nuevo("a"), b = nuevo("b");
"""


def js(codigo: str):
    script = (f"const G = require({json.dumps(str(MODULO))});" + DOM_FALSO +
              f"const salida = (function () {{ {codigo} }})();"
              "process.stdout.write(JSON.stringify(salida));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# --- grupos ---------------------------------------------------------------------------------------------

@con_node
def test_grupos_orden_y_cuales_empiezan_abiertos():
    assert js("return G.GRUPOS.map((g) => [g.titulo, g.abierto]);") == [
        ["Escala", True], ["Posición y medidas", True], ["Ventana y recuadro", False],
        ["Ortofoto y cuadrícula", False], ["Título y etiqueta", False], ["Orden", False]]


@con_node
def test_solo_salen_los_grupos_con_algo_y_en_su_orden():
    # Se piden desordenados; «ventana» va vacío y los demás faltan.
    assert js("pintar(a); return abiertos();") == ["posicion+", "titulo-", "orden-"]
    assert js("return control.armar({ escala: [null, false] }).length;") == 0


@con_node
def test_recuerda_los_abiertos_al_rearmar_y_con_otro_objeto():
    r = js('pintar(a); titulo("Orden").click(); titulo("Posición y medidas").click(); const antes = abiertos();'
           'pintar(a); const mismo = abiertos(); pintar(b); return [antes, mismo, abiertos()];')
    assert r == [["posicion-", "titulo-", "orden+"]] * 3


# --- el cursor --------------------------------------------------------------------------------------------

@con_node
def test_enter_aplica_y_deja_el_cursor_en_el_campo():
    r = js('pintar(a); const viejo = campo(0); pulsar(viejo); viejo.focus(); escribir(viejo, "60"); viejo.setSelectionRange(2, 2);'
           'viejo.sinAplicar = false; viejo.dispatchEvent(new Event("change"));'
           'return [a.x, enFoco(), campo(0) !== viejo, campo(0).selectionStart];')
    assert r == ["60", "X (mm)", True, 2]


@con_node
@pytest.mark.parametrize("desde, shift, esperado", [(0, False, "Y (mm)"), (1, True, "X (mm)"),
                                                     (1, False, "Título y etiqueta")])
def test_tab_pasa_al_siguiente_aunque_el_panel_se_rearme(desde, shift, esperado):
    # El último caso: lo de un grupo cerrado se salta, pero su título sí recibe el foco.
    r = js(f'pintar(a); const n = campo({desde}); n.focus(); escribir(n, "7"); tecla(n, "Tab", {json.dumps(shift)});'
           'n.blur(); turno(); return enFoco();')
    assert r == esperado


@con_node
def test_tab_no_salta_a_los_controles_de_un_grupo_cerrado():
    r = js('pintar(a); const n = titulo("Título y etiqueta"); n.focus(); tecla(n, "Tab"); pintar(a); return enFoco();')
    assert r == "Orden"  # no la casilla de adentro


@con_node
def test_clic_en_otro_campo_despues_de_escribir():
    r = js('pintar(a); const n = campo(0); n.focus(); escribir(n, "7"); pulsar(campo(1)); n.blur(); soltar(); return [a.x, enFoco()];')
    assert r == ["7", "Y (mm)"]


@con_node
def test_clic_en_un_boton_o_en_un_grupo_despues_de_escribir_no_se_pierde():
    r = js('pintar(a); let n = campo(0); n.focus(); escribir(n, "7"); pulsar(conTexto("Quitar")); n.blur(); soltar();'
           'n = campo(0); n.focus(); escribir(n, "8"); pulsar(titulo("Orden")); n.blur(); soltar(); return [hecho, abiertos()];')
    assert r == [["a.x=7", "Quitar", "a.x=8"], ["posicion+", "titulo-", "orden+"]]


@con_node
def test_si_el_panel_no_se_rearmo_o_el_raton_se_movio_no_hay_clic_de_mas():
    assert js('pintar(a); pulsar(conTexto("Quitar")); soltar(); return hecho;') == []  # ese clic lo da el navegador
    assert js('pintar(a); pulsar(conTexto("Quitar")); pintar(a); soltar(30); return hecho;') == []


@con_node
def test_repintado_a_media_escritura_conserva_lo_escrito_sin_aplicarlo():
    base = 'pintar(a); const n = campo(0); pulsar(n); n.focus(); escribir(n, "12"); pintar(a); '
    assert js(base + 'return [a.x, campo(0).value, enFoco(), hecho];') == ["1", "12", "X (mm)", []]
    # Después, Enter o salir del campo sin escribir más lo aplican, una sola vez.
    assert js(base + 'tecla(campo(0), "Enter"); return [a.x, hecho];') == ["12", ["a.x=12"]]
    assert js(base + 'campo(0).blur(); return [a.x, hecho];') == ["12", ["a.x=12"]]
    assert js(base + 'pintar(a); campo(0).blur(); return hecho;') == ["a.x=12"]  # dos repintados seguidos


@con_node
def test_clic_fuera_aplica_lo_escrito_al_objeto_de_antes_y_suelta_el_cursor():
    r = js('pintar(a); const n = campo(0); pulsar(n); n.focus(); escribir(n, "50"); pulsar(hoja); pintar(b); return [a.x, b.x, hecho, enFoco()];')
    assert r == ["50", "1", ["a.x=50"], "BODY"]
    # Sin nada escrito, un clic en la hoja tampoco deja el cursor en el campo: las flechas mueven el detalle.
    assert js('pintar(a); pulsar(campo(0)); campo(0).focus(); pulsar(hoja); pintar(a); return enFoco();') == "BODY"


@con_node
def test_casilla_con_el_raton_suelta_el_foco_y_con_el_teclado_lo_conserva():
    base = 'pintar(a); titulo("Título y etiqueta").click(); const c = campo(2); '
    assert js(base + 'pulsar(c); c.focus(); c.dispatchEvent(new Event("change")); return enFoco();') == "BODY"
    assert js(base + 'c.focus(); tecla(c, " "); c.dispatchEvent(new Event("change")); return enFoco();') == "marca"


@con_node
def test_con_otro_objeto_no_se_repone_el_cursor():
    assert js('pintar(a); pulsar(campo(0)); campo(0).focus(); pintar(b); return enFoco();') == "BODY"
    # Deshacer crea otro objeto con el mismo id: es el mismo detalle.
    assert js('pintar(a); pulsar(campo(0)); campo(0).focus(); pintar(nuevo("a")); return enFoco();') == "X (mm)"


# --- editor.html, editor_ui.js ----------------------------------------------------------------------------

def _ui():
    return (CARPETA / "editor_ui.js").read_text(encoding="utf-8")


def _funcion(cabecera):
    ui = _ui()
    inicio = ui.index("  function " + cabecera)
    return ui[inicio:ui.index("\n  }\n", inicio)]


def test_html_un_script_antes_de_la_interfaz():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    assert MARCADORES["/*@@JS_GRUPOS@@*/"] == "editor_grupos.js"
    assert html.count("/*@@JS_GRUPOS@@*/") == 1
    assert html.index('id="propiedades"') < html.index("/*@@JS_GRUPOS@@*/") < html.index("/*@@JS_UI@@*/")
    assert not re.search(r"https?://|xmlns|<img|<link|<script", MODULO.read_text(encoding="utf-8"))


# Los botones que van arriba (siempre a la vista) en cada tipo; el último, «Quitar», sale en rojo.
@pytest.mark.parametrize("cabecera, arriba, en_grupos", [
    ("pintarPropiedades() {", ["Centrar", "Quitar"], []),
    ("pintarPropiedadesVentana(c)", ["Centrar", "Quitar"],
     ["Otra ventana de este detalle", "Rosa de este detalle", "Quitar ventana"]),
    ("pintarPropiedadesBloque(c)", ["Centrar", "Ajustar a la hoja", "Quitar"], ["Escala sugerida"]),
    ("pintarPropiedadesTabla(t)", ["Centrar", "Que entre en el área", "Quitar"],
     ["Al 100 %", "Cambiar rango…", "Volver a leer el Excel"]),
    ("pintarPropiedadesRosa8(r)", ["Que entre en el área", "Quitar"], ["Tamaño por defecto"]),
])
def test_botones_a_la_vista_y_en_los_grupos(cabecera, arriba, en_grupos):
    codigo = _funcion(cabecera)
    filas = [re.findall(r'\["([^"]+)", \(\) =>', f) for f in codigo.split("filaBotones(")[1:]]
    assert arriba in filas
    otros = [t for f in filas if f != arriba for t in f]
    for texto in en_grupos:
        assert texto in otros, texto
    assert not set(arriba) & set(otros)


def test_ajustar_a_la_hoja_solo_en_bloques_sin_exportar():
    assert _ui().count('["Ajustar a la hoja"') == 1


def test_los_avisos_salen_de_los_grupos():
    """Un aviso dentro de un grupo cerrado no se vería: los tres paneles de detalle los suben."""
    for cabecera in ("pintarPropiedades() {", "pintarPropiedadesVentana(c)", "pintarPropiedadesBloque(c)"):
        codigo = _funcion(cabecera)
        assert "sacarAvisos(contenido)" in codigo and "avisosDe(c)" in codigo, cabecera
    for cabecera in ("casillaOrtofoto(c)", "casillasTitulo(c)", "filasRecuadro(c)"):
        codigo = _funcion(cabecera)
        assert "aviso-escala" not in codigo and "aviso-ortofoto-seleccion" not in codigo, cabecera


def test_la_cuadricula_de_una_ventana_esta_en_su_grupo():
    assert "ortofoto: [casillaOrtofoto(c), ...casillaCuadricula(c)]" in _funcion("pintarPropiedadesVentana(c)")
