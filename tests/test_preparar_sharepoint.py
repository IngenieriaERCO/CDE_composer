"""Abrir un plano versión 12 en cualquier equipo (preparar_sharepoint.py, F5 R1b-3): una consulta `$batch`, la
caché, archivos cambiados, reemplazados (decisión C) y sin conexión. Graph falso local; datos inventados."""

import time

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import preparar_sharepoint as ps
from componedor.cache_sharepoint import CacheSharePoint
from componedor.graph_configuracion import ConfigGraph
from componedor.quickxor import quickxor_de_bytes
from componedor.sharepoint_editor import ErrorSharePoint, SharePointEditor

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
RUTA_PLANTA = "Proyecto Sintético/00_bloques/PLANTA_EJEMPLO.dxf"
RUTA_TABLA = "Proyecto Sintético/02_Tablas/cuadro.xlsx"


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


def _editor(tmp_path, token_fn=None):
    return SharePointEditor(CFG, {}, token_fn=token_fn or (lambda c, i: "token-sintetico"),
                            cache=CacheSharePoint(tmp_path / "cache"))


def _ref(falso, item, ruta, tipo="bloque", **extra):
    contenido = falso.items[item].contenido if item in falso.items else b""
    r = {"tipo": tipo, "archivo": "sp:" + ruta, "drive": DRIVE, "item": item,
         "quickxor": quickxor_de_bytes(contenido), "bytes": len(contenido)}
    return r | extra


def _con_tabla(falso):
    ids = proyecto_sintetico(falso)
    ids["cuadro"] = falso.agregar_archivo("i_cuadro", "cuadro.xlsx", ids["tablas"], b"PK\x03\x04 tabla sintetica")
    return ids


def _preparar(editor, refs):
    ident = editor.preparar(refs)["descarga"]
    fin = time.monotonic() + 10
    while (tarea := editor.descarga(ident))["estado"] == "en_curso":
        assert time.monotonic() < fin
        time.sleep(0.01)
    assert tarea["estado"] == "terminada", tarea
    assert tarea["hechos"] == tarea["total"] == len(refs)
    return tarea["resultado"]


def _lotes(falso):
    return sum(1 for metodo, ruta, _ in falso.pedidos if metodo == "POST" and ruta.endswith("$batch"))


def test_con_la_cache_vacia_baja_todo_con_una_sola_consulta(falso, tmp_path):
    ids = _con_tabla(falso)
    editor = _editor(tmp_path)
    r = _preparar(editor, [_ref(falso, ids["planta"], RUTA_PLANTA), _ref(falso, ids["cuadro"], RUTA_TABLA, "tabla")])
    assert r["sin_conexion"] is None
    assert [(a["estado"], a["en_cache"], a["bajado"]) for a in r["archivos"]] == [("igual", True, True)] * 2
    assert _lotes(falso) == 1  # las dos fichas en un solo $batch
    assert editor.cache.buscar_sp(RUTA_PLANTA, DRIVE, ids["planta"]).read_bytes() == falso.items["i_planta"].contenido
    # La segunda vez no se baja nada: ya está la misma versión.
    antes = dict(falso.descargas)
    r = _preparar(editor, [_ref(falso, ids["planta"], RUTA_PLANTA)])
    assert r["archivos"][0]["estado"] == "igual" and not r["archivos"][0]["bajado"]
    assert falso.descargas == antes


def test_mas_de_20_archivos_van_en_varios_lotes(falso, tmp_path):
    carpeta = proyecto_sintetico(falso)["bloques"]
    refs = [_ref(falso, falso.agregar_archivo(f"i_{n}", f"B{n}.dxf", carpeta, f"bloque {n}".encode()),
                 f"Proyecto Sintético/00_bloques/B{n}.dxf") for n in range(25)]
    r = _preparar(_editor(tmp_path), refs)
    assert [a["estado"] for a in r["archivos"]] == ["igual"] * 25 and _lotes(falso) == 2


