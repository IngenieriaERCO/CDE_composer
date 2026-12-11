"""«Agregar bloque» en el editor: la lógica de editor_bloque_archivo.js y los pedidos, en Node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import ZONA_A1

import componedor
from componedor.editor_html import ruta_relativa

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
CARPETA_JS = Path(componedor.__file__).parent / "editor"
AREA = list(ZONA_A1)


def js(codigo, entrada=None):
    script = (
        f"const A = require({json.dumps(str(CARPETA_JS / 'editor_bloque_archivo.js'))});"
        f"const Z = require({json.dumps(str(CARPETA_JS / 'editor_zonas.js'))});"
        "const e = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        f"const salida = (function () {{ {codigo} }})();"
        "process.stdout.write(JSON.stringify(salida === undefined ? null : salida));"
    )
    r = subprocess.run([NODE, "-e", script], input=json.dumps(entrada), capture_output=True,
                       text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def cand(n, veces=1, eje=None, texto=None):
    return {"escala": f"1:{n}", "n": n, "eje": eje, "veces": veces,
            "fuentes": [{"texto": texto, "x": 0, "y": 0, "capa": "0"}] if texto else []}


def analizar(candidatos, tamano=(3.8, 1.9)):
    return js("return A.analizarEscala({candidatos: e.c}, e.t, 1, e.area);",
              {"c": candidatos, "t": list(tamano), "area": AREA})


def test_dice_1_n_se_sugiere_esa():
    r = analizar([cand(20, 4, texto="VISTA EN PLANTA\nESC: 1:20")])
    assert (r["estado"], r["elegida"], r["dibujo"]) == ("una", 20, 20)
    assert r["mensaje"] == (
        "Este bloque está dibujado a escala 1:20 (tomada del texto del dibujo «VISTA EN PLANTA · "
        "ESC: 1:20»). Se recomienda usar la misma escala para no cambiar sus dimensiones.")
    # Aunque no quepa: la del dibujo (el cuadro avisa que no cabe).
    assert analizar([cand(10)], (50.0, 30.0))["elegida"] == 10


def test_no_dice_nada_se_pregunta_y_no_se_elige_sola():
    r = analizar([])
    assert r["estado"] == "ninguna" and r["elegida"] is None and r["dibujo"] is None
    assert r["propuesta"] == 10  # 3,8 m a 1:10 = 380 mm; a 1:5 no cabe
    assert "¿Está en 1:1 o a qué escala?" in r["mensaje"] and "1:10" in r["mensaje"]


def test_dice_1_1():
    cabe = analizar([cand(1)], (0.3, 0.2))
    assert (cabe["estado"], cabe["elegida"], cabe["dibujo"]) == ("real", 1, None)
    assert "Se sugiere 1:1." in cabe["mensaje"] and "tomada del texto del dibujo" in cabe["mensaje"]
    grande = analizar([cand(1)])
    assert grande["elegida"] == 10 and "A 1:1 no cabe en la hoja" in grande["mensaje"]


def test_dice_varias_se_marca_la_mas_repetida():
    r = analizar([cand(12.5, 1), cand(25, 14)], (17.7, 14.2))
    assert (r["estado"], r["elegida"], r["dibujo"]) == ("varias", 25, 25)
    assert [(o["n"], o["elegible"]) for o in r["opciones"]] == [(12.5, False), (25, True)]
    assert "1:12,5 (1 vez), 1:25 (14 veces)" in r["mensaje"]
    assert "está marcada la que más se repite" in r["mensaje"]
    # Con ejes (perfil): se muestran, pero no dan la escala del dibujo.
    ejes = analizar([cand(1000, 2, "H"), cand(100, 2, "V")])
    assert ejes["estado"] == "varias" and ejes["dibujo"] is None
    assert [o["etiqueta"] for o in ejes["opciones"]] == ["H 1:1000", "V 1:100"]
    # Si la que más se repite no es entera, se marca la mejor de las otras.
    assert analizar([cand(12.5, 9), cand(25, 1), cand(50, 3)])["elegida"] == 50


def test_escala_no_entera_se_pregunta():
    r = analizar([cand(12.5)])
    assert r["estado"] == "decimal" and r["elegida"] is None and r["dibujo"] == 12.5
    assert "1:12,5" in r["mensaje"] and "1:12 o 1:13" in r["mensaje"]


def test_escala_del_dibujo_que_se_guarda_y_aviso_de_otra_escala():
    casos = [([cand(20)], 50), ([cand(20)], 20), ([], 50), ([cand(1)], 50),
             ([cand(25, 14), cand(50, 2)], 50), ([cand(25, 14), cand(50, 2)], 10),
             ([cand(12.5)], 13)]
    r = js("return e.casos.map(([c, n]) => { const a = A.analizarEscala({candidatos: c}, [3, 2], 1, e.area);"
           " return [A.escalaDibujo(a, n), A.avisoOtraEscala(a, n)]; });", {"casos": casos, "area": AREA})
    assert [x[0] for x in r] == [20, 20, None, None, 50, 25, None]
    assert r[0][1] == ("El dibujo es a 1:20 y lo va a poner a 1:50: saldrá a 0,4 veces su tamaño "
                       "(también los textos).")
    assert [bool(x[1]) for x in r] == [True, False, False, False, False, True, True]


def test_tamano_en_la_hoja():
    r = js("return [A.textoTamano([3.8, 1.9], 10, 1, e), A.textoTamano([3.8, 1.9], 1, 1, e)];", AREA)
    assert r[0]["cabe"] and r[0]["texto"] == "En la hoja a 1:10 (con holgura): 382,0 × 192,0 mm. Cabe."
    assert not r[1]["cabe"] and "NO CABE: sobran" in r[1]["texto"]


def test_nombre_libre_de_hasta_32_letras():
    largo = "027_12_SECCION_LONGITUDINAL_CON_TRAMPA_DE_ACEITE_GEOMETRIA"
    r = js("const u = []; for (const n of e) u.push(A.nombreLibre(n, u)); return u;",
           ["033_18_TAPA", "033_18_tapa", "033_18_TAPA", largo, largo, "Sección ñ 1", "…"])
    assert r[:3] == ["033_18_TAPA", "033_18_tapa_2", "033_18_TAPA_3"]
    assert r[3] == largo[:32] and r[4] == largo[:30] + "_2" and r[5] == "Seccion_n_1"
    assert all(0 < len(n) <= 32 for n in r)


def test_es_de_la_carpeta_de_bloques(tmp_path):
    r = js("return e.map((x) => A.esDeCarpeta(x, '../data/input/bloques'));",
           ["../data/input/bloques/A.dxf", "..\\data\\input\\bloques\\sub\\A.dxf",
            "../data/input/bloques2/A.dxf", "../../Downloads/PRGD.dxf", None])
    assert r == [True, True, False, False, False]
    assert js("return A.esDeCarpeta('../x/A.dxf', null);") is False
    assert ruta_relativa(tmp_path / "data" / "b", tmp_path / "editor") == "../data/b"


def test_pedidos_de_bloques_llevan_su_sha256():
    """Los bloques se exportan cada uno con su DXF; las zonas viejas, con el cargado."""
    codigo = """
      const zona = (id, sha) => ({ id, escala: 20, centro: [300, 300], bloque: { nombre: id, tamano_m: [4, 2],
        dxf: { sha256: sha, nombre: id + ".dxf" }, zona: { rect: [0, 0, 4, 2], capas: null, excluir: null } } });
      const cat = (sha) => ({ dxf: { sha256: sha, nombre: sha }, sesion_activa: true });
      const de = (dxf) => ({ a: cat("a"), b: cat("b"), roto: { error: "ya no está" }, nuevo: { abriendo: true } })[dxf.sha256] || null;
      const c = [zona("A", "a"), zona("B", "b"), zona("R", "roto"), zona("N", "nuevo"), zona("V", "viejo"), zona("S", "otro")];
      return [Z.pedidosZonas(c, cat("viejo"), e, null, false, de), Z.pedidosZonas(c, null, e, null, false, de),
        Z.colaDeHojas([{ indice: 0, nombre: "H", colocaciones: c }], cat("viejo"), e, null, false, de).cola.length];
    """
    con, sin, cola = js(codigo, AREA)
    assert [(p["id"], p["cuerpo"].get("sha256")) for p in con["pedidos"]] == [
        ("A", "a"), ("B", "b"), ("V", None)]
    assert [o["id"] for o in con["omitidos"]] == ["R", "N", "S"]
    assert con["omitidos"][0]["motivo"] == "ya no está"
    assert [p["id"] for p in sin["pedidos"]] == ["A", "B"] and cola == 3
