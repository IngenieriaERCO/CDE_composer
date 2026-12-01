"""Fase 13: la ortofoto es del proyecto y la cuadrícula, de cada hoja (plano versión 8, componer y
editor), y las ortofotos ya elegidas se recuerdan."""

import copy
import json
import os

import pytest
from conftest import MATRIZ_SINTETICA
from ortofoto_sintetica import crear_geotiff
from test_componer_ortofoto import POCO, entorno, plano  # noqa: F401 (entorno: fixture)
from test_editor_bloques_js import entorno_editor  # noqa: F401 (fixture)
from test_editor_ortofoto_js import js as js_orto
from test_editor_proyecto_js import _p, _proyecto

from componedor.cad_a_papel import MatrizCad
from componedor.componer_proyecto import componer_archivo_proyecto
from componedor.cuadricula import MAX_LINEAS, armar, contar, valores
from componedor.ortofoto_editor import ErrorOrtofoto, OrtofotoEditor
from componedor.ortofotos_recordadas import OrtofotosRecordadas
from componedor.plano_proyecto import leer_proyecto

# --- 13a: plano.json y componer -------------------------------------------------------------------


def proyecto(carpeta, *cuadriculas, **ortofoto):
    """Una hoja por cuadrícula ("" = sin la clave), todas con el mismo detalle y la misma foto."""
    plano(carpeta, **ortofoto)
    base = json.loads((carpeta / "planos" / "plano.json").read_text(encoding="utf-8"))
    detalle = dict(base["detalles"][0], ortofoto=True)
    hojas = [{"nombre": f"H{i}", "detalles": [detalle], **({} if c == "" else {"cuadricula": c})}
             for i, c in enumerate(cuadriculas, 1)]
    ruta = carpeta / "planos" / "obra.json"
    ruta.write_text(json.dumps({"version": 8, "formato": "../formato.json",
                                "ortofoto": base["ortofoto"], "hojas": hojas}), encoding="utf-8")
    return ruta


def test_cada_hoja_con_su_cuadricula_y_la_misma_foto(entorno):  # noqa: F811
    ruta = proyecto(entorno, {"visible": True, "intervalo_m": 2},
                    {"visible": True, "intervalo_m": 0.5}, {"visible": False}, "")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["ortofoto"]["cuadricula"] = {"visible": True, "intervalo_m": 4}
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == []
    o = [h.plano.ortofoto for h in p.hojas]
    assert [(x.cuadricula, x.intervalo_m) for x in o] == [(True, 2.0), (True, 0.5), (False, None),
                                                          (True, 4.0)]  # sin la clave, la global
    assert len({x.archivo for x in o}) == 1
    r = componer_archivo_proyecto(ruta, entorno / "obra.pdf", True, config_ortofoto=POCO)
    c = [h.resultado.cuadriculas for h in r.hojas]
    assert [x[0].intervalo_m if x else None for x in c] == [2.0, 0.5, None, 4.0]
    assert len(c[1][0].este) > len(c[0][0].este) > len(c[3][0].este) > 0


def test_un_proyecto_anterior_sigue_igual(entorno):  # noqa: F811
    ruta = proyecto(entorno, "", "")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["ortofoto"]["cuadricula"] = {"visible": True, "intervalo_m": 50}
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    assert [(h.plano.ortofoto.cuadricula, h.plano.ortofoto.intervalo_m)
            for h in leer_proyecto(ruta).hojas] == [(True, 50.0), (True, 50.0)]


@pytest.mark.parametrize("mala", [True, {"visible": 1}, {"intervalo_m": 0}, {"intervalo_m": -3},
                                  {"intervalo_m": "10"}, {"paso": 5}])
def test_cuadricula_de_la_hoja_mal_escrita(entorno, mala):  # noqa: F811
    p = leer_proyecto(proyecto(entorno, {"visible": True}, mala))
    assert p.hojas[0].problemas == [] and "cuadricula" in p.problemas[0]
    assert p.problemas[0].startswith("Hoja 2 de 2 («H2»)")


@pytest.mark.parametrize("intervalo", [0.001, 0.5, 7.3, 250000, 1e12])
def test_cualquier_intervalo_mayor_que_cero(entorno, intervalo):  # noqa: F811
    (h,) = leer_proyecto(proyecto(entorno, {"visible": True, "intervalo_m": intervalo})).hojas
    assert h.problemas == [] and h.plano.ortofoto.intervalo_m == intervalo


