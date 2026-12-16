"""Cliente de Graph de solo lectura (graph_lectura.py) contra un Graph falso local (sin red)."""

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import graph_cliente as g
from componedor import graph_lectura as gl
from componedor.quickxor import quickxor_de_bytes

TOKEN = "token-sintetico"


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


def test_ficha_trae_tamano_etiquetas_y_quickxor(falso):
    ids = proyecto_sintetico(falso)
    f = gl.ficha(TOKEN, DRIVE, ids["planta"])
    contenido = falso.items[ids["planta"]].contenido
    assert (f.nombre, f.bytes, f.quickxor) == ("PLANTA_EJEMPLO.dxf", len(contenido), quickxor_de_bytes(contenido))
    assert f.ctag and f.etag and f.modificado and not f.es_carpeta


def test_listar_baja_por_subcarpetas_y_sigue_las_paginas(falso):
    ids = proyecto_sintetico(falso)
    archivos = gl.listar(TOKEN, DRIVE, ids["bloques"], extensiones=(".dxf",))
    assert [a.ruta for a in archivos] == ["otra/PLANTA_EJEMPLO.dxf", "PLANTA_EJEMPLO.dxf", "sub/CORTE_A.dxf"]
    assert any("skiptoken" in p for _, p, _ in falso.pedidos)  # siguió las páginas (2 por página)


def test_listar_respeta_la_profundidad(falso):
    ids = proyecto_sintetico(falso)
    assert [a.ruta for a in gl.listar(TOKEN, DRIVE, ids["bloques"], profundidad=0)] == ["PLANTA_EJEMPLO.dxf"]


def test_fichas_de_a_lotes_y_una_que_no_existe_no_tumba_a_las_otras(falso, monkeypatch):
    ids = proyecto_sintetico(falso)
    monkeypatch.setattr(gl, "POR_LOTE", 2)
    r = gl.fichas(TOKEN, DRIVE, [ids["planta"], ids["corte"], "noExiste", ids["tabla"]])
    assert r[ids["planta"]].nombre == "PLANTA_EJEMPLO.dxf" and r[ids["tabla"]].nombre == "cantidades.xlsx"
    assert isinstance(r["noExiste"], g.ErrorGraph) and r["noExiste"].codigo == 404
    assert sum(1 for m, p, _ in falso.pedidos if p.endswith("$batch")) == 2


def test_fichas_reintenta_los_429_del_lote(falso):
    ids = proyecto_sintetico(falso)
    falso.fallos[ids["corte"]] = [429, 503]
    r = gl.fichas(TOKEN, DRIVE, [ids["planta"], ids["corte"]])
    assert r[ids["corte"]].nombre == "CORTE_A.dxf"


def test_un_pedido_reintenta_429_y_503(falso):
    ids = proyecto_sintetico(falso)
    falso.fallos[ids["planta"]] = [429, 503]
    assert gl.ficha(TOKEN, DRIVE, ids["planta"]).nombre == "PLANTA_EJEMPLO.dxf"


def test_demasiados_429_es_error(falso):
    ids = proyecto_sintetico(falso)
    falso.fallos[ids["planta"]] = [429] * 10
    with pytest.raises(g.ErrorGraph) as e:
        gl.ficha(TOKEN, DRIVE, ids["planta"])
    assert e.value.codigo == 429


def test_sin_token_dice_que_vuelva_a_entrar(falso):
    ids = proyecto_sintetico(falso)
    with pytest.raises(g.ErrorGraph, match="vuelva a entrar") as e:
        gl.ficha("", DRIVE, ids["planta"])
    assert e.value.codigo == 401


def test_no_existe(falso):
    with pytest.raises(g.ErrorGraph, match="No existe") as e:
        gl.ficha(TOKEN, DRIVE, "otroId")
    assert e.value.codigo == 404


def test_url_de_descarga(falso):
    ids = proyecto_sintetico(falso)
    assert gl.url_descarga(TOKEN, DRIVE, ids["planta"]).endswith("/descarga/i_planta")


def test_sin_red(monkeypatch):
    monkeypatch.setattr(g, "GRAPH", "http://127.0.0.1:9/v1.0")  # puerto cerrado
    monkeypatch.setattr(gl, "_segura", lambda u: True)
    with pytest.raises(g.ErrorGraph, match="No se pudo conectar"):
        gl.ficha(TOKEN, DRIVE, "i1")


def test_en_produccion_solo_https(monkeypatch):
    """Sin `habilitar`, una dirección http se rechaza antes de conectarse."""
    assert not gl._segura("http://graph.microsoft.com/v1.0") and gl._segura("https://graph.microsoft.com/v1.0")
    monkeypatch.setattr(g, "GRAPH", "http://127.0.0.1:9/v1.0")
    with pytest.raises(g.ErrorGraph, match="no segura"):
        gl.ficha(TOKEN, DRIVE, "i1")


def test_ids_raros_se_rechazan_sin_pedir_nada(falso):
    with pytest.raises(g.ErrorGraph):
        gl.ficha(TOKEN, DRIVE, "../otro")
    assert falso.pedidos == []


def test_url_de_descarga_no_usa_select_y_avisa_si_no_es_archivo(falso):
    ids = proyecto_sintetico(falso)
    gl.url_descarga(TOKEN, DRIVE, ids["planta"])
    assert "$select" not in falso.pedidos[-1][1]
    with pytest.raises(g.ErrorGraph, match="es una carpeta"):
        gl.url_descarga(TOKEN, DRIVE, ids["bloques"])
    falso.agregar_atajo("i_atajo", "acceso directo", ids["bloques"])
    with pytest.raises(g.ErrorGraph, match="no es un archivo"):
        gl.url_descarga(TOKEN, DRIVE, "i_atajo")


def test_listar_salta_lo_que_no_es_archivo(falso):
    ids = proyecto_sintetico(falso)
    falso.agregar_atajo("i_atajo", "acceso directo", ids["bloques"])
    assert "acceso directo" not in [f.nombre for f in gl.listar(TOKEN, DRIVE, ids["bloques"])]
