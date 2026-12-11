"""Qué campos del rótulo son del proyecto o de cada hoja: título partido, hoja nueva, duplicar y
copiar a todas (Fase 14). Nombres inventados."""

import json
from pathlib import Path

import pytest
from conftest import RUTA_A1, rotulo_a1
from test_editor_js import js

import componedor
from componedor.datos_rotulo_editor import definicion_editor
from componedor.formato import cargar_formato
from componedor.rotulo_formato import RotuloFormatoInvalido, leer_definicion_rotulo

CARPETA_JS = Path(componedor.__file__).parent / "editor"

# --- del proyecto y de cada hoja ------------------------------------------------------------------

DEF = definicion_editor(cargar_formato(RUTA_A1, usar_plantilla=False).rotulo)
ROTULO = {"titulo": "PLANTA GENERAL\nPROYECTO UNO\nMUNICIPIO", "no_plano": "X-106", "hoja": "1", "de": "9",
          "firmas": {"dibujo": {"nombre": "Ana", "matricula": "M", "firma": {"imagen": "Ana"}}},
          "revisiones": [{"ver": "A"}], "notas": {"adicionales": ["N"]}, "este": "1", "norte": "2",
          "convenciones": [{"simbolo": "corte", "texto": "CORTE"}], "localizacion_escala": "1:100",
          "localizacion_imagen": {"archivo": "a.jpg"}}


def A(codigo, **entrada):
    return js("const A = require(entrada.modulo); " + codigo,
              {"modulo": str(CARPETA_JS / "editor_ambito.js"), "def": DEF, **entrada})


def test_clasificacion_de_a1_erco():
    r = A("return A.ambito(entrada.def);")
    assert sorted(r["proyecto"]) == ["este", "firmas", "localizacion_escala", "localizacion_imagen",
                                     "norte", "notas", "revisiones"]
    assert sorted(r["hoja"]) == ["convenciones", "de", "hoja", "no_plano"] and r["titulo"] == "titulo"
    todos = set(DEF["campos"]) - {"escala", "rev"}  # calculados: nunca se copian
    assert set(r["proyecto"]) | set(r["hoja"]) | {"titulo"} == todos


@pytest.mark.parametrize("cambio_, texto", [
    ({"de_cada_hoja": ["no_existe"]}, "no es un campo del rótulo"), ({"de_cada_hoja": "hoja"}, "una lista"),
    ({"titulo_partido": "hoja"}, "varias líneas"), ({"titulo_partido": "firmas"}, "varias líneas"),
])
def test_clasificacion_mal_escrita(cambio_, texto):
    with pytest.raises(RotuloFormatoInvalido, match=texto):
        leer_definicion_rotulo(rotulo_a1(**cambio_), (672.4, 12.7, 828.3, 581.3), RUTA_A1.parent)


def test_partir_y_unir_el_titulo():
    r = A("""return entrada.t.map((v) => { const t = A.partirTitulo(v); return [t.titulo, t.proyecto,
      A.unirTitulo(t.titulo, t.proyecto, v)]; });""",
          t=["A\nB\nC", "A", ["A", "B"], None, "\nB\nC", "A\nB\n"])
    assert r == [["A", "B\nC", "A\nB\nC"], ["A", "", "A"], ["A", "B", ["A", "B"]], ["", "", None],
                 ["", "B\nC", "\nB\nC"], ["A", "B", "A\nB"]]
    assert A('return [A.unirTitulo("a\\nb", "P", "x"), A.unirTitulo("", "", "x") === undefined];') == [
        "a b\nP", True]


@pytest.mark.parametrize("titulo, otros, doble", [
    ("T\nPROY\nMUN", ["PROY\nMUN"], False), ("T1\nT2\nPROY", ["PROY\nMUN"], True),
    ("T1\nT2\nPROY\nMUN", ["PROY\nMUN"], True), ("T\nOTRO\nLUGAR", ["PROY\nMUN"], False),
    ("T1\nT2\nproy ", ["PROY"], True), ("T", ["PROY\nMUN"], False), (None, ["PROY"], False),
    ("T\nPROY\nMUN", ["T2\nPROY"], False), ("T\nPROY\nMUN", [], False),
])
def test_titulo_de_dos_renglones(titulo, otros, doble):
    assert A("return A.tituloDoble(entrada.t, entrada.o);", t=titulo, o=otros) is doble


