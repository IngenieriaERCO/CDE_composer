"""Lo bajado de SharePoint en la carpeta LOCAL del equipo (sharepoint_local.py): nada se escribe en la
carpeta de bloques, en la de tablas ni en el proyecto; el plano guarda solo el nombre; al reabrir se
busca por nombre + SHA-256; los planos viejos con rutas a `bloques/sharepoint/` abren igual. Datos
sintéticos."""

import importlib.util
import json
import time

import pytest
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato
from test_editor_bloque_archivo_js import js
from test_editor_revisar_dxf_js import logica
from test_revisar_dxf import escribir, paquete, sha
from test_sharepoint_editor import Red, _arbol, _editor

from componedor import revisar_dxf as rd
from componedor import sharepoint_local
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.bloque_archivo import BibliotecaBloques
from componedor.configuracion import leer_config_tablas
from componedor.editor_html import datos_incrustados, generar_editor
from componedor.plano_dxf import BloquePendiente, leer_lista_dxf, texto_pendientes
from componedor.plano_tablas import leer_tablas
from componedor.tablas_editor import TablasEditor
from componedor.tablas_hoja import ruta_tabla

LOCAL_B = lambda: sharepoint_local.carpeta_local("bloque")  # la de la prueba (conftest)
LOCAL_T = lambda: sharepoint_local.carpeta_local("tabla")


def _terminar(editor, ident):
    fin = time.monotonic() + 10
    while (tarea := editor.descarga(ident))["estado"] == "en_curso":
        assert time.monotonic() < fin
        time.sleep(0.01)
    return tarea


# --- sharepoint_local -----------------------------------------------------------------------------

def test_la_carpeta_base_sale_de_localappdata_sin_rutas_escritas(monkeypatch, tmp_path):
    # Una copia sin el cambio de conftest (que la manda a una carpeta de prueba).
    spec = importlib.util.find_spec("componedor.sharepoint_local")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData"))
    assert modulo.carpeta_local("bloque") == tmp_path / "AppData" / "Componedor" / "sharepoint" / "bloques"
    assert modulo.carpeta_local("tabla") == tmp_path / "AppData" / "Componedor" / "sharepoint" / "tablas"


@pytest.mark.parametrize(("archivo", "solo"), [("P.dxf", True), ("P (2).dxf", True), ("../bloques/P.dxf", False),
                                               ("sub\\P.dxf", False), ("C:P.dxf", False), ("", False), (None, False)])
def test_solo_nombre(archivo, solo):
    assert sharepoint_local.solo_nombre(archivo) is solo


def test_para_plano_solo_el_nombre_de_lo_local(tmp_path):
    editor = tmp_path / "editor"
    escribir(LOCAL_B() / "P.dxf", b"x")
    assert sharepoint_local.para_plano(LOCAL_B() / "P.dxf", editor, "bloque") == "P.dxf"
    assert sharepoint_local.para_plano(tmp_path / "bloques" / "VIA" / "P.dxf", editor, "bloque") == "../bloques/VIA/P.dxf"
    # Lo local de OTRO tipo no se acorta (cada tipo con su carpeta).
    assert sharepoint_local.para_plano(LOCAL_B() / "P.dxf", editor, "tabla") != "P.dxf"


def test_buscar_por_huella_en_orden_y_si_cambio_empieza_por_la_local(tmp_path):
    a = escribir(tmp_path / "bloques" / "A" / "P.dxf", b"uno")
    b = escribir(tmp_path / "bloques" / "B" / "P.dxf", b"dos")
    local = escribir(LOCAL_B() / "P.dxf", b"tres")
    carpetas = [tmp_path / "bloques", LOCAL_B()]
    assert sharepoint_local.buscar("p.DXF", carpetas, sha(b"dos")) == b
    assert sharepoint_local.buscar("P.dxf", carpetas, sha(b"tres")) == local
    assert sharepoint_local.buscar("P.dxf", carpetas, sha(b"otro")) == local  # cambió: la local
    assert sharepoint_local.buscar("P.dxf", [tmp_path / "bloques"], None) == a
    assert sharepoint_local.buscar("Q.dxf", carpetas, sha(b"uno")) is None


def test_coincidencias_mismo_nombre_y_tamano_sin_la_subcarpeta_vieja(tmp_path):
    escribir(tmp_path / "bloques" / "sharepoint" / "P.dxf", b"12345")
    escribir(tmp_path / "bloques" / "x" / "P.dxf", b"123")
    igual = escribir(tmp_path / "bloques" / "y" / "p.dxf", b"abcde")
    assert sharepoint_local.coincidencias(tmp_path / "bloques", "P.dxf", 5) == [igual]
    assert sharepoint_local.coincidencias(tmp_path / "bloques", "P.dxf", None) == []
    assert sharepoint_local.coincidencias(None, "P.dxf", 5) == []


