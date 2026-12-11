"""Rosas de 8 puntas en el editor (proyecto versión 10, R3), en Node: leer y guardar igual que Python, el giro
con la ventana, la caja igual que rosa_detalle.caja_en_papel, las rutas SVG y abrir/guardar el proyecto (que
Python lo lea y lo componga)."""

import json
from pathlib import Path

import pytest
from conftest import RECT_CAD
from test_editor_bloques_js import entorno_editor  # noqa: F401 (fixture)
from test_editor_js import js

import componedor
from componedor.componer import componer_plano
from componedor.plano_proyecto import leer_proyecto
from componedor.rosa_detalle import RosaColocada, caja_en_papel, cargar_geometria
from componedor.ventana_detalle import SIGNO_GIRO

CARPETA = Path(componedor.__path__[0]) / "editor"
GEOMETRIA = Path(__file__).resolve().parents[1] / "formatos" / "rosa_8_puntas.json"
CENTRO_RECT = [(RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2]
ZONA = [22.7, 22.7, 662.4, 571.3]


def _r(codigo, entrada=None):
    return js(f"const R = require({json.dumps(str(CARPETA / 'editor_rosas.js'))}); " + codigo, entrada)


def _geo():
    return json.loads(GEOMETRIA.read_text(encoding="utf-8"))


# --- leer y guardar -----------------------------------------------------------------------------------

def test_leer_y_guardar_sueltas_y_de_detalle():
    rosas = [{"centro_mm": [100, 200], "giro_grados": 15},
             {"centro_mm": [300.123, 200], "detalle": "via", "ajuste_grados": 1.3, "diametro_mm": 20},
             {"centro_mm": [50, 60]}]
    r = _r("const l = R.leer(entrada); return {errores: l.errores, uids: l.rosas.map((x) => R.esUid(x.uid)), "
           "modelo: l.rosas.map(({uid, ...resto}) => resto), guardado: l.rosas.map(R.paraGuardar)};", rosas)
    assert r["errores"] == [] and r["uids"] == [True, True, True]
    assert r["modelo"][1] == {"centro": [300.123, 200], "diametro": 20, "giro": 0, "detalle": "via", "ajuste": 1.3}
    assert r["guardado"] == [rosas[0], dict(rosas[1], centro_mm=[300.12, 200]), rosas[2]]


@pytest.mark.parametrize("rosa, mensaje", [
    ({"centro_mm": [1]}, "rosas[0].centro_mm: se esperaba [x, y]"),
    ({"centro_mm": [1, 2], "diametro_mm": 301}, "rosas[0].diametro_mm"),
    ({"centro_mm": [1, 2], "giro_grados": 400}, "rosas[0].giro_grados"),
    ({"centro_mm": [1, 2], "detalle": "a", "giro_grados": 5}, "use «ajuste_grados»"),
    ({"centro_mm": [1, 2], "ajuste_grados": 1}, "una suelta lleva «giro_grados»"),
    ({"centro_mm": [1, 2], "color": "rojo"}, "rosas[0].color: campo no reconocido"),
    ("rosa", "rosas[0]: se esperaba un objeto"),
])
def test_leer_avisa_lo_mismo_que_python(rosa, mensaje):
    r = _r("return R.leer(entrada);", [rosa])
    assert r["rosas"] == [] and any(mensaje in e for e in r["errores"]), r["errores"]


def test_leer_sin_rosas_y_que_no_es_lista():
    assert _r("return [R.leer(undefined), R.leer({})].map((l) => [l.rosas.length, l.errores.length]);") == [[0, 0], [0, 1]]


# --- geometría ----------------------------------------------------------------------------------------

def test_signo_del_giro_igual_que_python():
    assert _r("return R.SIGNO_GIRO;") == SIGNO_GIRO


def test_giro_de_suma_la_ventana_y_el_ajuste():
    r = _r("""const suelta = {centro: [0, 0], diametro: null, giro: 7, detalle: null, ajuste: 0};
      const deDetalle = {centro: [0, 0], diametro: null, giro: 0, detalle: "a", ajuste: 1.3};
      return [R.giroDe(suelta, {a: 59.4}), R.giroDe(deDetalle, {a: 59.4}), R.giroDe(deDetalle, {})];""")
    assert r == pytest.approx([7, 60.7, 1.3])


@pytest.mark.parametrize("giro, ajuste, ventana", [(0.0, 0.0, None), (33.0, 0.0, None), (0.0, 1.3, 59.4)])
def test_caja_igual_que_python(giro, ajuste, ventana):
    rosa = {"centro": [300.0, 250.0], "diametro": None, "giro": giro, "detalle": "a" if ventana else None,
            "ajuste": ajuste}
    caja = _r("return R.caja(entrada.r, entrada.geo, entrada.giros);",
              {"r": rosa, "geo": _geo(), "giros": {"a": ventana} if ventana else {}})
    total = giro + ajuste + (ventana or 0)
    esperada = caja_en_papel(cargar_geometria(GEOMETRIA), RosaColocada(0, (300.0, 250.0), 26.4, total))
    assert caja == pytest.approx(list(esperada), abs=1e-6)


def test_rutas_svg_y_transform():
    r = _r("""const geo = entrada; const rutas = R.rutasSvg(geo);
      const t = R.transformSvg({centro: [100, 200], diametro: 40, giro: 30, detalle: null, ajuste: 0}, geo, {},
        (x, y) => [x * 2, (594 - y) * 2], 2);
      return {trazo: rutas.trazo, relleno: rutas.relleno, t, otra: R.rutasSvg(geo) === rutas,
              guardable: Object.keys(geo).includes("_rutas")};""", _geo())
    assert r["trazo"].startswith("M") and r["trazo"].count("A") == 8  # 8 arcos
    assert r["trazo"].count("M") == 38 + 8 and r["relleno"].count("Z") >= 8
    assert "M0 -1" in r["trazo"]  # la punta norte, arriba en la pantalla (Y abajo)
    assert r["t"] == "translate(200 788) rotate(-30) scale(40)"  # antihorario en la hoja = −30 en el SVG
    assert r["otra"] is True and r["guardable"] is False  # se calcula una vez y no se guarda


def test_centro_limitado_y_advertencias():
    r = _r("""const geo = entrada.geo; const z = entrada.zona;
      const afuera = {uid: "u1", centro: [25, 300], diametro: null, giro: 0, detalle: null, ajuste: 0};
      const huerfana = {uid: "u2", centro: [300, 300], diametro: null, giro: 0, detalle: "zz", ajuste: 0};
      const centro = R.centroLimitado(afuera, geo, {}, afuera.centro, z);
      const dentro = Object.assign({}, afuera, {centro});
      return {centro, caja: R.caja(dentro, geo, {}),
              avisos: R.advertencias([afuera, huerfana, dentro], geo, {}, z, ["a"]),
              sinGeo: R.advertencias([afuera], null, {}, z, [])};""", {"geo": _geo(), "zona": ZONA})
    assert ZONA[0] <= r["caja"][0] < ZONA[0] + 0.011 and r["centro"][1] == 300  # dentro, aun redondeado
    textos = [(a["ids"], a["texto"]) for a in r["avisos"]]
    assert all(a["nivel"] == "muy_fuerte" for a in r["avisos"]) and len(textos) == 2
    assert textos[0][0] == ["u1"] and "se sale del área de dibujo" in textos[0][1]
    assert textos[1][0] == ["u2"] and "«zz» no es un detalle de esta hoja" in textos[1][1]
    assert "clave «rosa_detalle»" in r["sinGeo"][0]["texto"]


def test_llevar_con_detalle_solo_las_suyas_y_dentro_del_area():
    r = _r("""const geo = entrada.geo; const z = entrada.zona;
      const rosas = [{uid: "u1", centro: [300, 300], diametro: null, giro: 0, detalle: "via", ajuste: 0},
                     {uid: "u2", centro: [300, 300], diametro: null, giro: 0, detalle: null, ajuste: 0},
                     {uid: "u3", centro: [300, 300], diametro: null, giro: 0, detalle: "otro", ajuste: 0},
                     {uid: "u4", centro: [40, 300], diametro: null, giro: 0, detalle: "via", ajuste: 0}];
      const n = R.llevarConDetalle(rosas, "via", [12.5, -7], geo, {via: 30}, z);
      const quieto = R.llevarConDetalle(rosas, "via", [0, 0], geo, {}, z);
      R.llevarConDetalle(rosas, "via", [-100, 0], geo, {via: 30}, z);
      return {n, quieto, centros: rosas.map((x) => x.centro), cajaFinal: R.caja(rosas[3], geo, {via: 30})};""",
           {"geo": _geo(), "zona": ZONA})
    assert r["n"] == 2 and r["quieto"] == 0
    assert r["centros"][0] == [212.5, 293] and r["centros"][1] == [300, 300] and r["centros"][2] == [300, 300]
    assert ZONA[0] <= r["cajaFinal"][0] < ZONA[0] + 0.011  # la empuja dentro del área, no la saca


def test_clonar_da_otro_uid():
    r = _r("""const a = {uid: R.nuevoUid(), centro: [1, 2], diametro: null, giro: 0, detalle: null, ajuste: 0};
      const b = R.clonar(a); b.centro[0] = 9; return [a.uid !== b.uid, a.centro[0]];""")
    assert r == [True, 1]


# --- proyecto ------------------------------------------------------------------------------------------

LEER_Y_GUARDAR = """
  const P = require(entrada.proyecto_js); const R = require(entrada.rosas_js);
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const hojas = () => l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, tablas: h.tablas,
    rosas: h.rosas.map(R.paraGuardar), extra: {original: h.resultado.original, rotulo: h.resultado.rotulo}}));
  const igual = P.serializarProyecto(hojas(), entrada.datos, {});
  const rosas = l.hojas[0].rosas;
  CAMBIO
  return {errores: l.errores, version: l.version, igual, cambiado: P.serializarProyecto(hojas(), entrada.datos, {})};
"""


def _leer_y_guardar(datos, proyecto, cambio=""):
    return js(LEER_Y_GUARDAR.replace("CAMBIO", cambio), {
        "proyecto": proyecto, "datos": datos, "proyecto_js": str(CARPETA / "editor_proyecto.js"),
        "rosas_js": str(CARPETA / "editor_rosas.js")})


def _proyecto(datos, version=10, rosas=None, ventana=True):
    detalle = {"id": "a", "manifiesto": datos["detalles"][0]["manifiesto"]}
    if ventana:
        detalle["ventana"] = {"centro_mm": [300, 300], "tamano_mm": [240, 100], "centro_cad": CENTRO_RECT,
                              "giro_grados": 59.4}
    else:
        detalle["posicion_mm"] = [100, 100]
    hoja = {"nombre": "Hoja 1", "detalles": [detalle]}
    if rosas is not None:
        hoja["rosas"] = rosas
    return {"version": version, "formato": datos["formato"], "hojas": [hoja]}


def test_los_datos_del_editor_traen_la_geometria(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    geo = datos["rosa_detalle"]
    assert set(geo) == {"lineas", "arcos", "rellenos", "letras", "caja", "diametro_por_defecto_mm", "grosor_mm"}
    assert geo["diametro_por_defecto_mm"] == 26.4


def test_abre_y_guarda_rosas_y_python_lo_compone(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    rosas = [{"centro_mm": [80, 500]}, {"centro_mm": [550, 480], "detalle": "a", "ajuste_grados": 1.3}]
    proyecto = _proyecto(datos, rosas=rosas)
    r = _leer_y_guardar(datos, proyecto, """
      rosas[0].giro = 12.5; rosas[1].diametro = 30;""")
    assert r["errores"] == [] and r["version"] == 10
    assert json.loads(r["igual"]) == proyecto  # sin tocar nada: lo mismo
    salida = json.loads(r["cambiado"])
    assert salida["hojas"][0]["rosas"] == [{"centro_mm": [80, 500], "giro_grados": 12.5},
                                           dict(rosas[1], diametro_mm=30)]
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["cambiado"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == [] and p.hojas[0].problemas == []
    resultado = componer_plano(p.hojas[0].plano, carpeta / "editor" / "obra.pdf")
    assert [n for n, _ in resultado.rosas] == [1, 2]


def test_rosas_solo_en_la_10_y_una_rosa_da_la_10(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _leer_y_guardar(datos, _proyecto(datos, version=9, rosas=[{"centro_mm": [80, 500]}], ventana=False))
    assert any("«rosas» solo existe en la versión 10" in e for e in r["errores"])
    r = _leer_y_guardar(datos, _proyecto(datos, rosas=[{"centro_mm": [80, 500], "giro_grados": 999}]))
    assert any("rosas[0].giro_grados" in e for e in r["errores"])
    # Un plano 8 sin ventanas: al poner una rosa se guarda como 10; sin rosas, sigue en 8.
    proyecto = _proyecto(datos, version=8, ventana=False)
    r = _leer_y_guardar(datos, proyecto)
    assert json.loads(r["igual"]) == proyecto
    r = _leer_y_guardar(datos, proyecto, """
      rosas.push({uid: R.nuevoUid(), centro: [80, 500], diametro: null, giro: 0, detalle: null, ajuste: 0});""")
    salida = json.loads(r["cambiado"])
    assert salida["version"] == 10 and salida["hojas"][0]["rosas"] == [{"centro_mm": [80, 500]}]
