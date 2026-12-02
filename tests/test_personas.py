"""Personas del rótulo (Fase 14): las carpetas de firmas, su matricula.txt y qué pasa con la
matrícula al cambiar el nombre. Nombres y matrículas inventados."""

import json
import urllib.request
from pathlib import Path

import pytest
from conftest import RUTA_A1, ZONA_A1
from test_editor_js import js

import componedor
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.configuracion import leer_config_editor
from componedor.matriculas import leer_matricula
from componedor.servidor import ServidorEditor

CARPETA_JS = Path(componedor.__file__).parent / "editor"
MAT = "05202-123456 ANT"


def persona(tmp_path, nombre, contenido=None, png=False):
    d = tmp_path / "firmas" / nombre
    d.mkdir(parents=True, exist_ok=True)
    if contenido is not None:
        (d / "matricula.txt").write_bytes(contenido if isinstance(contenido, bytes) else contenido.encode("utf-8"))
    if png:
        (d / "firma.png").write_bytes(b"x")
    return tmp_path / "firmas"


# --- matricula.txt --------------------------------------------------------------------------------

@pytest.mark.parametrize("contenido", [MAT, MAT + "\r\n", "﻿" + MAT, "\n  05202-123456   ANT \n\n"])
def test_leer_matricula(tmp_path, contenido):
    assert leer_matricula(persona(tmp_path, "Ana Pérez", contenido), "Ana Pérez") == (MAT, None)


def test_sin_archivo_no_es_un_problema(tmp_path):
    assert leer_matricula(persona(tmp_path, "Ana"), "Ana") == (None, None)


@pytest.mark.parametrize("contenido, texto", [
    ("", "vacío"), (" \n", "vacío"), ("A\nB", "una sola línea"), (MAT.encode("utf-16"), "UTF-8"),
    ("Núñez".encode("latin-1"), "UTF-8"), ("x" * 61, "matrícula"), ("x" * 5000, "una sola línea"), ("a\x00b", "matrícula"),
])
def test_matricula_que_no_se_usa(tmp_path, contenido, texto):
    m, problema = leer_matricula(persona(tmp_path, "Ana", contenido), "Ana")
    assert m is None and texto in problema


@pytest.mark.parametrize("nombre", ["..", "../Ana", "Ana/../Ana", "Ana\\x", "C:\\x", "", " Ana", "Ana.", None, 3, ["Ana"]])
def test_el_editor_no_manda_rutas(tmp_path, nombre):
    carpeta = persona(tmp_path, "Ana", MAT)
    (tmp_path / "matricula.txt").write_text("SECRETO", encoding="utf-8")
    assert leer_matricula(carpeta, nombre) == (None, "El nombre de la persona no es válido.")


def test_persona_que_no_existe(tmp_path):
    assert "No hay una carpeta" in leer_matricula(persona(tmp_path, "Ana"), "Beto")[1]
    assert "No hay una carpeta" in leer_matricula(tmp_path / "no", "Beto")[1]


# --- el servidor ----------------------------------------------------------------------------------

def app_con(tmp_path, firmas):
    (tmp_path / "editor").mkdir()
    return AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, None, firmas=firmas)


def test_aplicacion(tmp_path):
    persona(tmp_path, "Beto", png=True)
    app = app_con(tmp_path, persona(tmp_path, "Ana", MAT))
    assert app.personas() == {"personas": [{"nombre": "Ana", "firma": False}, {"nombre": "Beto", "firma": True}],
                              "avisos": []}
    assert app.matricula("Ana") == {"matricula": MAT, "problema": None}
    persona(tmp_path, "Ana", "OTRA 1")  # se lee al momento
    assert app.matricula("Ana")["matricula"] == "OTRA 1"
    persona(tmp_path, "Caro")
    assert [p["nombre"] for p in app.personas()["personas"]] == ["Ana", "Beto", "Caro"]


def test_sin_configurar(tmp_path):
    app = app_con(tmp_path, None)
    assert app.personas()["personas"] == [] and "editor.firmas" in app.personas()["avisos"][0]
    with pytest.raises(ErrorAplicacion):
        app.matricula("Ana")


def test_rutas_del_servidor_con_token(tmp_path):
    app = app_con(tmp_path, persona(tmp_path, "Ana", MAT))
    app.ruta_html.write_text("<html></html>", encoding="utf-8")
    s = ServidorEditor(app, 0)
    s.iniciar()
    try:
        base, _, resto = s.url.partition("/?")
        token = resto.split("=", 1)[1]

        def pedir(ruta, cuerpo=None, token_=token):
            datos = None if cuerpo is None else json.dumps(cuerpo).encode()
            p = urllib.request.Request(base + ruta, datos, {"X-Componedor-Token": token_, "Origin": base, "Content-Type": "application/json"})
            with urllib.request.urlopen(p) as r:
                return json.loads(r.read())
        assert pedir("/api/personas")["personas"] == [{"nombre": "Ana", "firma": False}]
        assert pedir("/api/personas/matricula", {"nombre": "Ana"})["matricula"] == MAT
        with pytest.raises(urllib.error.HTTPError):
            pedir("/api/personas", token_="otro")
    finally:
        s.detener()