@pytest.mark.parametrize("intervalo", [5e-324, 1e-9, 1e-4, 0.01, 0.02, 0.5, 3, 1e12])
def test_un_intervalo_diminuto_no_arma_millones_de_lineas(intervalo):
    region = (100.0, 100.0, 360.0, 220.0)  # 13 × 6 m
    c = armar("a", region, region, MatrizCad(*MATRIZ_SINTETICA), 1000.0, intervalo)
    assert len(c.este) + len(c.norte) <= MAX_LINEAS
    if intervalo < 0.04:
        assert c.este == [] and "no se dibuja" in c.avisos[0]
    r = js_orto("""const g = O.cuadricula([100, 100, 360, 220], [10, 20, 23, 26], entrada.i, [], null,
      () => 10); return [g.este.length + g.norte.length, g.demasiadas || 0];""", {"i": intervalo})
    assert r[0] <= MAX_LINEAS and bool(r[1]) == (intervalo < 0.04)


def test_contar_es_lo_que_da_valores():
    for i in (0.5, 1, 3.7, 50, 1e6):
        assert contar(4900003.2, 4900129.7, i) == len(valores(4900003.2, 4900129.7, i))


# --- 13b: el editor -------------------------------------------------------------------------------

FOTO = {"archivo": "../fotos/o.tif", "bytes": 10, "modificado": None, "crs": None,
        "crs_dibujo": "EPSG:9377", "opacidad": 0.8}
IR_Y_VOLVER = """
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones,
    cuadricula: h.cuadricula, extra: {original: h.resultado.original, rotulo: h.resultado.rotulo,
    copiado: h.resultado.copiado}}));
  const antes = hojas.map((h) => [h.cuadricula.visible, h.cuadricula.intervalo_m]);
  for (const [i, c] of Object.entries(entrada.cambios || {})) {
    hojas[i].cuadricula = Object.assign({}, hojas[i].cuadricula, c);
  }
  return {errores: l.errores, antes, ortofoto: l.ortofoto,
    salida: P.objetoProyecto(hojas, entrada.datos, {ortofoto: entrada.quitar ? null : l.ortofoto})};"""


def ida(datos, proyecto_, cambios=None, quitar=False):
    return _p(IR_Y_VOLVER, {"proyecto": proyecto_, "datos": datos, "cambios": cambios,
                            "quitar": quitar})


def con_foto(datos, cuadricula=None, por_hoja=()):
    p = _proyecto(datos)
    p["ortofoto"] = dict(FOTO, **({"cuadricula": cuadricula} if cuadricula else {}))
    for i, c in dict(por_hoja).items():
        p["hojas"][i]["cuadricula"] = c
    return p


def test_cambiar_una_hoja_no_toca_las_otras(entorno_editor):  # noqa: F811
    datos = entorno_editor[1]
    p = con_foto(datos, {"visible": True, "intervalo_m": 50})
    r = ida(datos, p, {1: {"intervalo_m": 10}, 2: {"visible": False}})
    assert r["errores"] == [] and r["antes"] == [[True, 50]] * 3
    h = r["salida"]["hojas"]
    assert "cuadricula" not in h[0]
    assert h[1]["cuadricula"] == {"visible": True, "intervalo_m": 10}
    assert h[2]["cuadricula"] == {"visible": False, "intervalo_m": 50}
    assert r["salida"]["ortofoto"] == p["ortofoto"]  # la del proyecto no cambia
    otra = ida(datos, r["salida"], {0: {"intervalo_m": 0.5}})
    assert otra["antes"] == [[True, 50], [True, 10], [False, 50]]
    assert otra["salida"]["hojas"][1:] == h[1:]
    assert otra["salida"]["hojas"][0]["cuadricula"] == {"visible": True, "intervalo_m": 0.5}


@pytest.mark.parametrize("global_, por_hoja", [
    (None, {}), ({"visible": True}, {}), ({"visible": True, "intervalo_m": 50}, {}),
    ({"intervalo_m": 25, "visible": True},
     {0: {"visible": False}, 1: {"intervalo_m": 5, "visible": True}}),
    ({"visible": True}, {2: {"visible": True}}),
    (None, {0: {}, 1: {"visible": True, "intervalo_m": None}}),
])
def test_abrir_y_guardar_sin_tocar_da_lo_mismo(entorno_editor, global_, por_hoja):  # noqa: F811
    datos = entorno_editor[1]
    p = con_foto(datos, global_, por_hoja)
    original = copy.deepcopy(p)
    r = ida(datos, p)
    assert r["errores"] == []
    assert json.dumps(r["salida"]["ortofoto"]) == json.dumps(original["ortofoto"])
    assert [h.get("cuadricula", "") for h in r["salida"]["hojas"]] == [
        h.get("cuadricula", "") for h in original["hojas"]]


def test_un_plano_viejo_toma_su_cuadricula(entorno_editor):  # noqa: F811
    datos = entorno_editor[1]
    d = datos["detalles"][0]
    viejo = {"version": 5, "formato": datos["formato"], "ortofoto": dict(FOTO, cuadricula={
        "visible": True, "intervalo_m": 25}), "detalles": [
            {"id": "a", "manifiesto": d["manifiesto"], "posicion_mm": [30, 40], "ortofoto": True}]}
    r = ida(datos, viejo)
    assert r["antes"] == [[True, 25]] and "cuadricula" not in r["salida"]["hojas"][0]
    assert r["salida"]["ortofoto"]["cuadricula"] == {"visible": True, "intervalo_m": 25}


