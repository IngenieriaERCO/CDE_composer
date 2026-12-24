"""Una sola pila de detalles y tablas (pila_hoja.py, plano versión 14): leer «orden», y que el PDF salga en ese orden
con su comprobación. Datos inventados."""

import json

import pymupdf
import pytest
from conftest import (
    ARIAL,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
    rotulo_a1,
)
from test_tablas import cuadro, libro, requiere_narrow

from componedor import componer
from componedor.componer import PlanoNoComponible, componer_plano
from componedor.copias_plano import guardar_copia
from componedor.pila_hoja import apilar, leer_orden
from componedor.plano_proyecto import es_proyecto, leer_proyecto
from componedor.unidades import mm_a_pt

D, T = "detalle", "tabla"
DETALLES = [{"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [100, 200]},
            {"id": "b", "manifiesto": "input/b.manifest.json", "posicion_mm": [150, 230]}]
TABLAS = [{"id": "T1", "archivo": "tabla.xlsx", "centro_mm": [160, 240], "ancho_mm": 60},
          {"id": "a", "archivo": "tabla.xlsx", "centro_mm": [190, 260], "ancho_mm": 60}]  # el mismo id que un detalle


def _orden(*claves):
    return [{"tipo": t, "id": i} for t, i in claves]


def _leer(orden, detalles=("a", "b"), tablas=("T1", "a")):
    problemas = []
    return leer_orden(orden, list(detalles), list(tablas), problemas), problemas


# --- leer y apilar --------------------------------------------------------------------------------

def test_leer_orden_con_un_detalle_y_una_tabla_del_mismo_id():
    claves = [(T, "a"), (D, "b"), (T, "T1"), (D, "a")]
    assert _leer(_orden(*claves)) == (tuple(claves), [])


@pytest.mark.parametrize("orden, texto", [
    ("a", "se esperaba la lista"),
    ([{"tipo": "rosa", "id": "a"}], "orden[0]: se esperaba"),
    ([{"id": "a"}], "orden[0]: se esperaba"),
    ([{"tipo": D, "id": "a", "z": 1}], "orden[0]: se esperaba"),
    (_orden((T, "b")), "la hoja no tiene tabla 'b'"),
    (_orden((D, "a"), (D, "a")), "detalle 'a' va dos veces"),
    (_orden((D, "a"), (D, "b"), (T, "a")), "falta tabla 'T1'"),
])
def test_leer_orden_que_no_vale(orden, texto):
    leido, problemas = _leer(orden)
    assert leido == () and any(texto in p for p in problemas), problemas


def test_apilar():
    assert apilar((), ["a", "b"], ["T1"]) == [(D, 0), (D, 1), (T, 0)]  # sin orden: las tablas encima
    assert apilar(((T, "T1"), (D, "b"), (D, "a")), ["a", "b"], ["T1"]) == [(T, 0), (D, 1), (D, 0)]
    # Lo que ya no está se ignora (la captura de un símbolo quita lo pendiente) y lo que no nombra va encima.
    assert apilar(((T, "T1"), (D, "Zona"), (D, "a")), ["a", "b"], ["T1"]) == [(T, 0), (D, 0), (D, 1)]


# --- el plano -------------------------------------------------------------------------------------

@pytest.fixture
def obra(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"),
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a")  # con el fondo blanco de los paquetes viejos: tapa lo de abajo
    crear_paquete_real(tmp_path / "input", "b", sin_fondo=True)
    libro(tmp_path / "tabla.xlsx", cuadro)
    return tmp_path


def _proyecto(obra, orden=None, version=14, detalles=DETALLES, tablas=TABLAS, **hoja):
    h = {"nombre": "Hoja 1", "detalles": detalles, "tablas": tablas, "rotulo": {"titulo": "PLANTA"}, **hoja}
    if orden is not None:
        h["orden"] = orden
    ruta = obra / "obra.json"
    ruta.write_text(json.dumps({"version": version, "formato": "formato.json", "hojas": [h]}), encoding="utf-8")
    return ruta


def _hoja(ruta):
    return leer_proyecto(ruta).hojas[0]


def test_la_version_14_con_y_sin_orden(obra):
    assert es_proyecto(_proyecto(obra)) and _hoja(_proyecto(obra)).plano.orden == ()
    claves = [(T, "a"), (D, "b"), (T, "T1"), (D, "a")]
    assert _hoja(_proyecto(obra, _orden(*claves))).plano.orden == tuple(claves)
    for version in (9, 13):
        mala = _hoja(_proyecto(obra, _orden(*claves), version))
        assert mala.plano is None and "solo existe en la versión 14" in mala.problemas[0]
    incompleta = _hoja(_proyecto(obra, _orden((T, "a"))))
    assert incompleta.plano is None and any("falta detalle 'b'" in p for p in incompleta.problemas)


def test_el_orden_nombra_las_zonas_sin_exportar(obra):
    ruta = _proyecto(obra, _orden((T, "T1"), (D, "Zona_A")), detalles=[], tablas=TABLAS[:1], zonas=[
        {"dxf": "d1", "nombre": "Zona_A", "zona": [0, 0, 4, 2], "capas": None, "excluir": None, "escala": "1:20",
         "centro_mm": [300, 200], "tamano_m": [4, 2]}])
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["dxf"] = [{"id": "d1", "archivo": "bloques/A.dxf", "sha256": "a" * 64, "margen_mm": 5}]
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    hoja = _hoja(ruta)
    assert hoja.problemas == [] and hoja.plano.orden == ((T, "T1"), (D, "Zona_A"))


def test_la_copia_del_original_al_pasar_a_la_14(tmp_path):
    r = guardar_copia("Obra.json", '{"version": 9}', tmp_path, version=14)
    assert r["archivo"].startswith("Obra.antes_v14.")
    assert (tmp_path / r["archivo"]).read_text(encoding="utf-8") == '{"version": 9}'


# --- el PDF ---------------------------------------------------------------------------------------

def _componer(obra, *args, **kw):
    r = componer_plano(_hoja(_proyecto(obra, *args, **kw)).plano, obra / "salida.pdf", sobrescribir=True)
    return r


def _imagen(obra, rect):
    """Los píxeles de un rectángulo de la hoja (mm, Y arriba)."""
    x0, y0, x1, y1 = rect
    with pymupdf.open(obra / "salida.pdf") as doc:
        clip = pymupdf.Rect(mm_a_pt(x0), mm_a_pt(594 - y1), mm_a_pt(x1), mm_a_pt(594 - y0))
        return doc[0].get_pixmap(dpi=100, clip=clip).samples


@requiere_narrow
def test_el_pdf_sale_en_el_orden_de_la_pila(obra):
    a, t = DETALLES[:1], TABLAS[:1]
    r = _componer(obra, detalles=a, tablas=t)
    caja, visto = r.tablas[0][1], r.detalles[0].ocupado
    dentro = tuple(f(x, y) + s for f, s, x, y in zip((max, max, min, min), (1, 1, -1, -1), caja, visto))  # donde se cruzan
    assert dentro[2] - dentro[0] > 10 and dentro[3] - dentro[1] > 5
    encima = _imagen(obra, dentro)
    _componer(obra, detalles=[], tablas=t)
    assert encima == _imagen(obra, dentro)  # la tabla encima (como siempre): se ve entera
    _componer(obra, _orden((T, "T1"), (D, "a")), detalles=a, tablas=t)
    debajo = _imagen(obra, dentro)
    _componer(obra, detalles=a, tablas=[])
    assert debajo == _imagen(obra, dentro) != encima  # el detalle tiene fondo blanco: la tapa


@requiere_narrow
@pytest.mark.parametrize("claves", [
    [(T, "T1"), (T, "a"), (D, "a"), (D, "b")],
    [(D, "b"), (T, "a"), (D, "a"), (T, "T1")],
    [(T, "a"), (D, "a"), (T, "T1"), (D, "b")],
])
def test_la_comprobacion_reconoce_cada_elemento_en_cualquier_orden(obra, claves):
    """Con una rosa y los títulos encima: cada grupo de trazos se mide contra su detalle o su tabla."""
    detalles = [dict(d, titulo={"texto": d["id"].upper()}) for d in DETALLES]
    r = _componer(obra, _orden(*claves), detalles=detalles)
    assert [d.id for d in r.detalles] == ["a", "b"] and [i for i, *_ in r.tablas] == ["T1", "a"]


@requiere_narrow
def test_la_comprobacion_no_acepta_otro_orden(obra, monkeypatch):
    """Si se midiera en un orden distinto del dibujado, el PDF no se entrega."""
    de_verdad = componer._verificar
    monkeypatch.setattr(componer, "_verificar", lambda *a: de_verdad(*a[:-1], a[-1][::-1]))
    with pytest.raises(PlanoNoComponible, match="verificación del PDF compuesto falló"):
        _componer(obra, _orden((T, "T1"), (D, "a")), detalles=DETALLES[:1], tablas=TABLAS[:1])
    assert not (obra / "salida.pdf").exists()