def test_cambiado_con_la_version_del_plano_en_la_cache_no_la_pisa(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    editor = _editor(tmp_path)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA)
    _preparar(editor, [ref])
    falso.cambiar(ids["planta"], b"0\nSECTION\nplanta nueva")
    (a,) = _preparar(editor, [ref])["archivos"]
    assert a["estado"] == "cambiado" and a["version_en_cache"] == "plano" and not a["bajado"]
    assert "cambió en SharePoint" in a["mensaje"]
    assert a["actual"]["quickxor"] == quickxor_de_bytes(b"0\nSECTION\nplanta nueva") != ref["quickxor"]
    assert editor.cache.en_cache(DRIVE, ids["planta"]).read_bytes().startswith(b"0\nSECTION\nplanta planta")


def test_cambiado_sin_copia_en_este_equipo_baja_la_actual(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA)
    falso.cambiar(ids["planta"], b"0\nSECTION\nplanta nueva")
    editor = _editor(tmp_path)
    (a,) = _preparar(editor, [ref])["archivos"]
    assert a["estado"] == "cambiado" and a["version_en_cache"] == "actual" and a["bajado"]
    assert "quedó la versión actual" in a["mensaje"]
    assert editor.cache.en_cache(DRIVE, ids["planta"]).read_bytes() == b"0\nSECTION\nplanta nueva"


def test_sin_quickxor_de_graph_compara_tamano_y_fecha(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    falso.items[ids["planta"]].quickxor = None
    editor = _editor(tmp_path)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA, modificado="2026-12-01T08:00:00Z")
    assert _preparar(editor, [ref])["archivos"][0]["estado"] == "igual"
    falso.cambiar(ids["planta"], falso.items[ids["planta"]].contenido)  # mismo tamaño, otra fecha
    (a,) = _preparar(editor, [ref])["archivos"]
    assert a["estado"] == "cambiado" and "otro tamaño o fecha" in a["mensaje"]


def test_reemplazado_en_la_misma_ruta_no_se_baja_ni_se_usa(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA)
    falso.resubir(ids["planta"], "i_planta_nueva", b"0\nSECTION\nsubida de nuevo")
    editor = _editor(tmp_path)
    (a,) = _preparar(editor, [ref])["archivos"]
    assert a["estado"] == "reemplazado" and "misma ruta" in a["mensaje"]
    assert a["actual"]["item"] == "i_planta_nueva" and a["actual"]["archivo"] == "sp:" + RUTA_PLANTA
    assert "i_planta_nueva" not in falso.descargas and not a["en_cache"]
    # Si el usuario acepta, el editor pide el nuevo: entonces sí se baja.
    (b,) = _preparar(editor, [{**ref, "item": "i_planta_nueva", "quickxor": a["actual"]["quickxor"]}])["archivos"]
    assert b["estado"] == "igual" and b["bajado"]


def test_borrado_sin_reemplazo_dice_que_ya_no_existe(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    editor = _editor(tmp_path)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA)
    _preparar(editor, [ref])
    falso.quitar(ids["planta"])
    (a,) = _preparar(editor, [ref])["archivos"]
    assert a["estado"] == "no_existe" and "ya no existe" in a["mensaje"] and "copia de este equipo" in a["mensaje"]