def test_sin_ortofoto_no_se_guarda_cuadricula(entorno_editor):  # noqa: F811
    datos = entorno_editor[1]
    r = ida(datos, con_foto(datos, None, {0: {"visible": True}}), quitar=True)
    assert "ortofoto" not in r["salida"]
    assert all("cuadricula" not in h for h in r["salida"]["hojas"])


# --- 13c: recordar la foto ------------------------------------------------------------------------

@pytest.fixture
def fotos(tmp_path):
    (tmp_path / "editor").mkdir()
    ruta = crear_geotiff(tmp_path / "data" / "o.tif")

    def editor(elegida=ruta):
        def elegir(_):
            assert elegida is not None, "no debía abrirse el cuadro"
            return elegida
        return OrtofotoEditor(tmp_path / "editor", elegir,
                              recordadas=tmp_path / "t" / "ortofotos.json")

    return tmp_path, ruta, editor


def del_plano(estado):
    return estado["archivo_plano"], estado["ficha"]["bytes"], estado["ficha"]["modificado"]


def test_se_elige_una_vez_y_despues_se_abre_sola(fotos):
    _, ruta, editor = fotos
    datos = del_plano(editor().elegir()["ortofoto"])
    nuevo = editor(None)  # otro servidor (el editor se volvió a abrir)
    r = nuevo.abrir(*datos)
    assert r["ortofoto"]["ficha"]["nombre"] == "o.tif" and nuevo.ruta == ruta.resolve()
    assert nuevo.abrir(datos[0], None, None)["ortofoto"]  # un plano sin tamaño ni fecha


def test_una_que_no_se_ha_elegido_no_se_abre_aunque_exista(fotos):
    """Lo que manda el editor solo se compara: nunca se abre ni se lee esa ruta."""
    base, ruta, editor = fotos
    e = editor(None)
    for archivo in ("../data/o.tif", str(ruta), "o.tif"):
        with pytest.raises(ErrorOrtofoto, match="todavía no la ha elegido") as err:
            e.abrir(archivo, None, None)
        assert err.value.estado_http == 404 and e.ficha is None
    editor().elegir()
    otra = crear_geotiff(base / "data" / "secreta.tif")
    with pytest.raises(ErrorOrtofoto, match="todavía no la ha elegido"):
        e.abrir(str(otra), None, None)


def test_si_cambio_o_se_movio_se_pide_otra_vez(fotos):
    _, ruta, editor = fotos
    archivo, bytes_, modificado = del_plano(editor().elegir()["ortofoto"])
    e = editor(None)
    with pytest.raises(ErrorOrtofoto, match="se movió o cambió"):
        e.abrir(archivo, bytes_ + 1, modificado)
    os.utime(ruta, (1000000000, 1000000000))
    with pytest.raises(ErrorOrtofoto, match="se movió o cambió"):
        e.abrir(archivo, bytes_, modificado)
    ruta.unlink()
    with pytest.raises(ErrorOrtofoto, match="se movió o cambió"):
        e.abrir(archivo, None, None)
    assert e.ficha is None


def test_dos_fotos_con_el_mismo_nombre_gana_la_de_la_ruta_del_plano(fotos):
    base, ruta, editor = fotos
    primera = del_plano(editor().elegir()["ortofoto"])
    otra = crear_geotiff(base / "otra" / "o.tif")
    editor(otra).elegir()
    e = editor(None)
    e.abrir(primera[0], None, None)
    assert e.ruta == ruta.resolve()
    e.abrir("../otra/o.tif", None, None)
    assert e.ruta == otra.resolve()


@pytest.mark.parametrize("malo", [(None, None, None), ("", None, None), ("a.tif", "10", None),
                                  ("a.tif", True, None), ("a.tif", None, 3),
                                  ("a" * 2000, None, None)])
def test_pedidos_mal_hechos(fotos, malo):
    with pytest.raises(ErrorOrtofoto) as e:
        fotos[2](None).abrir(*malo)
    assert e.value.estado_http == 400


def test_la_lista_aguanta_un_archivo_danado(tmp_path):
    archivo = tmp_path / "t" / "ortofotos.json"
    r = OrtofotosRecordadas(archivo)
    assert r.rutas() == []
    archivo.parent.mkdir()
    for texto in ("{", "[]", '{"ortofotos": 3}', '{"ortofotos": [1, "relativa.tif", null]}'):
        archivo.write_text(texto, encoding="utf-8")
        assert r.rutas() == []
    a, b = (tmp_path / "a.tif").resolve(), (tmp_path / "ñ b.tif").resolve()
    for x in (a, b, a):
        r.agregar(x)
    assert r.rutas() == [a, b]  # la última elegida primero, sin repetir
