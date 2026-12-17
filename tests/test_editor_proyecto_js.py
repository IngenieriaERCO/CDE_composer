"""Proyecto de varias hojas en el editor (plano versión 8, subfase 8b), en Node: leer y escribir
la versión 8 (cada hoja con la lógica de siempre), que Python lo lea igual, los planos viejos como
una hoja, automáticos por posición y nombres."""

import json

from test_editor_bloques_js import CATALOGO, SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_js import js

import componedor
from componedor.plano_proyecto import leer_proyecto

PROYECTO_JS = str(__import__("pathlib").Path(componedor.__path__[0]) / "editor" / "editor_proyecto.js")
RECT = [4736058.98, 2234185.8, 4736059.65, 2234186.45]


def _p(codigo, entrada):
    return js("const P = require(entrada.modulo); " + codigo, {"modulo": PROYECTO_JS, **entrada})


def _proyecto(datos):
    d = datos["detalles"][0]
    zona = {"dxf": "d1", "nombre": "Zona_01", "zona": RECT, "capas": None, "excluir": None,
            "escala": "1:20", "centro_mm": [342.55, 297.0], "tamano_m": [0.67, 0.65]}
    return {"version": 8, "formato": datos["formato"],
            "dxf": [{"id": "d1", "archivo": "VIA_SINTETICA_prueba.dxf", "sha256": SHA, "margen_mm": 5}],
            "hojas": [
                {"nombre": "Planta", "detalles": [{"id": "a", "manifiesto": d["manifiesto"], "posicion_mm": [30, 40]}],
                 "rotulo": {"titulo": "PLANTA", "no_plano": "ERCO-PL-106"}},
                {"nombre": "Perfil", "detalles": [], "zonas": [zona], "rotulo": {"titulo": "PERFIL"}},
                {"nombre": "Vacía", "detalles": [], "rotulo": {"hoja": "C"},
                 "copiado_de": {"hoja": "Planta", "revisar": ["notas"]}}]}


