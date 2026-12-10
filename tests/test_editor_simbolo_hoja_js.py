"""«Sacar convención de la hoja»: la lógica de editor_simbolo_hoja.js (en Node) y que los dos
archivos del editor tengan sintaxis válida."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
CARPETA = Path(componedor.__file__).parent / "editor"
JS = CARPETA / "editor_simbolo_hoja.js"


def js(codigo, entrada=None):
    script = (f"const S = require({json.dumps(str(JS))});"
              "const e = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              f"process.stdout.write(JSON.stringify((() => {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], input=json.dumps(entrada), capture_output=True, text=True,
                       encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize("archivo", ["editor_simbolo_hoja.js", "editor_panel_simbolo_hoja.js"])
def test_sintaxis(archivo):
    r = subprocess.run([NODE, "--check", str(CARPETA / archivo)], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr


def test_rect_ordenado_y_recortado_a_la_hoja():
    # Arrastre hacia arriba a la izquierda y saliendo de la hoja: ordenado y dentro de 841 × 594.
    assert js("return S.rectDe(e.a, e.b, 841, 594);", {"a": {"x": 900, "y": 10}, "b": {"x": 800, "y": -5}}) == [800, 0, 841, 10]
    assert js("return S.rectDe(e.a, e.b, 841, 594);", {"a": {"x": 10, "y": 20}, "b": {"x": 30, "y": 50}}) == [10, 20, 30, 50]


@pytest.mark.parametrize("rect, bien", [
    ([10, 20, 30, 50], True),
    ([10, 20, 11, 21], True),  # 1 mm justo
    ([10, 20, 10.5, 50], False),  # un clic, no un rectángulo
    ([10, 20, 30, 20.2], False),
    (None, False),
])
def test_valido(rect, bien):
    assert js("return S.valido(e);", rect) is bien


def test_medidas_en_mm_con_coma():
    assert js("return S.medidas(e);", [10, 20, 130.5, 52]) == "120,5 × 32,0 mm"


def test_cuerpo_de_la_captura():
    c = js("return S.cuerpoCaptura('{}', 2, e, 'mi.json');", [1.23456, 2, 3, 4])
    assert c == {"texto": "{}", "hoja": 2, "rect": [1.235, 2, 3, 4], "archivo": "mi.json"}
    assert "archivo" not in js("return S.cuerpoCaptura('{}', 0, e, null);", [1, 2, 3, 4])


def test_avisos_con_la_letra_pequena_resaltada():
    p = {"avisos": ["La ortofoto no entra.", "3 trazos cortados quedaron fuera.", "Letra de 0,47 mm."],
         "texto": {"aviso": "Letra de 0,47 mm.", "ilegible": True}}
    assert js("return S.avisos(e);", p) == [
        {"texto": "La ortofoto no entra.", "ilegible": False},
        {"texto": "3 trazos cortados quedaron fuera.", "ilegible": False},
        {"texto": "Letra de 0,47 mm.", "ilegible": True}]
    p["texto"]["ilegible"] = False
    assert all(not a["ilegible"] for a in js("return S.avisos(e);", p))
    assert js("return S.avisos(e);", {"texto": None}) == []


def test_resumen():
    p = {"tamano_mm": [120.69, 32.81], "casilla_mm": [20.24, 8.36], "reduccion": 0.1677, "trazos": 94}
    assert js("return S.resumen(e);", p) == ("Dibujo 120,69 × 32,81 mm · en la casilla al 17 % "
                                             "(casilla 20,24 × 8,36 mm) · 94 trazos")
    p["reduccion"] = 1
    assert "entra a tamaño real" in js("return S.resumen(e);", p)


def test_escala_de_la_vista_previa_con_la_reduccion_de_componer():
    # PNG a 20 px/mm, pantalla a 9 px/mm: a tamaño real 0,45; reducido al 17 %, 0,45 × 0,17.
    assert js("return S.escalaPrevia(e, 20, 9);", {"reduccion": 1}) == pytest.approx(0.45)
    assert js("return S.escalaPrevia(e, 20, 9);", {"reduccion": 0.17}) == pytest.approx(0.45 * 0.17)
    assert js("return S.escalaPrevia(e, 20, 9);", {}) == pytest.approx(0.45)


@pytest.mark.parametrize("ident, problema", [
    ("paneles_3v", None), ("a-b", None), ("", "Escriba el id"), ("con espacio", "solo puede tener"), ("tubería", "solo puede tener"),
])
def test_revisar_id(ident, problema):
    r = js("return S.revisarId(e);", ident)
    assert (r is None) if problema is None else (problema in r)


def test_id_sugerido():
    assert js("return S.idSugerido(e);", "Línea de Tubería 3\"") == "linea_de_tuberia_3"
    assert js("return S.idSugerido(e);", "  ") == ""


def test_fusionar_reemplaza_por_id_y_agrega():
    r = js("const l = e.lista; const n = S.fusionar(l, e.nuevos); return [n, l];",
           {"lista": [{"id": "a", "d": 1}, {"id": "b", "d": 2}], "nuevos": [{"id": "b", "d": 3}, {"id": "a", "d": 1}, {"id": "c"}]})
    assert r == [2, [{"id": "a", "d": 1}, {"id": "b", "d": 3}, {"id": "c"}]]
