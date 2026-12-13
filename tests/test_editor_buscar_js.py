"""Buscador de «Detalles disponibles» (editor_buscar.js, fase E1), en Node con un DOM mínimo de
mentira: coincidencia sin mayúsculas ni tildes y con varias palabras, el filtro de las tarjetas, el
contador «N de M», «Ningún detalle coincide», Escape y la «×», y que el filtro se mantiene cuando el
editor vuelve a dibujar la lista. Al final, que editor.html lo trae bien puesto."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
MODULO = Path(componedor.__file__).parent / "editor" / "editor_buscar.js"

# Lo justo del DOM: tarjetas con su .nombre, hidden, value, eventos y un observador que se llama a mano.
DOM_FALSO = """
class Elemento {
  constructor(clase = "", hijos = [], texto = "") {
    this.clase = clase; this.hijos = hijos; this.textContent = texto; this.hidden = false; this.value = "";
    this.oyentes = {}; this.enfocado = false;
  }
  addEventListener(tipo, f) { (this.oyentes[tipo] = this.oyentes[tipo] || []).push(f); }
  disparar(tipo, ev = {}) { const e = Object.assign({ preventDefault() { e.prevenido = true; } }, ev);
    (this.oyentes[tipo] || []).forEach((f) => f(e)); return e; }
  querySelectorAll(sel) { const c = sel.slice(1); const r = [];
    const ver = (n) => n.hijos.forEach((h) => { if (h.clase.split(" ").includes(c)) r.push(h); ver(h); }); ver(this); return r; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  focus() { this.enfocado = true; }
}
const tarjeta = (nombre) => new Elemento("tarjeta", [new Elemento("", [new Elemento("nombre", [], nombre),
  new Elemento("dato", [], "1:50 · página 100 × 50 mm")])]);
function montar(nombres) {
  const el = { "buscar-detalle": new Elemento(), "btn-limpiar-busqueda": new Elemento(),
    "contador-busqueda": new Elemento(), "catalogo": new Elemento("lista-detalles", nombres.map(tarjeta)),
    "sin-coincidencias": new Elemento("vacio") };
  el["btn-limpiar-busqueda"].hidden = el["contador-busqueda"].hidden = el["sin-coincidencias"].hidden = true;
  let alCambiar = null, observado = null;
  class Observador { constructor(f) { alCambiar = f; } observe(n, o) { observado = o; } }
  const control = B.conectar({ getElementById: (id) => el[id] || null }, Observador);
  const escribir = (texto) => { el["buscar-detalle"].value = texto; el["buscar-detalle"].disparar("input"); };
  // Lo que hace pintarCatalogo: reemplaza todas las tarjetas; el navegador avisa al observador.
  const redibujar = (otros) => { el["catalogo"].hijos = otros.map(tarjeta); alCambiar([{ type: "childList" }]); };
  const vistas = () => el["catalogo"].hijos.filter((t) => !t.hidden).map((t) => t.querySelector(".nombre").textContent);
  const estado = () => ({ vistas: vistas(), contador: el["contador-busqueda"].hidden ? null : el["contador-busqueda"].textContent,
    ninguno: !el["sin-coincidencias"].hidden, x: !el["btn-limpiar-busqueda"].hidden });
  return { el, control, escribir, redibujar, estado, observado: () => observado };
}
"""


def js(codigo: str):
    script = (f"const B = require({json.dumps(str(MODULO))});" + DOM_FALSO +
              f"const salida = (function () {{ {codigo} }})();"
              "process.stdout.write(JSON.stringify(salida));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8",
                       check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


NOMBRES = ["VIA_MA_5000", "perfil_k0010", "Puente Río Ñambí", "ALCANTARILLA tipo 2", "vía_principal_planta"]


# --- coincidencia ------------------------------------------------------------------------------------

def test_normalizar_sin_tildes_ni_mayusculas():
    r = js('return ["  Puente  Río\\tÑambí ", "VÍA", "Útil Ü", "", null].map(B.normalizar);')
    assert r == ["puente rio nambi", "via", "util u", "", ""]


@pytest.mark.parametrize("consulta, esperado", [
    ("", NOMBRES),                                   # sin búsqueda: todos
    ("   ", NOMBRES),
    ("via", ["VIA_MA_5000", "vía_principal_planta"]),  # sin tildes ni mayúsculas, en los dos sentidos
    ("VÍA", ["VIA_MA_5000", "vía_principal_planta"]),
    ("rio nambi", ["Puente Río Ñambí"]),             # varias palabras
    ("ñambí puente", ["Puente Río Ñambí"]),          # en cualquier orden
    ("puente via", []),                              # todas deben estar
    ("k001", ["perfil_k0010"]),                      # parte de una palabra
    ("tipo  2  alcantarilla", ["ALCANTARILLA tipo 2"]),
    ("planta via principal", ["vía_principal_planta"]),
])
def test_coincide(consulta, esperado):
    r = js(f"return {json.dumps(NOMBRES)}.filter((n) => B.coincide(n, {json.dumps(consulta)}));")
    assert r == esperado


# --- filtro de las tarjetas, contador y «Ningún detalle coincide» -----------------------------------

def test_filtrar_oculta_las_que_no_coinciden_y_cuenta():
    r = js(f"""const m = montar({json.dumps(NOMBRES)});
      const lista = m.el["catalogo"];
      return [B.filtrar(lista, "via"), lista.hijos.map((t) => t.hidden), B.filtrar(lista, ""),
              lista.hijos.map((t) => t.hidden), B.textoContador({{visibles: 2, total: 5}})];""")
    assert r[0] == {"visibles": 2, "total": 5}
    assert r[1] == [False, True, True, True, False]
    assert r[2] == {"visibles": 5, "total": 5} and r[3] == [False] * 5
    assert r[4] == "2 de 5"


def test_al_escribir_filtra_cuenta_y_avisa_si_ninguno():
    r = js(f"""const m = montar({json.dumps(NOMBRES)});
      const inicio = m.estado();
      m.escribir("via"); const via = m.estado();
      m.escribir("xyz"); const nada = m.estado();
      return {{inicio, via, nada, observa: m.observado()}};""")
    assert r["inicio"] == {"vistas": NOMBRES, "contador": None, "ninguno": False, "x": False}
    assert r["via"] == {"vistas": ["VIA_MA_5000", "vía_principal_planta"], "contador": "2 de 5",
                        "ninguno": False, "x": True}
    assert r["nada"] == {"vistas": [], "contador": "0 de 5", "ninguno": True, "x": True}
    assert r["observa"] == {"childList": True}  # solo los hijos: cambiar «hidden» no lo vuelve a llamar


def test_escape_y_la_x_borran_la_busqueda():
    r = js(f"""const m = montar({json.dumps(NOMBRES)});
      m.escribir("puente");
      const ev = m.el["buscar-detalle"].disparar("keydown", {{key: "Escape"}});
      const trasEscape = m.estado();
      m.escribir("perfil");
      const otra = m.el["buscar-detalle"].disparar("keydown", {{key: "a"}});
      const trasOtra = m.estado();
      m.el["btn-limpiar-busqueda"].disparar("click");
      return {{trasEscape, prevenido: !!ev.prevenido, valor: m.el["buscar-detalle"].value, trasOtra,
               otraPrevenida: !!otra.prevenido, trasX: m.estado(), enfocado: m.el["buscar-detalle"].enfocado}};""")
    todos = {"vistas": NOMBRES, "contador": None, "ninguno": False, "x": False}
    assert r["trasEscape"] == todos and r["prevenido"] and r["valor"] == ""
    assert r["trasOtra"]["vistas"] == ["perfil_k0010"] and not r["otraPrevenida"]
    assert r["trasX"] == todos and r["enfocado"]


def test_el_filtro_se_mantiene_cuando_el_editor_redibuja_la_lista():
    r = js(f"""const m = montar({json.dumps(NOMBRES)});
      m.escribir("via");
      // Exportar trae un bloque nuevo: pintarCatalogo vuelve a pintar todas las tarjetas.
      m.redibujar({json.dumps(NOMBRES + ["VIA_MA_6000"])});
      const conNuevo = m.estado();
      m.redibujar(["perfil_k0010"]);
      const sinVia = m.estado();
      m.redibujar([]);
      return {{conNuevo, sinVia, vacia: m.estado(), valor: m.el["buscar-detalle"].value}};""")
    assert r["conNuevo"] == {"vistas": ["VIA_MA_5000", "vía_principal_planta", "VIA_MA_6000"],
                             "contador": "3 de 6", "ninguno": False, "x": True}
    assert r["sinVia"] == {"vistas": [], "contador": "0 de 1", "ninguno": True, "x": True}
    # Lista vacía: el editor ya pone «Ninguno.»; no se agrega «Ningún detalle coincide».
    assert r["vacia"] == {"vistas": [], "contador": "0 de 0", "ninguno": False, "x": True}
    assert r["valor"] == "via"


def test_sin_los_elementos_no_hace_nada():
    assert js("return B.conectar({getElementById: () => null}, null);") is None


# --- editor.html ----------------------------------------------------------------------------------

def test_el_editor_trae_el_buscador_y_el_modulo_al_final(tmp_path):
    from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato

    from componedor.editor_html import generar_editor

    escribir_formato(tmp_path / "formato.json",
                     plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"))
    crear_paquete_real(tmp_path / "input", "a")
    html = generar_editor(tmp_path / "input", tmp_path / "formato.json",
                          tmp_path / "editor").read_text(encoding="utf-8")
    # Título, la caja de #panel-dxf (estilo, Exportar, avisos), el buscador justo encima de la lista y el
    # aviso después; buscador, lista y aviso dentro de .zona-catalogo (ahí queda pegado el buscador).
    titulo = html.index("<h2>Detalles disponibles</h2>")
    campo = html.index('id="buscar-detalle"')
    zona = html.index('<div class="zona-catalogo">')
    assert titulo < html.index('<div id="panel-dxf"') < zona < html.index('<div class="buscador-fijo">') < campo
    assert campo < html.index('id="contador-busqueda"') < html.index('<div id="catalogo"') < html.index('id="sin-coincidencias"')
    assert html.index('id="sin-coincidencias"') < html.index("<h2>No caben en el área de dibujo</h2>")
    assert 'placeholder="Buscar bloque…"' in html and ">Ningún detalle coincide</div>" in html
    # Lo que exige test_editor_dxf_js sigue igual.
    assert '<div id="panel-dxf" class="panel-dxf" hidden></div>' in html
    # El módulo, una vez y después de la interfaz (cuando se conecta, el DOM y la lista ya están).
    # (Se busca por «raiz.EditorBuscar»: el módulo de las pestañas del panel derecho, E2c, también tiene «conectar».)
    assert html.count("raiz.EditorBuscar = api") == 1
    assert html.index("function pintarCatalogo") < html.index("raiz.EditorBuscar = api")
    # Ningún id repetido.
    ids = re.findall(r'\bid="([^"]+)"', html.split("<script>")[0])
    assert len(ids) == len(set(ids))


def test_la_busqueda_no_va_al_plano():
    """Solo editor_buscar.js conoce el cuadro: nada del plano, del proyecto ni del autoguardado lo lee."""
    carpeta = MODULO.parent
    usan = sorted(p.name for p in carpeta.glob("*.js") if "buscar-detalle" in p.read_text(encoding="utf-8"))
    assert usan == ["editor_buscar.js"]
