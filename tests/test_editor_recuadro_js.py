"""«Ajustar recuadro» de un bloque: la lógica de editor_recuadro.js, en Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
JS = Path(componedor.__file__).parent / "editor" / "editor_recuadro.js"


def js(codigo, entrada=None):
    script = (f"const R = require({json.dumps(str(JS))});"
              "const e = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              f"process.stdout.write(JSON.stringify((() => {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], input=json.dumps(entrada), capture_output=True, text=True,
                       encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# Un bloque de 4 × 2 m con holgura (-0,2 a 4,2 × -0,2 a 2,2) a 1:50 en metros: k = 1000 / 50 = 20 mm por m.
RECT = [-0.2, -0.2, 4.2, 2.2]
CAJA = RECT
K = 20


def ajustar(t, delta, paso=1, rect=RECT, limite=CAJA, minimo=None):
    opciones = {"paso": paso, "limite": limite}
    if minimo is not None:
        opciones["minimoMm"] = minimo
    return js("return R.ajustar(e.r, e.t, e.d, e.k, e.o);", {"r": rect, "t": t, "d": delta, "k": K, "o": opciones})


def test_cada_tirador_mueve_solo_sus_lados():
    assert ajustar("e", [-20, 7]) == pytest.approx([-0.2, -0.2, 3.2, 2.2])  # 20 mm = 1 m; el «y» no cuenta
    assert ajustar("o", [10, 0]) == pytest.approx([0.3, -0.2, 4.2, 2.2])
    assert ajustar("n", [0, -10]) == pytest.approx([-0.2, -0.2, 4.2, 1.7])
    assert ajustar("s", [0, 4]) == pytest.approx([-0.2, 0.0, 4.2, 2.2])
    assert ajustar("ne", [-20, -10]) == pytest.approx([-0.2, -0.2, 3.2, 1.7])
    assert ajustar("so", [20, 10]) == pytest.approx([0.8, 0.3, 4.2, 2.2])
    assert js("return R.TIRADORES.map((t) => [t, R.lados(t)]);") == [
        ["no", {"x": -1, "y": 1}], ["n", {"x": 0, "y": 1}], ["ne", {"x": 1, "y": 1}], ["e", {"x": 1, "y": 0}],
        ["se", {"x": 1, "y": -1}], ["s", {"x": 0, "y": -1}], ["so", {"x": -1, "y": -1}], ["o", {"x": -1, "y": 0}]]


def test_paso_limites_y_minimo():
    assert ajustar("e", [-13.4, 0], paso=5) == pytest.approx([-0.2, -0.2, 3.45, 2.2])  # 13,4 mm → 15 mm (paso 5) = 0,75 m
    assert ajustar("e", [-13.4, 0], paso=0.5) == pytest.approx([-0.2, -0.2, 4.2 - 13.5 / 20, 2.2])
    assert ajustar("e", [500, 0]) == pytest.approx(RECT)  # nunca más allá del límite
    chico = [1, 1, 2, 1.5]
    assert ajustar("so", [-1000, -1000], rect=chico) == pytest.approx([-0.2, -0.2, 2, 1.5])
    assert ajustar("e", [-1000, 0]) == pytest.approx([-0.2, -0.2, -0.2 + 5 / 20, 2.2])  # mínimo 5 mm de papel
    assert ajustar("n", [0, -1000], minimo=10) == pytest.approx([-0.2, -0.2, 4.2, -0.2 + 10 / 20])


def test_el_dibujo_no_se_mueve_en_la_hoja():
    r = js("const n = R.ajustar(e.r, 'e', [-20, 0], 20, {paso: 1, limite: e.r});"
           "return [n, R.nuevoCentro([300, 200], e.r, n, 20)];", {"r": RECT})
    nuevo, centro = r
    assert centro == pytest.approx([290, 200])  # el lado derecho se corrió 20 mm: el centro, 10
    # Un punto del dibujo (x = 1 m) cae en el mismo lugar del papel antes y después.
    antes = 300 + (1 - 2.0) * K
    despues = centro[0] + (1 - (nuevo[0] + nuevo[2]) / 2) * K
    assert despues == pytest.approx(antes)


def test_cortes_completo_y_tiradores():
    tinta = [0, 0, 4, 2]
    r = js("return [R.cortes(e.c, e.t), R.cortes([0.5, -0.2, 4.2, 1.5], e.t), R.cortes(e.c, null),"
           " R.avisoCortes(R.cortes([0.5, -0.2, 4.2, 1.5], e.t)), R.avisoCortes([]),"
           " R.esCompleto(e.c, e.c), R.esCompleto([0, 0, 1, 1], e.c), R.puntos([10, 20, 30, 60])];", {"c": CAJA, "t": tinta})
    assert r[0] == [] and r[1] == ["izquierda", "arriba"] and r[2] == []
    assert r[3] == "El recuadro corta el dibujo (izquierda, arriba): lo de afuera no saldrá en el plano." and r[4] == ""
    assert r[5] is True and r[6] is False
    assert [(p["t"], p["x"], p["y"]) for p in r[7]] == [
        ("no", 10, 60), ("n", 20, 60), ("ne", 30, 60), ("e", 30, 40), ("se", 30, 20), ("s", 20, 20), ("so", 10, 20), ("o", 10, 40)]
    assert {p["cursor"] for p in r[7]} == {"ns-resize", "ew-resize", "nesw-resize", "nwse-resize"}


# El bloque centrado en (300, 200) mm de la hoja, área de dibujo A1 (22,7 a 662,4 × 22,7 a 571,3) y 1 mm de margen.
AREA = [22.7, 22.7, 662.4, 571.3]


def limite_area(rect=RECT, centro=(300, 200), margen=1):
    return js("return R.limiteDeArea(e.r, e.c, e.k, e.a, e.m);", {"r": rect, "c": centro, "k": K, "a": AREA, "m": margen})


def test_limite_es_el_borde_del_area_de_dibujo():
    lim = limite_area()
    # El centro CAD (2, 1) cae en (300, 200): el borde izquierdo del área (22,7 + 1 mm de margen + 0,01 mm por el
    # redondeo de la posición) está a 276,29 mm.
    assert lim == pytest.approx([2 - 276.29 / K, 1 - 176.29 / K, 2 + 361.39 / K, 1 + 370.29 / K])
    # Hacia afuera, más allá del bloque completo: hasta el borde del área (con el paso de 1 mm).
    assert ajustar("o", [-1000, 0], limite=lim) == pytest.approx([lim[0], -0.2, 4.2, 2.2])
    assert ajustar("o", [-30, 0], limite=lim) == pytest.approx([-1.7, -0.2, 4.2, 2.2])
    # Su página en la hoja queda en el borde del área (0,01 mm adentro): x = 300 + (lim[0] - 2) * K - 1 mm = 22,71.
    assert 300 + (lim[0] - 2) * K - 1 == pytest.approx(AREA[0] + 0.01)
    # Si ya pasaba del límite (se movió el área o la hoja), ese lado no crece más pero puede achicarse.
    fuera = [lim[0] - 1, -0.2, 4.2, 2.2]
    assert ajustar("o", [-50, 0], rect=fuera, limite=lim) == pytest.approx(fuera)
    assert ajustar("o", [20, 0], rect=fuera, limite=lim) == pytest.approx([lim[0], -0.2, 4.2, 2.2])


def test_doble_clic_lleva_el_lado_al_borde():
    lim = limite_area()
    r = js("return [R.alBorde(e.r, 'o', e.l), R.alBorde(e.r, 'ne', e.l), R.alBorde(e.r, 's', e.l)];", {"r": RECT, "l": lim})
    assert r[0] == pytest.approx([lim[0], -0.2, 4.2, 2.2])
    assert r[1] == pytest.approx([-0.2, -0.2, lim[2], lim[3]])
    assert r[2] == pytest.approx([-0.2, lim[1], 4.2, 2.2])
    # El dibujo no se mueve: un punto CAD cae en el mismo lugar del papel.
    c = js("return R.nuevoCentro([300, 200], e.a, e.b, 20);", {"a": RECT, "b": r[0]})
    assert c[0] + (1 - (r[0][0] + r[0][2]) / 2) * K == pytest.approx(300 + (1 - 2.0) * K)


def test_aviso_cuando_va_mas_alla_del_dibujo():
    r = js("return [R.afuera([-3, -0.2, 4.2, 5], e.c), R.afuera(e.c, e.c), R.afuera([0, 0, 1, 1], e.c), R.afuera(e.c, null),"
           " R.avisoAfuera(['izquierda'], true), R.avisoAfuera(['izquierda', 'arriba'], false), R.avisoAfuera([], true)];",
           {"c": CAJA})
    assert r[0] == ["izquierda", "arriba"] and r[1] == [] and r[2] == [] and r[3] == []
    assert r[4] == "El recuadro va más allá del dibujo (izquierda): ahí se verá la ortofoto con su cuadrícula, también en el PDF."
    assert "ahí queda en blanco" in r[5] and "se recorta a su dibujo" in r[5] and r[6] == ""
