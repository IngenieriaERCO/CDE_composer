"""Ventana de un detalle en el editor (proyecto versión 10, R2), en Node: la geometría igual que
ventana_detalle.py, pan y giro con el ratón, avisos de cobertura, y leer/guardar la versión 10 sin
romper la 8 y la 9 (y que Python lo lea y lo componga)."""

import json
import math
from pathlib import Path

import pytest
from conftest import RECT_CAD
from test_editor_bloques_js import entorno_editor  # noqa: F401 (fixture)
from test_editor_js import js

import componedor
from componedor.cad_a_papel import MatrizCad
from componedor.componer import componer_plano
from componedor.plano_proyecto import leer_proyecto
from componedor.ventana_detalle import (
    SIGNO_GIRO,
    VentanaPlano,
    origen_pagina,
    pagina_a_papel,
)

CARPETA = Path(componedor.__path__[0]) / "editor"
CENTRO_RECT = [(RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2]
# Una página de paquete sintética con la matriz girada (b y c distintos de 0), para comparar con Python.
MATRIZ = [18.0, 4.0, 3.0, -17.0, -1000.0, 2500.0]
DETALLE = {"cad_a_pagina": MATRIZ, "tamano_pagina_mm": [300.0, 200.0]}


def _v(codigo, entrada=None):
    return js(f"const V = require({json.dumps(str(CARPETA / 'editor_ventana.js'))}); " + codigo, entrada)


def _p(codigo, entrada):
    return js(f"const P = require({json.dumps(str(CARPETA / 'editor_proyecto.js'))}); " + codigo, entrada)


def _ventana(centro=(300.0, 300.0), tamano=(240.0, 100.0), cad=CENTRO_RECT, giro=None):
    v = {"centro_mm": list(centro), "tamano_mm": list(tamano), "centro_cad": list(cad)}
    if giro is not None:
        v["giro_grados"] = giro
    return v


# --- geometría ------------------------------------------------------------------------------------

def test_signo_del_giro_igual_que_python():
    assert _v("return V.SIGNO_GIRO;") == SIGNO_GIRO


@pytest.mark.parametrize("giro", [0.0, 59.4, -120.0])
def test_pagina_a_papel_igual_que_python(giro):
    v = {"centro": [320.0, 250.0], "tamano": [200.0, 90.0], "centro_cad": [70.0, 130.0], "giro": giro}
    puntos = [[0, 0], [300, 0], [300, 200], [12.5, 77.25]]
    r = _v("""const v = entrada.v; const d = entrada.d;
      return {origen: V.origenPagina(v, d), puntos: entrada.puntos.map(([x, y]) => V.paginaAPapel(v, d, x, y)),
        vuelta: entrada.puntos.map(([x, y]) => V.papelAPagina(v, d, ...V.paginaAPapel(v, d, x, y)))};""",
           {"v": v, "d": DETALLE, "puntos": puntos})
    py = VentanaPlano((320.0, 250.0), (200.0, 90.0), (70.0, 130.0), giro)
    matriz = MatrizCad(*MATRIZ)
    origen = origen_pagina(py, matriz, 200.0)
    assert r["origen"] == pytest.approx(list(origen))
    transformar = pagina_a_papel(py, origen, 200.0)
    for (x, y), papel, vuelta in zip(puntos, r["puntos"], r["vuelta"]):
        assert papel == pytest.approx(list(transformar(x, y)), abs=1e-9)
        assert vuelta == pytest.approx([x, y], abs=1e-9)


def test_el_centro_cad_cae_en_el_centro_del_recuadro_y_pan_arrastrado():
    r = _v("""const v = {centro: [320, 250], tamano: [200, 90], centro_cad: [70, 130], giro: 30};
      const d = entrada;
      const pagina = V.cadAPagina(d.cad_a_pagina, 70, 130);
      const movida = V.panArrastrado(v, d, [15, -4]);
      // El punto CAD que estaba en el centro queda 15 mm a la derecha y 4 abajo (el dibujo sigue al ratón).
      const p = V.cadAPagina(d.cad_a_pagina, ...v.centro_cad);
      const antes = V.paginaAPapel(movida, d, p[0], p[1]);
      return {centro: V.paginaAPapel(v, d, pagina[0], pagina[1]), antes, recuadro: movida.centro, giro: movida.giro,
        cad: V.papelACad(v, d, 320, 250)};""", DETALLE)
    assert r["centro"] == pytest.approx([320, 250]) and r["cad"] == pytest.approx([70, 130])
    assert r["antes"] == pytest.approx([335, 246]) and r["recuadro"] == [320, 250] and r["giro"] == 30


def test_giro_con_la_manija():
    r = _v("""const c = [100, 100];
      return [V.giroPorManija(0, c, [110, 100], [100, 110], false),   // un cuarto de vuelta antihorario
              V.giroPorManija(0, c, [110, 100], [100, 90], false),    // un cuarto horario
              V.giroPorManija(10, c, [110, 100], [110, 107.3], false),
              V.giroPorManija(10, c, [110, 100], [110, 107.3], true),  // Shift: de 5 en 5
              V.giroPorManija(170, c, [110, 100], [100, 110], false),  // pasa de 180: −100
              V.normalizarGiro(-180), V.normalizarGiro(540), V.normalizarGiro(-0.0)];""")
    a = math.degrees(math.atan2(7.3, 10))
    assert r[0] == pytest.approx(90) and r[1] == pytest.approx(-90)
    assert r[2] == pytest.approx(round(10 + a, 1)) and r[3] == 45
    assert r[4] == pytest.approx(-100) and r[5:] == [180, 180, 0]


def test_manija_gira_con_el_dibujo():
    r = _v("""const v = {centro: [100, 100], tamano: [80, 40], centro_cad: [0, 0], giro: 0};
      return [V.posicionManija(v, 5), V.posicionManija(Object.assign({}, v, {giro: 90}), 5)];""")
    assert r[0] == pytest.approx([100, 125]) and r[1] == pytest.approx([75, 100])


def test_cobertura_del_recuadro():
    r = _v("""const d = {cad_a_pagina: [1, 0, 0, -1, 0, 200], tamano_pagina_mm: [300, 200]};
      // centro_cad [150, 100] = el centro de la página; recuadro 100 × 50.
      const v = {centro: [400, 300], tamano: [100, 50], centro_cad: [150, 100], giro: 0};
      return [V.cobertura(v, d),
              V.cobertura(Object.assign({}, v, {giro: 59.4}), d),
              V.cobertura(Object.assign({}, v, {centro_cad: [290, 100]}), d),  // pasa del borde derecho
              V.cobertura(Object.assign({}, v, {centro_cad: [600, 100]}), d),  // nada
              /* girado ya no cabe: */ V.cobertura(Object.assign({}, v, {tamano: [280, 180], giro: 30}), d)];""")
    assert r == [{"toca": True, "completa": True}, {"toca": True, "completa": True},
                 {"toca": True, "completa": False}, {"toca": False, "completa": False},
                 {"toca": True, "completa": False}]


def test_mover_tamano_y_guardar_redondeado_hacia_dentro():
    zona = [22.7, 22.7, 662.4, 571.3]
    r = _v("""const z = entrada;
      const v = {centro: [100, 100], tamano: [100.004, 50], centro_cad: [1.234567891, 2], giro: 0};
      return {afuera: V.mover(v, [0, 600], z), grande: V.conTamano(v, [700, 50], z),
        guardada: V.paraGuardar(V.mover(v, [0, 0], z), z),
        girada: V.paraGuardar(Object.assign({}, v, {giro: 59.40000001}), z).giro_grados,
        desde: V.desdeColocacion({cad_a_pagina: [1, 0, 0, -1, 0, 200], tamano_pagina_mm: [300, 200]}, [10, 20],
          [30, 40, 130, 90])};""", zona)
    assert r["afuera"]["centro"] == pytest.approx([22.7 + 50.002, 571.3 - 25])
    assert r["grande"] is None
    g = r["guardada"]
    assert g["tamano_mm"] == [100.0, 50] and g["centro_cad"] == [1.2346, 2] and "giro_grados" not in g
    assert g["centro_mm"][0] - 50 >= 22.7 - 1e-9  # el recuadro no se sale del área al redondear
    assert r["girada"] == 59.4
    # Una ventana desde un detalle normal muestra lo mismo: centro del visible y su punto CAD.
    assert r["desde"] == {"centro": [80, 65], "tamano": [100, 50], "centro_cad": [70, 45], "giro": 0}


def test_leer_errores():
    r = _v("""const e = [];
      const malas = [V.leer([], "d", e), V.leer({centro_mm: [1, 2], tamano_mm: [0, 5], centro_cad: [1, 1], x: 1}, "d", e),
                     V.leer({centro_mm: [1, 2], tamano_mm: [5, 5], centro_cad: [1, 1], giro_grados: 400}, "d", e)];
      return {malas, errores: e, buena: V.leer({centro_mm: [1, 2], tamano_mm: [5, 5], centro_cad: [3, 4]}, "d", [])};""")
    assert r["malas"] == [None, None, None]
    assert any("d.ventana.x: campo no reconocido" in x for x in r["errores"])
    assert any("tamano_mm" in x for x in r["errores"]) and any("giro_grados" in x for x in r["errores"])
    assert r["buena"] == {"centro": [1, 2], "tamano": [5, 5], "centro_cad": [3, 4], "giro": 0}
    assert _v("return [V.leerNumero('59,4'), V.leerNumero(' -3.5 '), V.leerNumero('1e3'), V.leerNumero('abc')];") == \
        [59.4, -3.5, None, None]


# --- proyecto versión 10 ---------------------------------------------------------------------------

def _proyecto(datos, detalles, version=10, **hoja):
    return {"version": version, "formato": datos["formato"],
            "hojas": [{"nombre": "Hoja 1", "detalles": detalles, **hoja}]}


def _detalle(datos, ident="a", **ventana):
    return {"id": ident, "manifiesto": datos["detalles"][0]["manifiesto"], "ventana": _ventana(**ventana)}


LEER_Y_GUARDAR = """
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const hojas = () => l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, tablas: h.tablas,
    extra: {original: h.resultado.original, rotulo: h.resultado.rotulo}}));
  const igual = P.serializarProyecto(hojas(), entrada.datos, {});
  const c = l.hojas[0].resultado.colocaciones;
  CAMBIO
  return {errores: l.errores, avisos: l.hojas[0].resultado.avisos, version: l.version, igual,
    cambiado: P.serializarProyecto(hojas(), entrada.datos, {}), pos: c.map((x) => x.pos)};
"""


def _leer_y_guardar(datos, proyecto, cambio=""):
    return _p(LEER_Y_GUARDAR.replace("CAMBIO", cambio), {"proyecto": proyecto, "datos": datos,
              "ventana": str(CARPETA / "editor_ventana.js"), "logica": str(CARPETA / "editor_logica.js")})


def test_abre_y_guarda_la_version_10_igual(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    proyecto = _proyecto(datos, [_detalle(datos, giro=59.4), _detalle(datos, "a_2", centro=(300.0, 450.0))])
    texto = json.dumps(proyecto, indent=2) + "\n"
    r = _leer_y_guardar(datos, proyecto, """
      const V = require(entrada.ventana);
      c[0].ventana = Object.assign(V.clonar(c[0].ventana), {giro: -30.25});
      c[1].ventana = V.panArrastrado(c[1].ventana, c[1].detalle, [5, 0]);""")
    assert r["errores"] == [] and r["avisos"] == [] and r["version"] == 10
    assert json.loads(r["igual"]) == json.loads(texto)  # sin tocar nada: lo mismo
    salida = json.loads(r["cambiado"])
    d0, d1 = salida["hojas"][0]["detalles"]
    assert salida["version"] == 10 and d0["ventana"]["giro_grados"] == -30.25
    assert "posicion_mm" not in d0 and "margen_mm" not in d0 and "giro_grados" not in d1["ventana"]
    assert d1["ventana"]["centro_mm"] == [300.0, 450.0] and d1["ventana"]["centro_cad"] != CENTRO_RECT
    # Python lo lee y lo compone: el mismo paquete en dos ventanas, una girada.
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["cambiado"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == []
    (h,) = p.hojas
    assert [d.ventana.giro_grados for d in h.plano.detalles] == [-30.25, 0.0]
    componer_plano(h.plano, carpeta / "editor" / "obra.pdf")


def test_version_10_errores_y_ajustes(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    # «ventana» en la 9: error; con posicion_mm: error.
    r = _leer_y_guardar(datos, _proyecto(datos, [_detalle(datos)], version=9))
    assert any("ventana: solo existe en la versión 10 del proyecto" in e for e in r["errores"])
    con_pos = dict(_detalle(datos), posicion_mm=[30, 30])
    r = _leer_y_guardar(datos, _proyecto(datos, [con_pos]))
    assert any("con \"ventana\" no van posicion_mm" in e for e in r["errores"])
    # Un recuadro que se sale del área se corre (con aviso) y al guardar queda dentro.
    r = _leer_y_guardar(datos, _proyecto(datos, [_detalle(datos, centro=(10.0, 300.0))]))
    assert r["errores"] == [] and len(r["avisos"]) == 1 and "se salía del área" in r["avisos"][0]
    assert json.loads(r["cambiado"])["hojas"][0]["detalles"][0]["ventana"]["centro_mm"] == [22.7 + 120, 300.0]
    # Un catálogo sin la matriz CAD no puede abrir una ventana.
    sin = json.loads(json.dumps(datos))
    sin["detalles"][0]["cad_a_pagina"] = None
    r = _leer_y_guardar(sin, _proyecto(datos, [_detalle(datos)]))
    assert any("matriz CAD" in e for e in r["errores"])


def test_planos_8_y_9_no_cambian_y_pasar_a_ventana_da_la_10(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    normal = {"id": "a", "manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40]}
    proyecto = _proyecto(datos, [normal], version=8)
    r = _leer_y_guardar(datos, proyecto)
    assert r["errores"] == [] and json.loads(r["igual"]) == proyecto
    # Una 9 se abre igual (sin tablas se guarda como 8, como antes de la 10).
    r = _leer_y_guardar(datos, _proyecto(datos, [normal], version=9, tablas=[]))
    assert r["errores"] == [] and json.loads(r["igual"])["hojas"][0]["detalles"] == [normal]
    # Al pasar a ventana (sin moverlo), el recuadro muestra lo mismo: su página queda en el mismo sitio.
    r = _leer_y_guardar(datos, _proyecto(datos, [normal], version=8), """
      const V = require(entrada.ventana); const L = require(entrada.logica);
      const visible = L.visibleEnPapel(c[0].detalle, c[0].pos, L.margenDe(c[0], entrada.datos));
      c[0].ventana = V.desdeColocacion(c[0].detalle, c[0].pos, visible);
      c[0].pos = V.origenPagina(c[0].ventana, c[0].detalle);""")
    assert r["errores"] == [] and r["pos"][0] == pytest.approx([30, 40])
    salida = json.loads(r["cambiado"])
    assert salida["version"] == 10 and "posicion_mm" not in salida["hojas"][0]["detalles"][0]



# --- «Cuadrícula» de un detalle sin ortofoto -------------------------------------------------------

def test_cuadricula_del_detalle_sin_ortofoto_ida_y_vuelta(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    con = dict(_detalle(datos), cuadricula=True)
    proyecto = _proyecto(datos, [con, _detalle(datos, "a_2", centro=(300.0, 450.0))],
                         cuadricula={"visible": True, "intervalo_m": 20})
    r = _p("""
      const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
      if (l.errores.length) return {errores: l.errores};
      const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, tablas: h.tablas,
        cuadricula: h.cuadricula, extra: {original: h.resultado.original, rotulo: h.resultado.rotulo}}));
      return {errores: l.errores, cuadricula: l.hojas[0].cuadricula,
        marcas: l.hojas[0].resultado.colocaciones.map((c) => c.cuadricula === true),
        texto: P.serializarProyecto(hojas, entrada.datos, {})};""", {"proyecto": proyecto, "datos": datos})
    assert r["errores"] == [] and r["marcas"] == [True, False]
    assert r["cuadricula"]["visible"] is True and r["cuadricula"]["intervalo_m"] == 20
    salida = json.loads(r["texto"])
    assert salida == proyecto  # sin ortofoto la cuadrícula de la hoja y la del detalle se guardan igual
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == [] and [d.cuadricula for d in p.hojas[0].plano.detalles] == [True, False]


def test_cuadricula_del_detalle_errores(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _leer_y_guardar(datos, _proyecto(datos, [dict(_detalle(datos), cuadricula="si")]))
    assert any("cuadricula" in e and "true o false" in e for e in r["errores"])
    sin_ventana = {"id": "a", "manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40],
                   "cuadricula": True}
    r = _leer_y_guardar(datos, _proyecto(datos, [sin_ventana]))
    assert any("cuadricula" in e and "ventana" in e for e in r["errores"])
    r = _leer_y_guardar(datos, _proyecto(datos, [sin_ventana], version=9))
    assert any("cuadricula: solo existe en la versión 10" in e for e in r["errores"])