def test_hoja_nueva_nace_con_lo_del_proyecto():
    r = A("return A.rotuloNueva(entrada.r, entrada.def, []);", r=ROTULO)
    esperado = {k: v for k, v in ROTULO.items() if k not in ("no_plano", "hoja", "de")}
    assert r["rotulo"] == {**esperado, "titulo": "\nPROYECTO UNO\nMUNICIPIO"}
    assert r["revisar"] == ["convenciones"]
    # De una hoja con el título en dos renglones, solo el proyecto.
    r = A("return A.rotuloNueva({titulo: 'T1\\nT2\\nPROY'}, entrada.def, ['PROY\\nMUN']).rotulo;")
    assert r == {"titulo": "\nPROY"}
    assert A("return A.rotuloNueva({titulo: 'T'}, entrada.def, []).rotulo;") == {}


def test_duplicar_no_repite_el_numero():
    r = A("return A.rotuloDuplicado(entrada.r, entrada.def);", r=ROTULO)
    assert r == {k: v for k, v in ROTULO.items() if k not in ("no_plano", "hoja", "de")}


COPIAR = """const d = A.diferencias(entrada.f, entrada.o, entrada.def);
  return {d, c: entrada.o.map((x) => Object.fromEntries(A.cambiosPara(entrada.f, x, entrada.def, d)
    .map(([k, v]) => [k, v === undefined ? "(se quita)" : v])))};"""


def test_copiar_a_todas_solo_lo_del_proyecto():
    otra = {"titulo": "PERFIL\nVIEJO", "no_plano": "X-107", "convenciones": [], "este": "9", "notas": {
        "adicionales": []}, "firmas": ROTULO["firmas"]}
    r = A(COPIAR, f=ROTULO, o=[{"nombre": "H2", "rotulo": otra}, {"nombre": "H3", "rotulo": {}}])
    h2, h3 = r["c"]
    assert h2["titulo"] == "PERFIL\nPROYECTO UNO\nMUNICIPIO"  # su título se queda
    assert h3["titulo"] == "\nPROYECTO UNO\nMUNICIPIO"
    assert "firmas" not in h2 and h3["firmas"] == ROTULO["firmas"]
    for h in (h2, h3):
        assert not {"no_plano", "hoja", "de", "convenciones", "escala", "rev"} & set(h)
    campos = {c["campo"]: c for c in r["d"]["campos"]}
    assert campos["este"] == {"campo": "este", "vacia": False, "cambian": ["H2", "H3"], "pierden": ["H2"]}
    assert campos["titulo"]["pierden"] == ["H2"] and campos["notas"]["pierden"] == []
    assert campos["firmas"]["cambian"] == ["H3"] and r["d"]["firmas"] == 1


def test_copiar_un_campo_vacio_lo_avisa_y_lo_vacia():
    r = A(COPIAR, f={"este": "1"}, o=[{"nombre": "H2", "rotulo": {"este": "1", "norte": "5"}}])
    assert r["d"]["campos"] == [{"campo": "norte", "vacia": True, "cambian": ["H2"], "pierden": ["H2"]}]
    assert r["c"] == [{"norte": "(se quita)"}] and r["d"]["firmas"] == 0


def test_copiar_deja_como_esta_un_titulo_de_dos_renglones():
    r = A(COPIAR, f=ROTULO, o=[{"nombre": "H2", "rotulo": {**ROTULO, "titulo": "T1\nT2\nPROYECTO UNO"}}])
    assert r["d"]["dobles"] == ["H2"] and r["c"] == [{}] and r["d"]["campos"] == []
    r = A(COPIAR, f={"titulo": "T1\nT2\nP"}, o=[{"nombre": "H2", "rotulo": {"titulo": "T\nP"}}])
    assert r["d"]["fuenteDoble"] is True and r["c"] == [{}]


def test_nada_que_copiar():
    igual = json.loads(json.dumps(ROTULO))
    igual["titulo"] = "OTRO TÍTULO\nPROYECTO UNO \nMUNICIPIO"  # un espacio de más no cuenta
    igual["firmas"]["aprobo"] = {"nombre": ""}
    assert A(COPIAR, f=ROTULO, o=[{"nombre": "H2", "rotulo": igual}])["d"]["campos"] == []


def test_formato_sin_clasificacion():
    r = A("""const d = Object.assign({}, entrada.def, {de_cada_hoja: null, titulo_partido: null}); return A.ambito(d);""")
    assert sorted(r["hoja"]) == ["convenciones", "de", "hoja", "no_plano", "titulo"] and r["titulo"] is None
