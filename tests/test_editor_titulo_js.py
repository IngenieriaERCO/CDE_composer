"""Cuadro de título en el editor (editor_titulo.js y la lógica del plano), en Node: leer y guardar
"titulo", el nombre que se propone (igual que Python), el valor inicial y el arrastre dentro del área."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.componer import componer_plano
from componedor.plano import leer_plano
from componedor.titulo_detalle import leer_titulo, nombre_por_defecto
from test_editor_bloques_js import entorno_editor  # noqa: F401 (fixture)
from test_editor_js import entorno  # noqa: F401 (fixture)
from test_editor_plano_v6_js import borrador
from test_editor_plano_v6_js import guardar as guardar_v6

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
CARPETA = Path(componedor.__file__).parent / "editor"
AREA = [22.7, 22.7, 662.4, 571.3]
TILDES = {"CIMENTACION": "CIMENTACIÓN", "UBICACION": "UBICACIÓN", "SUBESTACION": "SUBESTACIÓN",
          "ISOMETRICO": "ISOMÉTRICO"}


def js(codigo: str, entrada=None):
    script = (
        f"const TT = require({json.dumps(str(CARPETA / 'editor_titulo.js'))});"
        f"const L = require({json.dumps(str(CARPETA / 'editor_logica.js'))});"
        "const entrada = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        f"const salida = (function () {{ {codigo} }})();"
        "process.stdout.write(JSON.stringify(salida === undefined ? null : salida));"
    )
    r = subprocess.run([NODE, "-e", script], input=json.dumps(entrada), capture_output=True,
                       text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


NOMBRES = ["001_01_PLANTA_GENERAL.dxf", "004_05_PLANTA_DE_CIMENTACION_01.dxf",
           "003_04_PLANTA_UBICACION_SUBESTACION_GD_02.dxf", "012_11_PLANTA_REJILLAS_PARTE_1.DXF",
           "013_11_ISOMETRICO_REJILLAS_PARTE_2", "UBICACION_-_SUBESTACION", "Corte_a-a.dxf", "7_VISTA.dxf",
           "001_01_CIMENTACIONES", "  002_02__VISTA__LATERAL  ",
           "001_01_PLANTA_GENERAL_1-500_pb4a909_t", "001_01_PLANTA_GENERAL_1-500_p7a663f_t",
           "001_01_PLANTA_GENERAL_1-12.5_t", "001_01_PLANTA_GENERAL_3fa9c2_1-500_pb4a909_t_2",
           "010_02_CORTE_A-A_1-50", "010_02_TIPO_pb4a909_t"]


def test_nombre_por_defecto_igual_que_python():
    r = js("return entrada.nombres.map((n) => [TT.nombrePorDefecto(n), TT.nombrePorDefecto(n, entrada.tildes)]);",
           {"nombres": NOMBRES, "tildes": TILDES})
    for nombre, (sin, con) in zip(NOMBRES, r):
        assert sin == nombre_por_defecto(nombre), nombre
        assert con == nombre_por_defecto(nombre, TILDES), nombre
    assert r[1][1] == "PLANTA DE CIMENTACIÓN 01" and r[2][1] == "PLANTA UBICACIÓN SUBESTACIÓN GD 02"
    # Los dos sufijos de paquete (CTB derivada y V2) se quitan; sin «_1-N» se dejan.
    assert [x[0] for x in r[10:14]] == ["PLANTA GENERAL"] * 4
    assert r[14][0] == "CORTE A-A" and r[15][0] == "TIPO PB4A909 T"


def test_valor_inicial():
    r = js("""return [TT.inicial("004_05_PLANTA_DE_CIMENTACION_01", entrada, true),
                      TT.inicial("004_05_PLANTA_DE_CIMENTACION_01", entrada, false)];""", TILDES)
    # Activado con marco; sin cuadro si el dibujo ya trae su nombre y escala (regla de «Mostrar escala»).
    assert r == [{"texto": "PLANTA DE CIMENTACIÓN 01", "marco": True}, None]


@pytest.mark.parametrize("valor", [
    {"texto": "  Planta  de cimentación ", "marco": False, "desplazamiento_mm": [1.5, -2]},
    {"texto": "VISTA"}, "PLANTA", {"texto": ""}, {"texto": "A\nB"}, {"texto": "X" * 121},
    {"texto": "A", "marco": "sí"}, {"texto": "A", "desplazamiento_mm": [1]}, {"texto": "A", "color": "rojo"},
])
def test_leer_igual_que_python(valor):
    """Lo que el editor acepta lo acepta Python (y al revés), con el mismo resultado."""
    r = js("""const errores = []; const t = TT.leer(entrada, "detalles[0]", errores);
              return {t, errores, guardado: t ? TT.paraGuardar(t) : null};""", valor)
    errores_py = []
    t = leer_titulo(valor, "detalles[0]", errores_py)
    assert (r["t"] is None) == (t is None)
    if t is None:
        assert len(r["errores"]) == 1 and r["errores"][0].split(":")[0] == errores_py[0].split(":")[0]
    else:
        assert r["guardado"]["texto"] == t.texto and r["guardado"]["marco"] == t.marco
        assert r["guardado"].get("desplazamiento_mm") == (list(t.desplazamiento_mm) if t.desplazamiento_mm else None)


def test_cambios_sin_tocar_el_objeto():
    r = js("""const t = {texto: "A", marco: true};
              const a = TT.conTexto(t, "  B  c "), b = TT.conMarco(t, false), c = TT.conDesplazamiento(t, [1.234, -5.678]);
              return {t, a, b, c, d: TT.conDesplazamiento(c, null), igual: TT.igual(t, {texto: "A"}),
                      distinto: TT.igual(t, c), vacios: TT.igual(undefined, null)};""")
    assert r["t"] == {"texto": "A", "marco": True}  # el original no cambia
    assert r["a"]["texto"] == "B c" and r["b"]["marco"] is False
    assert r["c"]["desplazamiento_mm"] == [1.23, -5.68] and "desplazamiento_mm" not in r["d"]
    assert r["igual"] is True and r["distinto"] is False and r["vacios"] is True


def test_arrastre_queda_dentro_del_area():
    debajo = [100.0, 180.0, 160.0, 188.43]
    r = js("""const a = entrada.area, d = entrada.debajo;
      return [TT.desplazamientoDentro(d, d, [12.345, -7.891], a),
              TT.desplazamientoDentro(d, d, [-500, 0], a),
              TT.desplazamientoDentro(d, d, [0, 1000], a),
              TT.desplazamientoDentro(d, [d[0] + 10, d[1] + 20, d[2] + 10, d[3] + 20], [5, 5], a)];""",
           {"area": AREA, "debajo": debajo})
    assert r[0] == [12.35, -7.89]
    assert r[1][0] == pytest.approx(22.7 - 100 + 0.0, abs=0.01) and debajo[0] + r[1][0] >= 22.7
    assert debajo[3] + r[2][1] <= 571.3 and debajo[3] + r[2][1] > 571.3 - 0.02
    assert r[3] == [15, 25]


# --- en el plano -------------------------------------------------------------------------------

def test_detalle_con_titulo_se_guarda_se_abre_y_componer_lo_acepta(entorno):  # noqa: F811
    carpeta, datos = entorno
    texto = js("""
        const d = entrada.datos.detalles[0];
        return L.serializarPlano([{id: "x", detalle: d, pos: [40, 300],
                                   titulo: {texto: "PLANTA DE CIMENTACIÓN", marco: true}},
                                  {id: "y", detalle: d, pos: [40, 100],
                                   titulo: {texto: "Vista", marco: false, desplazamiento_mm: [10, -2.5]}},
                                  {id: "z", detalle: d, pos: [340, 100]}], entrada.datos, {});
    """, {"datos": datos})
    guardado = json.loads(texto)
    assert guardado["version"] == 2
    assert [d.get("titulo") for d in guardado["detalles"]] == [
        {"texto": "PLANTA DE CIMENTACIÓN", "marco": True},
        {"texto": "Vista", "marco": False, "desplazamiento_mm": [10, -2.5]}, None]
    ruta = carpeta / "editor" / "plano.json"
    ruta.write_text(texto, encoding="utf-8")
    plano = leer_plano(ruta)
    assert [d.titulo.texto if d.titulo else None for d in plano.detalles] == ["PLANTA DE CIMENTACIÓN", "Vista", None]
    assert plano.detalles[1].titulo.desplazamiento_mm == (10.0, -2.5)
    componer_plano(plano, carpeta / "editor" / "plano.pdf")  # lo acepta (formato sin rótulo: sin textos)
    # Abrirlo y guardarlo sin tocar nada da el mismo JSON; cambiar el nombre lo escribe.
    r = js("""const l = L.leerPlano(entrada.texto, entrada.datos);
      const igual = L.serializarPlano(l.colocaciones, entrada.datos, {original: l.original});
      l.colocaciones[0].titulo = TT.conTexto(l.colocaciones[0].titulo, "OTRO");
      const cambiado = JSON.parse(L.serializarPlano(l.colocaciones, entrada.datos, {original: l.original}));
      return {errores: l.errores, titulos: l.colocaciones.map((c) => c.titulo || null),
              igual: igual === entrada.texto, cambiado: cambiado.detalles[0].titulo};""",
           {"texto": texto, "datos": datos})
    assert r["errores"] == [] and r["igual"] is True
    assert r["titulos"][2] is None and r["titulos"][1]["desplazamiento_mm"] == [10, -2.5]
    assert r["cambiado"] == {"texto": "OTRO", "marco": True}


def test_titulo_malo_o_en_version_1(entorno):  # noqa: F811
    _, datos = entorno
    d = {"id": "x", "manifiesto": "../input/a.manifest.json", "posicion_mm": [30, 40]}
    r = js("""return [L.leerPlano(JSON.stringify(entrada.v1), entrada.datos).errores,
                      L.leerPlano(JSON.stringify(entrada.malo), entrada.datos).errores];""",
           {"datos": datos, "v1": {"version": 1, "detalles": [dict(d, titulo={"texto": "A"})]},
            "malo": {"version": 2, "detalles": [dict(d, titulo={"texto": "A", "marco": 1})]}})
    assert r[0] == ["detalles[0].titulo: solo existe en la versión 2 del plano o posteriores."]
    assert r[1] == ["detalles[0].titulo.marco: se esperaba true o false."]


def test_titulo_de_un_borrador(entorno_editor):  # noqa: F811
    """El cuadro de título de una zona borrador se guarda en su zona, vuelve al abrir y Python lo lee."""
    carpeta, datos = entorno_editor
    con = borrador("Zona_01", 10, (342.55, 297.0))
    con["titulo"] = {"texto": "CORTE A-A", "marco": True, "desplazamiento_mm": [0, 12]}
    texto = guardar_v6(datos, [con, borrador("Zona_02", 20, (520, 180))])
    zonas = json.loads(texto)["dxf"][0]["zonas"]
    assert zonas[0]["titulo"] == {"texto": "CORTE A-A", "marco": True, "desplazamiento_mm": [0, 12]}
    assert "titulo" not in zonas[1]
    ruta = carpeta / "editor" / "plano.json"
    ruta.write_text(texto, encoding="utf-8")
    assert leer_plano(ruta).borradores[0].titulo.desplazamiento_mm == (0.0, 12.0)