def test_las_firmas_estan_fuera_de_git():
    raiz = RUTA_A1.parent.parent
    datos = json.loads((raiz / "componedor.json").read_text(encoding="utf-8"))
    assert datos["editor"]["firmas"] == "firmas" and "personas" not in datos
    assert "/firmas/*" in (raiz / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_la_clave_personas_ya_no_existe(tmp_path):
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "personas": "p.json",
                                "editor": {"paquetes": "p", "salida": "e"}}), encoding="utf-8")
    with pytest.raises(ValueError, match="personas"):
        leer_config_editor(ruta, verificar_rutas=False)


# --- el nombre y la matrícula ---------------------------------------------------------------------

def E(codigo, **entrada):
    return js("const E = require(entrada.modulo); " + codigo,
              {"modulo": str(CARPETA_JS / "editor_personas.js"), **entrada})


def cambio(antes, ahora, a_mano=False):
    return E("return E.alCambiarNombre(entrada.a, entrada.b, entrada.m);", a={"resto": "", **antes},
             b={"resto": "", "matricula": "", **ahora}, m=a_mano)


def test_buscar_y_filtrar():
    lista = [{"nombre": n, "firma": True} for n in ("Ana Pérez", "Beto Ruiz", "María de la Luz Q")]
    r = E("""return entrada.t.map((t) => E.filtrar(entrada.l, t).map((p) => p.nombre)).concat(
      [(E.buscar(entrada.l, " ana\\u200b  PEREZ ") || {}).nombre, E.buscar(entrada.l, "ana"), E.buscar(null, "ana")]);""",
          l=lista, t=["", "PEREZ", "mar maria", "zz", "e"])
    assert r == [["Ana Pérez", "Beto Ruiz", "María de la Luz Q"], ["Ana Pérez"], ["María de la Luz Q"], [],
                 ["Ana Pérez", "Beto Ruiz", "María de la Luz Q"], "Ana Pérez", None, None]
    assert E("return E.filtrar(null, '');") == []


def test_no_queda_la_matricula_de_otra_persona():
    r = cambio({"nombre": "Ana"}, {"nombre": "Beto", "matricula": MAT})
    assert (r["matricula"], r["quitada"]) == ("", MAT)
    assert cambio({"nombre": "Ana"}, {"nombre": "", "matricula": MAT})["matricula"] == ""


def test_se_conserva_si_fue_a_mano_o_no_habia_nombre():
    assert cambio({"nombre": "Ana"}, {"nombre": "Beto", "matricula": MAT}, True)["matricula"] == MAT
    r = cambio({"nombre": " "}, {"nombre": "Beto", "matricula": MAT})
    assert (r["matricula"], r["quitada"]) == (MAT, "")


def test_la_misma_persona_escrita_de_otra_forma():
    r = cambio({"nombre": "Ana Pérez", "resto": "(J)"}, {"nombre": "ANA PEREZ", "resto": "(J)", "matricula": MAT})
    assert r == {"resto": "(J)", "matricula": MAT, "quitada": ""}


def test_cuando_se_pone_la_leida():
    r = E("return entrada.c.map((x) => E.ponerLeida({nombre: x[0]}, x[1], x[2], x[3]));", c=[
        ["Ana", "Beto", "", False], ["Ana", "Beto", "A MANO", True], ["Ana", "ana", "A MANO", True],
        ["Ana", "Ana", "", True], ["Ana", "Ana", "VIEJA", False]])
    assert r == [True, True, False, True, True]


def test_el_segundo_renglon():
    antes = {"nombre": "Ana", "resto": "(DIRECTORA)"}
    assert cambio(antes, {"nombre": "Beto", "resto": "(DIRECTORA)"})["resto"] == ""
    assert cambio(antes, {"nombre": "Beto", "resto": "(JEFE)"})["resto"] == "(JEFE)"
    assert cambio({"nombre": "", "resto": "(JEFE)"}, {"nombre": "Beto", "resto": "(JEFE)"})["resto"] == "(JEFE)"
    r = E("""return [E.partir(["A", "B"]), E.partir("A\\nB"), E.partir(undefined), E.unir("A", "", "x"),
      E.unir("A", "B", "x"), E.unir("A", "B", ["x"]), E.unir("A", "", ["x"]), E.unir(" ", "", "x") === undefined];""")
    assert r == [{"nombre": "A", "resto": "B"}] * 2 + [{"nombre": "", "resto": ""}, "A", "A\nB",
                                                       ["A", "B"], ["A"], True]