def test_el_aviso_de_no_esta_en_este_equipo():
    assert sharepoint_local.no_esta("P.dxf") == ("«P.dxf» no está en este equipo: ábralo de nuevo desde "
                                                 "SharePoint («Abrir ▸ SharePoint»).")
    assert "ábrala de nuevo" in sharepoint_local.no_esta("T.xlsx", "ábrala")
    assert sharepoint_local.no_esta("P.dxf", punto=False).endswith("SharePoint»)")


# --- nada se escribe en las carpetas sincronizadas ni en el proyecto --------------------------------

def test_traer_bloque_y_tabla_no_escribe_en_bloques_tablas_ni_en_el_proyecto(monkeypatch, tmp_path):
    proyecto = tmp_path / "proyecto"
    escribir(proyecto / "editor" / "plano.json", b"{}")
    escribir(proyecto / "bloques" / "VIA" / "otro.dxf", b"otro")
    escribir(proyecto / "bloques" / "sharepoint" / "viejo.dxf", b"de antes")  # la vieja: intacta
    escribir(proyecto / "tablas" / "000_INDICE.xlsx", b"indice")
    Red(monkeypatch, {"i1": ("P.dxf", b"dibujo"), "i2": ("T.xlsx", b"excel")})
    antes = _arbol(proyecto)
    e = _editor(bloque=proyecto / "bloques", tabla=proyecto / "tablas")
    for item, tipo in (("i1", "bloque"), ("i2", "tabla")):
        fin = _terminar(e, e.traer("drv1", item, tipo, lambda ruta: {"ruta": ruta})["descarga"])
        assert fin["estado"] == "terminada" and fin["reutilizado"] is False
    assert _arbol(proyecto) == antes
    # Desde F5, R1b, van a la caché de este equipo (por su id), no a la carpeta local de antes.
    assert e.cache.en_cache("drv1", "i1").read_bytes() == b"dibujo"
    assert e.cache.en_cache("drv1", "i2").read_bytes() == b"excel"
    assert not LOCAL_B().exists() and not LOCAL_T().exists()


# --- bloques: la biblioteca y el plano --------------------------------------------------------------

def test_biblioteca_con_la_carpeta_local(tmp_path):
    bib = BibliotecaBloques(tmp_path / "bloques", extras=((LOCAL_B(), "sharepoint"),))
    viejo = escribir(tmp_path / "bloques" / "sharepoint" / "P.dxf", b"igual")
    local = escribir(LOCAL_B() / "P.dxf", b"igual")
    solo_local = escribir(LOCAL_B() / "Q.dxf", b"solo aqui")
    assert bib.validar(local) == local.resolve()
    assert bib.nombre_carpeta(local) == bib.nombre_carpeta(viejo) == "sharepoint__P"
    assert bib.buscar(sha(b"igual")) == viejo.resolve()  # primero la carpeta de bloques
    assert bib.buscar(sha(b"solo aqui")) == solo_local.resolve()
    with pytest.raises(ValueError):
        bib.validar(escribir(tmp_path / "otra" / "R.dxf", b"r"))


def test_el_plano_guarda_solo_el_nombre_de_lo_local(tmp_path):
    (tmp_path / "editor").mkdir()
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", (22.7, 22.7, 662.4, 571.3), None,
                           carpeta_bloques=tmp_path / "bloques", modelspace=False)
    try:
        assert app.archivo_para_plano(escribir(LOCAL_B() / "P.dxf", b"p")) == "P.dxf"
        assert app.archivo_para_plano(escribir(tmp_path / "bloques" / "sharepoint" / "P.dxf", b"p")) == \
            "../bloques/sharepoint/P.dxf"
        assert str(tmp_path) not in json.dumps(app.archivo_para_plano(LOCAL_B() / "P.dxf"))
    finally:
        app.cerrar()


def test_js_un_nombre_solo_es_de_agregar_bloque_salvo_si_esta_junto_al_editor():
    r = js("return [A.soloNombre('P.dxf'), A.soloNombre('../b/P.dxf'), A.soloNombre('C:P.dxf'),"
           " A.esBloqueDeArchivo('P.dxf', '../bloques', []),"
           " A.esBloqueDeArchivo('P.dxf', '../bloques', ['p.dxf']),"
           " A.esBloqueDeArchivo('P.dxf', null, []),"
           " A.esBloqueDeArchivo('../bloques/sharepoint/P.dxf', '../bloques', ['p.dxf']),"
           " A.esBloqueDeArchivo('../dxf/P.dxf', '../bloques', []), A.noEsta('P.dxf')];")
    assert r == [True, False, False, True, False, False, True, False,
                 "«P.dxf» no está en este equipo: ábralo de nuevo desde SharePoint («Abrir ▸ SharePoint»)."]


