"""Deshacer y rehacer del editor (editor_deshacer.js), con Node: pasos como texto del plano, límite,
lo deshecho se pierde al cambiar otra cosa, cortar (un paquete reemplazado), la hoja que cambió y
las teclas."""

import json
from pathlib import Path

import pytest
from test_editor_js import js

import componedor

DESHACER_JS = Path(componedor.__path__[0]) / "editor" / "editor_deshacer.js"


def _d(codigo, entrada=None):
    return js(f"const D = require({json.dumps(str(DESHACER_JS))}); " + codigo, entrada)


def test_deshacer_y_rehacer_vuelven_a_cada_paso():
    r = _d("""const h = D.crear(); h.reiniciar("a"); h.anotar("b"); h.anotar("c");
      const pasos = [h.deshacer(), h.deshacer(), h.deshacer(), h.rehacer(), h.rehacer(), h.rehacer()];
      return {pasos, actual: h.actual()};""")
    assert r == {"pasos": ["b", "a", None, "b", "c", None], "actual": "c"}


def test_sin_cambio_no_hay_paso():
    r = _d("""const h = D.crear(); h.reiniciar("a");
      return [h.anotar("a"), h.anotar("b"), h.anotar("b"), h.pasosAtras()];""")
    assert r == [False, True, False, 1]


def test_cambiar_algo_despues_de_deshacer_borra_lo_que_se_iba_a_rehacer():
    r = _d("""const h = D.crear(); h.reiniciar("a"); h.anotar("b"); h.anotar("c");
      h.deshacer(); h.anotar("x");
      return {adelante: h.pasosAdelante(), rehacer: h.rehacer(), deshacer: [h.deshacer(), h.deshacer()]};""")
    assert r == {"adelante": 0, "rehacer": None, "deshacer": ["b", "a"]}


def test_limite_de_pasos():
    r = _d("""const h = D.crear({limite: 3}); h.reiniciar("0");
      for (let i = 1; i <= 10; i++) h.anotar(String(i));
      const v = []; let t; while ((t = h.deshacer()) !== null) v.push(t);
      return {v, defecto: D.LIMITE};""")
    assert r == {"v": ["9", "8", "7"], "defecto": 100}


def test_cortar_impide_deshacer_y_dice_por_que():
    r = _d("""const h = D.crear(); h.reiniciar("a"); h.anotar("b"); h.deshacer();
      h.anotar("c"); h.cortar("paquete reemplazado");
      const r = {deshacer: h.deshacer(), rehacer: h.rehacer(), motivo: h.motivoCorte(), actual: h.actual()};
      h.anotar("d"); r.despues = h.deshacer(); h.reiniciar("z"); r.motivoTrasAbrir = h.motivoCorte(); return r;""")
    assert r == {"deshacer": None, "rehacer": None, "motivo": "paquete reemplazado", "actual": "c",
                 "despues": "c", "motivoTrasAbrir": None}


def test_fijar_actual_no_crea_paso():
    r = _d("""const h = D.crear(); h.reiniciar("a"); h.anotar("b"); h.deshacer();
      h.fijarActual("a2");
      return {anotar: h.anotar("a2"), rehacer: h.rehacer(), deshacer: h.deshacer()};""")
    assert r == {"anotar": False, "rehacer": "b", "deshacer": "a2"}


def test_sin_reiniciar_el_primer_texto_es_el_de_partida():
    assert _d("""const h = D.crear(); return [h.anotar("a"), h.deshacer(), h.anotar("b"), h.deshacer()];""") == [
        False, None, True, "a"]


@pytest.mark.parametrize("antes, despues, hoja", [
    ({"hojas": [{"n": 1}, {"n": 2}]}, {"hojas": [{"n": 1}, {"n": 3}]}, 1),
    ({"hojas": [{"n": 1}, {"n": 2}]}, {"hojas": [{"n": 1}, {"n": 2}]}, None),
    ({"hojas": [{"n": 1}, {"n": 2}]}, {"hojas": [{"n": 1}]}, 0),  # se borró la 2.ª: queda la última
    ({"hojas": [{"n": 1}]}, {"hojas": [{"n": 1}, {"n": 2}]}, 1),  # hoja nueva
    ({"hojas": [{"n": 1}]}, {"hojas": [{"n": 9}]}, 0),
])
def test_hoja_cambiada(antes, despues, hoja):
    assert _d("return D.hojaCambiada(entrada[0], entrada[1]);", [json.dumps(antes), json.dumps(despues)]) == hoja


def test_hoja_cambiada_con_texto_invalido():
    assert _d('return D.hojaCambiada("{", "{}");') is None


@pytest.mark.parametrize("tecla, sentido", [
    ({"key": "z", "ctrlKey": True}, -1),
    ({"key": "Z", "ctrlKey": True}, -1),  # con Bloq Mayús
    ({"key": "Z", "ctrlKey": True, "shiftKey": True}, 1),
    ({"key": "y", "ctrlKey": True}, 1),
    ({"key": "z", "metaKey": True}, -1),
    ({"key": "z"}, 0),
    ({"key": "z", "ctrlKey": True, "altKey": True}, 0),  # AltGr en algunos teclados
    ({"key": "s", "ctrlKey": True}, 0),
])
def test_teclas(tecla, sentido):
    assert _d("return D.teclaDeshacer(entrada);", tecla) == sentido