def test_leer_y_escribir_igual(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    proyecto = _proyecto(datos)
    r = _p("""
      const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
      const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones,
        extra: {original: h.resultado.original, rotulo: h.resultado.rotulo, copiado: h.resultado.copiado}}));
      return {errores: l.errores, nombres: l.hojas.map((h) => h.nombre),
        cuantas: l.hojas.map((h) => h.resultado.colocaciones.length),
        zona: l.hojas[1].resultado.colocaciones[0].bloque.zona.rect,
        texto: P.serializarProyecto(hojas, entrada.datos, {})};""", {"proyecto": proyecto, "datos": datos})
    assert r["errores"] == [] and r["nombres"] == ["Planta", "Perfil", "Vacía"]
    assert r["cuantas"] == [1, 1, 0] and r["zona"] == RECT  # la zona borrador es de la hoja 2
    salida = json.loads(r["texto"])
    assert salida["version"] == 8 and [h["nombre"] for h in salida["hojas"]] == ["Planta", "Perfil", "Vacía"]
    assert salida["dxf"] == [{"id": "d1", "archivo": "VIA_SINTETICA_prueba.dxf", "sha256": SHA, "margen_mm": 5}]
    assert salida["hojas"][1]["zonas"][0]["dxf"] == "d1" and "zonas" not in salida["hojas"][0]
    assert salida["hojas"][2]["copiado_de"] == {"hoja": "Planta", "revisar": ["notas"]}
    assert salida["hojas"][0]["rotulo"] == {"titulo": "PLANTA", "no_plano": "ERCO-PL-106"}
    # Python lo lee igual.
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == [] and [h.nombre for h in p.hojas] == ["Planta", "Perfil", "Vacía"]
    assert [z.nombre for z in p.hojas[1].plano.borradores] == ["Zona_01"]


def test_errores_y_planos_viejos(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    proyecto = _proyecto(datos)
    proyecto["hojas"][2]["nombre"] = "planta"
    proyecto["hojas"][1]["zonas"].append(dict(proyecto["hojas"][1]["zonas"][0]))
    viejo = {"version": 1, "detalles": [{"id": "x", "manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40]}]}
    r = _p("""return [P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos),
      P.leerProyecto(JSON.stringify(entrada.viejo), entrada.datos)].map((l) => ({errores: l.errores, version: l.version,
      nombres: l.hojas.map((h) => h.nombre)}));""", {"proyecto": proyecto, "viejo": viejo, "datos": datos})
    malo, uno = r
    assert any("Hoja 3 («planta»): el nombre está repetido" in e for e in malo["errores"])
    assert any("la zona «Zona_01» ya es de la hoja 2" in e for e in malo["errores"])
    assert malo["nombres"] == []
    assert uno == {"errores": [], "version": 1, "nombres": ["Hoja 1"]}  # un plano viejo: una hoja


def test_automaticos_y_nombres():
    r = _p("""return {
      auto: [0, 1, 2].map((i) => P.automaticosDeLista([{no_plano: "PL-106"}, {}, {hoja: "C"}], i,
        {hoja: "hoja_actual", de: "total_hojas", no_plano: "numero_siguiente"})),
      nombres: [P.nombreHojaNueva(["Planta"]), P.nombreHojaNueva(["Hoja 2", "hoja 3"])],
      guardar: [P.nombreParaGuardar("Pruebadecambio.json", true), P.nombreParaGuardar("Obra.hojas.json", true),
        P.nombreParaGuardar("Obra.json", false), P.nombreParaGuardar(null, false)],
      numero: [P.siguienteNumero("A-009"), P.siguienteNumero("X")],
      zona: P.nombreZonaLibre("Zona_01", new Set(["Zona_01", "Zona_01_2"]))};""", {})
    assert r["auto"] == [{"hoja": "1", "de": "3"}, {"hoja": "2", "de": "3", "no_plano": "PL-107"},
                         {"de": "3", "no_plano": "PL-108"}]
    assert r["nombres"] == ["Hoja 2", "Hoja 4"]
    assert r["guardar"] == ["Pruebadecambio_proyecto.json", "Obra_proyecto.json", "Obra.json", "proyecto.json"]
    assert r["numero"] == ["A-010", None] and r["zona"] == "Zona_01_3"


def test_cola_de_todas_las_hojas():
    """«Exportar todas las hojas» (8c): hoja por hoja, bloques y luego zonas; lo que no se pide
    (otro DXF, no cabe) va a la lista con su hoja; «volver a exportar» solo las zonas."""
    zonas_js = str(__import__("pathlib").Path(componedor.__path__[0]) / "editor" / "editor_zonas.js")
    r = js("""
      const E = require(entrada.zonas);
      const dxf = {sha256: entrada.sha, nombre: "VIA_SINTETICA_prueba.dxf", margen_mm: 5};
      const otro = {sha256: "f".repeat(64), nombre: "otro.dxf", margen_mm: 5};
      const bloque = (id, d) => ({id, escala: 50, centro: [342.55, 297], bloque: {handle: "1A1", tamano_m: [10, 4], dxf: d}});
      const zona = (id, escala) => ({id, escala, centro: [342.55, 297], bloque: {nombre: id, dxf, tamano_m: [0.67, 0.65],
        zona: {rect: entrada.rect, capas: null, excluir: null}}});
      const cat = {dxf: {sha256: entrada.sha, nombre: "VIA_SINTETICA_prueba.dxf"}, sesion_activa: true, bloques: [{handle: "1A1"}]};
      const hojas = [{indice: 0, nombre: "Planta", colocaciones: [zona("Zona_01", 20), bloque("Viga", dxf)]},
                     {indice: 1, nombre: "Perfil", colocaciones: [bloque("Ajeno", otro), zona("Zona_02", 1)]}];
      const area = [22.7, 22.7, 662.4, 571.3];
      const todas = E.colaDeHojas(hojas, cat, area, null, false);
      const zonas = E.colaDeHojas(hojas, cat, area, null, true);
      const corto = (l) => l.map((x) => [x.hoja, x.nombreHoja, x.id, x.bloque ? "bloque" : x.zona ? "zona" : x.motivo]);
      return {cola: corto(todas.cola), omitidos: corto(todas.omitidos), zonas: corto(zonas.cola)};""",
           {"zonas": zonas_js, "sha": SHA, "rect": RECT})
    assert r["cola"] == [[0, "Planta", "Viga", "bloque"], [0, "Planta", "Zona_01", "zona"]]
    assert [o[:3] for o in r["omitidos"]] == [[1, "Perfil", "Ajeno"], [1, "Perfil", "Zona_02"]]
    assert "otro.dxf" in r["omitidos"][0][3] and "no cabe" in r["omitidos"][1][3]
    assert r["zonas"] == [[0, "Planta", "Zona_01", "zona"]]


def test_dos_dxf_con_el_mismo_id_al_guardar_y_reabrir_cada_zona_apunta_al_suyo(entorno_editor, tmp_path):  # noqa: F811
    """Choque de ids (2026-12-15): el objeto de B.dxf trae «d1» de un plano abierto antes, y en este A.dxf
    también es «d1». Al guardar y reabrir, cada zona sigue apuntando a su DXF."""
    _, datos = entorno_editor
    sha_b = "b" * 64
    zona = lambda nombre, dxf: {"dxf": dxf, "nombre": nombre, "zona": RECT, "capas": None, "excluir": None,
                                "escala": "1:20", "centro_mm": [342.55, 297.0], "tamano_m": [0.67, 0.65]}
    proyecto = {"version": 8, "formato": datos["formato"],
                "dxf": [{"id": "d1", "archivo": "A.dxf", "sha256": SHA, "margen_mm": 5},
                        {"id": "d2", "archivo": "B.dxf", "sha256": sha_b, "margen_mm": 5}],
                "hojas": [{"nombre": "H1", "detalles": [], "zonas": [zona("Zona_A", "d1"), zona("Zona_B", "d2")]},
                          {"nombre": "H2", "detalles": [], "zonas": [zona("Zona_B2", "d2")]}]}
    r = _p("""
      const leer = (texto) => {
        const l = P.leerProyecto(texto, entrada.datos);
        return l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, extra: {}}));
      };
      const hojas = leer(JSON.stringify(entrada.proyecto));
      // Como dxfsPorSha del editor: un objeto por DXF en toda la sesión; el de B.dxf traía «d1» de antes.
      const deB = Object.assign({}, hojas[0].colocaciones[1].bloque.dxf, {id: "d1"});
      for (const h of hojas) for (const c of h.colocaciones) {
        if (c.bloque.dxf.archivo === "B.dxf") { c.bloque.dxf = deB; if (c.bloque.zona) c.bloque.zona.dxf = deB; }
      }
      const uno = P.serializarProyecto(hojas, entrada.datos, {});
      const dos = P.serializarProyecto(leer(uno), entrada.datos, {});
      return [uno, dos];""", {"proyecto": proyecto, "datos": datos})
    for texto in r:  # al guardar y al guardar otra vez lo reabierto
        salida = json.loads(texto)
        archivo = {d["id"]: d["archivo"] for d in salida["dxf"]}
        assert sorted(archivo.values()) == ["A.dxf", "B.dxf"]  # antes: solo A.dxf
        zonas = {z["nombre"]: archivo[z["dxf"]] for h in salida["hojas"] for z in h.get("zonas", [])}
        assert zonas == {"Zona_A": "A.dxf", "Zona_B": "B.dxf", "Zona_B2": "B.dxf"}
    ruta = tmp_path / "editor" / "choque.json"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(r[1], encoding="utf-8")
    assert leer_proyecto(ruta).problemas == []