def test_movido_en_sharepoint_trae_su_ruta_nueva(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    ref = _ref(falso, ids["planta"], "Proyecto Sintético/viejo/PLANTA_EJEMPLO.dxf")
    (a,) = _preparar(_editor(tmp_path), [ref])["archivos"]
    assert a["estado"] == "igual" and a["actual"]["archivo"] == "sp:" + RUTA_PLANTA


def test_sin_sesion_usa_la_cache_y_dice_cual_falta(falso, tmp_path):
    ids = _con_tabla(falso)
    con = _editor(tmp_path)
    _preparar(con, [_ref(falso, ids["planta"], RUTA_PLANTA)])

    class SesionRequerida(Exception):  # como la de graph_autenticacion: no hay sesión guardada
        pass

    def sin_sesion(c, i):
        raise SesionRequerida("Hay que iniciar sesión.")

    sin = SharePointEditor(CFG, {}, token_fn=sin_sesion, cache=con.cache)
    r = _preparar(sin, [_ref(falso, ids["planta"], RUTA_PLANTA), _ref(falso, ids["cuadro"], RUTA_TABLA, "tabla")])
    planta, tabla = r["archivos"]
    assert "sesión" in r["sin_conexion"]
    assert planta["estado"] == "sin_verificar" and planta["en_cache"] and "copia de este equipo" in planta["mensaje"]
    assert tabla["estado"] == "falta" and not tabla["en_cache"]
    assert tabla["mensaje"].startswith("«cuadro.xlsx» no está en este equipo: conéctese a SharePoint una vez")


def test_sin_conexion_con_graph_usa_la_cache(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    editor = _editor(tmp_path)
    ref = _ref(falso, ids["planta"], RUTA_PLANTA)
    _preparar(editor, [ref])
    falso.detener()  # Graph deja de responder: sin conexión
    r = _preparar(editor, [ref, _ref(falso, ids["corte"], "Proyecto Sintético/00_bloques/sub/CORTE_A.dxf")])
    assert r["sin_conexion"] == "sin conexión con Microsoft Graph"
    assert [a["estado"] for a in r["archivos"]] == ["sin_verificar", "falta"]
    assert r["archivos"][0]["version_en_cache"] == "plano"
    otra = _preparar(editor, [ref | {"quickxor": "OTRO"}])["archivos"][0]  # la copia no es la que guardó el plano
    assert (otra["estado"], otra["version_en_cache"]) == ("sin_verificar", "actual")


@pytest.mark.parametrize("malo, dice", [
    ("x", "lista de archivos"),
    ([{"tipo": "ortofoto", "archivo": "sp:a.tif", "drive": DRIVE, "item": "i"}], "bloque, tabla o imagen"),
    ([{"tipo": "bloque", "archivo": "C:/x/a.dxf", "drive": DRIVE, "item": "i"}], "«sp:<ruta"),
    ([{"tipo": "bloque", "archivo": "sp:../a.dxf", "drive": DRIVE, "item": "i"}], "«sp:<ruta"),
    ([{"tipo": "bloque", "archivo": "sp:a.dxf", "drive": DRIVE, "item": "../i"}], "no válido"),
    ([{"tipo": "bloque", "archivo": "sp:a.dxf", "drive": DRIVE, "item": "i"}] * 501, "más de 500"),
])
def test_referencias_que_no_valen_son_400(tmp_path, malo, dice):
    with pytest.raises(ErrorSharePoint) as e:
        _editor(tmp_path).preparar(malo)
    assert e.value.estado_http == 400 and dice in e.value.mensaje


def test_dxf_cambio_reusa_las_fichas_de_preparar(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    editor = _editor(tmp_path)
    _preparar(editor, [_ref(falso, ids["planta"], RUTA_PLANTA)])
    lotes = _lotes(falso)
    r = editor.fichas_para_revisar([(DRIVE, ids["planta"]), (DRIVE, ids["corte"])])
    assert r[(DRIVE, ids["planta"])].item == ids["planta"] and r[(DRIVE, ids["corte"])].item == ids["corte"]
    assert _lotes(falso) == lotes + 1  # solo la que no estaba en memoria
    editor.fichas_para_revisar([(DRIVE, ids["planta"]), (DRIVE, ids["corte"])])
    assert _lotes(falso) == lotes + 1


def test_las_fichas_en_memoria_vencen():
    reloj = [0.0]
    m = ps.FichasRecientes(10, lambda: reloj[0])
    f = ps.Ficha(DRIVE, "i", "a.dxf", 1, None, None, None, None)
    m.guardar(f)
    assert m.obtener(DRIVE, "i") is f
    reloj[0] = 11
    assert m.obtener(DRIVE, "i") is None


@pytest.mark.parametrize("plano, graph, esperado", [
    (("q1", 5, "f1"), ("q1", 9, "f9"), False),  # con quickXor de los dos lados, solo él cuenta
    (("q1", 5, "f1"), ("q2", 5, "f1"), True),
    ((None, 5, "f1"), (None, 5, "f1"), False),
    ((None, 5, "f1"), ("q2", 6, "f1"), True),
    ((None, 5, "f1"), (None, 5, "f2"), True),
    ((None, None, None), ("q2", 6, "f1"), None),
])
def test_cambio(plano, graph, esperado):
    f = ps.Ficha(DRIVE, "i", "a.dxf", graph[1], None, None, graph[2], graph[0])
    assert ps.cambio(*plano, f)[0] is esperado
