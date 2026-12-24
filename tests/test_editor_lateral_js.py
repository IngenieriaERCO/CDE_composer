"""La barra lateral simplificada (v0.0.2, lote B): secciones que se abren solas (editor_secciones.js) y los avisos
cortos de «Advertencias», con el texto completo al dejar el ratón encima. En Node, con nombres inventados."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.advertencias import PLANTILLAS

NODE = shutil.which("node")
CARPETA = Path(componedor.__file__).parent / "editor"
con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
NO_DEJA = " (no deja componer)."


def js(codigo, entrada=None):
    programa = (f"const M = (n) => require({json.dumps(str(CARPETA))} + '/' + n);"
                "const entrada = JSON.parse(require('fs').readFileSync(0, 'utf-8'));"
                f"process.stdout.write(JSON.stringify((() => {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", programa], input=json.dumps(entrada), capture_output=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


SECCION = """
  let clic; const d = { open: false, querySelector: () => ({ addEventListener: (_, f) => { clic = f; } }) };
  const s = M('editor_secciones.js').crear(d);
  const pulsar = () => { clic(); d.open = !d.open; };  // el clic llega antes de que el navegador la cambie
  const con = (lleno, error) => { s.ajustar(lleno, error); return d.open; };
"""


@con_node
def test_seccion_cerrada_si_esta_vacia_y_abierta_si_tiene_algo():
    assert js(SECCION + "return [con(false), con(true), con(false)];") == [False, True, False]


@con_node
def test_seccion_respeta_lo_que_el_usuario_abre_o_cierra():
    r = js(SECCION + "con(true); pulsar(); const cerrada = [con(true), con(false), con(true)];"
           "pulsar(); return [cerrada, [con(true), con(false)]];")
    assert r == [[False, False, False], [True, True]]


@con_node
def test_seccion_se_abre_al_agregar_y_con_un_error_nuevo():
    r = js(SECCION + "con(true); pulsar(); const a = con(true); s.abrir(); const b = con(true);"
           "pulsar(); const c = con(true, 'falló'); pulsar(); return [a, b, c, con(true, 'falló'), con(true, 'otro')];")
    assert r == [False, True, True, False, True]  # el mismo error no la vuelve a abrir; otro, sí


def test_html_rosas_y_ortofoto_plegables_y_cerradas_al_empezar():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    for bloque, titulo, panel in (("bloque-rosas", "Rosas de 8 puntas", "panel-rosa"),
                                  ("bloque-ortofoto", "Ortofoto", "panel-ortofoto")):
        trozo = html[html.index(f'<details id="{bloque}" class="seccion bloque-panel">'):]
        trozo = trozo[:trozo.index("</details>")]
        assert f"<summary>{titulo}</summary>" in trozo and f'id="{panel}"' in trozo
    assert html.index("/*@@JS_SECCIONES@@*/") < html.index("/*@@JS_UI@@*/")
    assert html.index("/*@@JS_SECCIONES@@*/") < html.index("/*@@JS_PANEL_ORTOFOTO@@*/")


@con_node
def test_resumen_de_las_rosas_en_una_linea():
    r = js("const R = M('editor_rosas.js'); return [R.resumen(0, 0), R.resumen(3, 1), R.resumen(2, 2), R.resumen(1, 0)];")
    assert r == ["La de un detalle se pone en «Selección».", "3 en esta hoja: 1 suelta, 2 de detalles.",
                 "2 en esta hoja: 2 sueltas.", "1 en esta hoja: 1 de un detalle."]


@con_node
def test_traslapes_cortos_sin_tocar_el_texto_del_pdf():
    r = js("const L = M('editor_logica.js'); return Object.keys(entrada).map((k) => [L.textoAdvertencia(entrada, k,"
           " [10, 5], {a: 'A', b: 'B', elemento: 'escala'}, 'corto'),"
           " L.textoAdvertencia(entrada, k, [10, 5], {a: 'A', b: 'B', elemento: 'escala'})]);", PLANTILLAS)
    assert [c for c, _ in r] == [
        "El margen de 'B' tapa una franja de 'A' (10.0 x 5.0 mm).", "'B' tapa parte del dibujo de 'A' (10.0 x 5.0 mm).",
        "El fondo de 'A' tapa 'escala' (10.0 x 5.0 mm).", "'A' se monta sobre 'escala' y lo tapa (10.0 x 5.0 mm).",
        "'A' y 'B' se traslapan (10.0 x 5.0 mm).", "'A' se monta sobre 'escala' (10.0 x 5.0 mm)."]
    assert all(largo.upper().startswith("ADVERTENCIA") for _, largo in r)


@con_node
def test_otro_estilo_sin_decir_con_sin_ctb():
    v2 = {"ctb": "CTB_ERCO_V2.ctb", "sha256": "a" * 64, "transparencia": True}
    sin = {"ctb": None, "sha256": None, "transparencia": True}
    r = js("const D = M('editor_dxf.js'); return entrada.map(([a, b]) => D.avisoOtroEstilo('A', a, b));",
           [[sin, v2], [v2, sin], [v2, {**v2, "transparencia": False}], [v2, {**v2, "sha256": "b" * 64}]])
    assert [x["corto"] for x in r] == [
        "'A': exportado sin CTB; el elegido es CTB_ERCO_V2.ctb.",
        "'A': exportado con CTB_ERCO_V2.ctb; el elegido es sin CTB.",
        "'A': exportado con CTB_ERCO_V2.ctb; el elegido es CTB_ERCO_V2.ctb, sin transparencia.",
        "'A': exportado con CTB_ERCO_V2.ctb (aaaaaa…); el elegido es CTB_ERCO_V2.ctb (bbbbbb…)."]
    assert r[0]["texto"].startswith("'A': exportado sin CTB, distinto del estilo elegido para exportar (CTB_ERCO_V2.ctb")
    assert "con sin" not in json.dumps(r, ensure_ascii=False)


@con_node
def test_recuadro_y_escala_cortos():
    r = js("const R = M('editor_recuadro.js'), Z = M('editor_zonas.js'); const t = [0, 0, 4, 2];"
           "return [R.avisoCortesCorto([0, 0, 4, 1.94], t, 50), R.avisoCortesCorto([0.1, 0, 4, 1.94], t, null),"
           " R.avisoCortesCorto(t, t, 50), Z.avisoEscalaCorto(20, 10), Z.avisoEscalaCorto(10, 10)];")
    assert r == ["el recuadro corta el dibujo (arriba 3,0 mm).", "el recuadro corta el dibujo (izquierda, arriba).", "",
                 "dibujado a 1:10 y va a 1:20: textos a la mitad de su tamaño.", None]


@con_node
def test_dxf_cambiado_corto_y_sin_repetir_el_nombre():
    r = js("const R = M('editor_revisar_dxf.js'); return entrada.map(R.textoCorto).concat(R.INSTRUCCION);", [
        {"dxf": "A.dxf", "estado": "cambiado", "motivo": "x", "detalles": [{"hoja": 0, "nombre_hoja": "Planta", "id": "A"}]},
        {"dxf": "N.dxf", "estado": "no_verificado", "motivo": "«N.dxf» no está en este equipo",
         "detalles": [{"hoja": 1, "nombre_hoja": "", "id": "N"}]}])
    assert r == ["«A.dxf» cambió. Hoja 1 («Planta»): A.",
                 "«N.dxf»: sin revisar, no está en este equipo. Hoja 2: N.",
                 "Quite el detalle viejo y agréguelo de nuevo."]


def test_los_avisos_que_bloquean_componer_lo_dicen():
    """Los cortos de lo que «Componer PDF» no acepta terminan en «(no deja componer)»; el resto, no."""
    ui, rosas, tablas = ((CARPETA / f"editor_{n}.js").read_text(encoding="utf-8") for n in ("ui", "rosas", "tablas"))
    for texto in ("se sale del área: muévalo", "Mueva el dibujo dentro, con Ctrl + arrastrar"):
        assert texto + NO_DEJA in ui, texto
    assert re.search(r'"; sugerida " \+ B\.textoEscala\(sugerida\) : ""\) \+ " \(no deja componer\)\."', ui)
    assert ui.count("no deja componer") == 3
    assert "hágala suelta" + NO_DEJA in rosas and "Use «Que entre en el área»" + NO_DEJA in rosas
    assert "muévala o achíquela" + NO_DEJA in tablas
    assert "{ class: a.nivel, title: a.texto }, a.corto" in ui  # el completo, al dejar el ratón encima