def test_el_editor_sabe_que_dxf_estan_junto_a_el(tmp_path):
    plantilla = crear_plantilla_sintetica(tmp_path / "rotulo.pdf")
    escribir_formato(tmp_path / "formato.json", plantilla=plantilla)
    crear_paquete_real(tmp_path / "input", "a")
    escribir(tmp_path / "editor" / "Viejo.DXF", b"cargar dxf")
    escribir(tmp_path / "editor" / "sub" / "otro.dxf", b"no cuenta")
    ruta = generar_editor(tmp_path / "input", tmp_path / "formato.json", tmp_path / "editor", sobrescribir=True,
                          carpeta_bloques=tmp_path / "bloques")
    assert datos_incrustados(ruta.read_text(encoding="utf-8"))["dxf_junto_al_editor"] == ["viejo.dxf"]


def test_un_pendiente_con_solo_el_nombre_que_no_esta_lo_dice_al_componer(tmp_path):
    datos = [{"id": "d1", "archivo": "P.dxf", "sha256": "a" * 64, "margen_mm": 5}]
    problemas = []
    (dxf,) = leer_lista_dxf(datos, tmp_path, problemas).values()
    assert problemas == [] and dxf.solo_nombre
    b = BloquePendiente("B1", "d1", "B1", "1A", 1, 50.0, (1.0, 1.0), (300.0, 300.0))
    texto = texto_pendientes((b,), (dxf,), (22.7, 22.7, 662.4, 571.3), "area_dibujo")
    assert "«P.dxf» no está en este equipo: ábralo de nuevo desde SharePoint («Abrir ▸ SharePoint»))" in texto
    assert ".." not in texto and ").)" not in texto


# --- revisar: contra el DXF real de la carpeta de bloques --------------------------------------------

def _revisor(obra):
    bib = BibliotecaBloques(obra / "bloques", extras=((LOCAL_B(), "sharepoint"),))
    return rd.RevisorDxf(obra / "editor", bib.carpeta, bib.nombre_carpeta, carpeta_local=LOCAL_B())


def test_revisar_exportado_de_la_copia_local_compara_con_el_original(tmp_path):
    (tmp_path / "editor").mkdir()
    escribir(LOCAL_B() / "P.dxf", b"VIEJO-1234")
    escribir(tmp_path / "bloques" / "obra" / "P.dxf", b"VIEJO-1234")
    m = paquete(tmp_path, "sharepoint__P", "P_1-50", "P.dxf", b"VIEJO-1234")
    datos = {"version": 11, "hojas": [{"nombre": "H", "detalles": [{"id": "P", "manifiesto": m}]}]}
    assert _revisor(tmp_path).revisar(datos) == []
    escribir(tmp_path / "bloques" / "obra" / "P.dxf", b"NUEVO, otro dibujo")
    (r,) = _revisor(tmp_path).revisar(datos)
    assert r["estado"] == "cambiado"
    assert r["motivo"] == ("se exportó de la copia bajada de SharePoint («P.dxf (carpeta local de este equipo)»), "
                           "que no cambió; «obra\\P.dxf» de la carpeta de bloques es distinto")
    assert str(LOCAL_B()) not in r["motivo"]


def test_revisar_un_pendiente_con_solo_el_nombre(tmp_path):
    (tmp_path / "editor").mkdir()
    datos = {"version": 11, "dxf": [{"id": "d1", "archivo": "P.dxf", "sha256": sha(b"VIEJO")}],
             "hojas": [{"nombre": "H", "detalles": [{"id": "P", "origen": {"dxf": "d1"}}]}]}
    (r,) = _revisor(tmp_path).revisar(datos)
    assert r["estado"] == "no_verificado" and r["motivo"] == sharepoint_local.no_esta("P.dxf", punto=False)
    assert not r["motivo"].endswith(".")  # el editor le agrega el punto (antes salía «…»)..»)
    aviso = logica(f"return R.textoAviso({json.dumps(r)});")
    assert aviso == ("No se pudo revisar si cambió el DXF «P.dxf»: «P.dxf» no está en este equipo: ábralo de nuevo "
                     "desde SharePoint («Abrir ▸ SharePoint»). Hoja 1 («H»): P.")
    escribir(LOCAL_B() / "P.dxf", b"VIEJO")
    escribir(tmp_path / "bloques" / "A" / "P.dxf", b"VIEJO")
    escribir(tmp_path / "bloques" / "B" / "P.dxf", b"otro")  # homónimos: se usa la copia local
    (r,) = _revisor(tmp_path).revisar(datos)
    assert r["estado"] == "cambiado" and "«B\\P.dxf»" in r["motivo"]


def test_un_plano_viejo_con_rutas_a_bloques_sharepoint_abre_igual(tmp_path):
    """Plano sintético de antes: el pendiente y el exportado apuntan a bloques/sharepoint/."""
    (tmp_path / "editor").mkdir()
    copia = escribir(tmp_path / "bloques" / "sharepoint" / "P.dxf", b"VIEJO")
    escribir(tmp_path / "bloques" / "P.dxf", b"VIEJO")
    datos = {"version": 11, "dxf": [{"id": "d1", "archivo": "../bloques/sharepoint/P.dxf", "sha256": sha(b"VIEJO")}],
             "hojas": [{"nombre": "H", "detalles": [{"id": "P", "origen": {"dxf": "d1"}}, {"id": "E", "manifiesto":
                        paquete(tmp_path, "sharepoint__P", "P_1-50", "P.dxf", b"VIEJO")}]}]}
    assert _revisor(tmp_path).revisar(datos) == []
    bib = BibliotecaBloques(tmp_path / "bloques", extras=((LOCAL_B(), "sharepoint"),))
    assert bib.buscar(sha(b"VIEJO")) in (copia.resolve(), (tmp_path / "bloques" / "P.dxf").resolve())
    assert bib.validar(copia) == copia.resolve() and bib.nombre_carpeta(copia) == "sharepoint__P"
    assert js("return A.esBloqueDeArchivo('../bloques/sharepoint/P.dxf', '../bloques', []);") is True
    escribir(tmp_path / "bloques" / "P.dxf", b"NUEVO!")
    assert {r["estado"] for r in _revisor(tmp_path).revisar(datos)} == {"cambiado"}


# --- tablas: el editor y componer -------------------------------------------------------------------

def test_tablas_editor_busca_el_nombre_solo(tmp_path):
    (tmp_path / "editor").mkdir()
    t = TablasEditor(tmp_path / "tablas", tmp_path / "editor")
    sincronizada = escribir(tmp_path / "tablas" / "sub" / "T.xlsx", b"uno")
    local = escribir(LOCAL_T() / "T.xlsx", b"dos")
    assert t._ruta("T.xlsx", sha(b"uno")) == sincronizada.resolve()
    assert t._ruta("T.xlsx", sha(b"dos")) == local.resolve()
    assert t._ruta("T.xlsx") == local.resolve()  # sin huella: la local
    assert t._ruta("../tablas/sub/T.xlsx") == sincronizada.resolve()  # con carpeta: lo de siempre
    assert t._para_plano(local) == "T.xlsx" and t._para_plano(sincronizada) == "../tablas/sub/T.xlsx"
    with pytest.raises(ErrorAplicacion) as e:
        t._ruta("Otra.xlsx", sha(b"x"))
    assert e.value.estado_http == 404 and e.value.mensaje == sharepoint_local.no_esta("Otra.xlsx", "ábrala")
    with pytest.raises(ErrorAplicacion):
        t._ruta("T.xlsx", 123)


def test_componer_halla_la_tabla_del_nombre_solo(tmp_path):
    problemas = []
    (tabla,) = leer_tablas([{"id": "T1", "archivo": "T.xlsx", "sha256": sha(b"dos"), "centro_mm": [300, 200],
                             "ancho_mm": 100}], tmp_path / "planos", problemas)
    assert problemas == [] and tabla.solo_nombre
    config = leer_config_tablas(_config(tmp_path))
    assert config.carpetas == (tmp_path / "tablas",)
    assert ruta_tabla(tabla, config) is None
    escribir(tmp_path / "tablas" / "T.xlsx", b"uno")
    local = escribir(LOCAL_T() / "T.xlsx", b"dos")
    assert ruta_tabla(tabla, config) == local
    escribir(tmp_path / "tablas" / "T.xlsx", b"dos")
    assert ruta_tabla(tabla, config) == tmp_path / "tablas" / "T.xlsx"
    junto = escribir(tmp_path / "planos" / "T.xlsx", b"junto al plano")
    assert ruta_tabla(tabla, config) == junto  # junto al plano: primero


def _config(tmp_path):
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "carpeta_tablas": "tablas"}), encoding="utf-8")
    return ruta

