"""v0.0.2, lote B: sin la franja negra de abajo, y el aviso de la carpeta al guardar en «Este equipo» (avisoCarpeta de
editor_sharepoint.js, en Node), comparado con lo que `componer` encuentra de verdad desde otra carpeta. Datos inventados."""

import json

import pytest
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato
from test_editor_preparar_js import CARPETA_JS, con_node, js

from componedor.componer import PlanoNoComponible, componer_plano
from componedor.plano_proyecto import leer_proyecto

SHA = "a" * 64
DETALLE = {"id": "x", "manifiesto": "../input/a.manifest.json", "posicion_mm": [100, 100]}
ZONA = {"dxf": "d1", "nombre": "Z1"}


def _plano(*hojas, **extra):
    return {"version": 13, "formato": "../formato.json", "plantilla": None,
            "hojas": [{"nombre": f"H{i + 1}", "detalles": []} | h for i, h in enumerate(hojas)]} | extra


def aviso(plano):
    return js(f"return P.avisoCarpeta({json.dumps(plano)});")


def _dxf(archivo):
    return [{"id": "d1", "archivo": archivo, "sha256": SHA, "margen_mm": 5}]


@con_node
def test_nombra_lo_que_faltaria_sin_rutas_y_sirve_para_las_dos_carpetas():
    hoja = {"detalles": [DETALLE, DETALLE | {"id": "y", "ortofoto": True}],
            "tablas": [{"archivo": "../data/Obra Falsa/T.xlsx"}, {"archivo": "../data/Obra Falsa/T.xlsx"}],
            "rotulo": {"localizacion_imagen": {"archivo": "../data/loc.png"},
                       "notas": {"archivos": ["../notas/generales.txt"]}}}
    texto = aviso(_plano(hoja, {}, ortofoto={"archivo": "../data/foto.tif"}, plantilla="../plantillas/r.pdf"))
    assert texto == ("Guárdelo en la carpeta editor\\ o en planos\\ del Componedor: desde otra carpeta, Componer.bat no "
                     "encontraría: 2 detalles exportados; Tabla: T.xlsx; Imagen de localización: loc.png; "
                     "Notas: generales.txt; Ortofoto: foto.tif; Plantilla: r.pdf.")
    assert "1 detalle exportado." in aviso(_plano({"detalles": [DETALLE]}))


@con_node
def test_no_sale_si_el_plano_sirve_igual_en_cualquier_carpeta():
    de_sp = DETALLE | {"origen": {"zona": "Z1"}}
    sin_aviso = [
        _plano({}),  # hoja con solo el rótulo: el formato no cuenta
        _plano({"detalles": [de_sp], "zonas": [ZONA]}, dxf=_dxf("sp:00_bloques/VIA.dxf")),  # se vuelve a exportar
        _plano({"detalles": [{"id": "p", "origen": {"dxf": "d1"}}]}, dxf=_dxf("../data/input/dxf/VIA.dxf")),
        _plano({"tablas": [{"archivo": "sp:02_Tablas/T.xlsx"}, {"archivo": "T.xlsx"}, {"archivo": "D:/x/T.xlsx"}],
                "rotulo": {"localizacion_imagen": {"archivo": "sp:03/loc.png"},
                           "notas": {"archivos": ["D:\\x\\n.txt"], "adicionales": ["HOLA."]}}}),
        _plano({"detalles": [{"id": "x", "manifiesto": "D:/p/a.manifest.json"}]}),
        _plano({}, ortofoto={"archivo": "../data/foto.tif"}),  # ningún detalle la usa
    ]
    assert [aviso(p) for p in sin_aviso] == [""] * len(sin_aviso)
    assert js("return P.avisoCarpeta(null);") == ""


@con_node
def test_un_detalle_de_un_dxf_local_o_sin_origen_si_cuenta():
    de_zona = DETALLE | {"origen": {"zona": "Z1"}}
    local = _plano({"detalles": [de_zona], "zonas": [ZONA]}, dxf=_dxf("../data/input/dxf/VIA.dxf"))
    assert "1 detalle exportado" in aviso(local) and "VIA.dxf" not in aviso(local)
    # La zona de SharePoint es de otra hoja: el detalle de esta no sale de ella.
    otra = _plano({"detalles": [DETALLE]}, {"zonas": [ZONA]}, dxf=_dxf("sp:00_bloques/VIA.dxf"))
    assert "1 detalle exportado" in aviso(otra)


@con_node
def test_el_mensaje_de_despues_de_guardar_dice_la_carpeta_solo_si_importa():
    con, sin = json.dumps(_plano({"detalles": [DETALLE]})), json.dumps(_plano({}))
    r = js(f"""return [P.mensajeGuardado("p.json", false, {con}), P.mensajeGuardado("p.json", true, {con}),
      P.mensajeGuardado("p.json", false, {sin}), P.mensajeGuardado("p.json", true, {sin})];""")
    assert r == ["Plano guardado como 'p.json'. Verifique que quedó en la carpeta editor\\ o en planos\\ del Componedor.",
                 "Se descargó 'p.json' en la carpeta de descargas del navegador.\n"
                 "Muévalo a la carpeta editor\\ o a planos\\ del Componedor antes de componer.",
                 "Plano guardado como 'p.json'.", "Se descargó 'p.json' en la carpeta de descargas del navegador."]


@pytest.fixture
def obra(tmp_path):
    raiz = tmp_path / "Componedor"
    for c in ("editor", "planos", "lejos/otra"):
        (raiz / c).mkdir(parents=True)
    escribir_formato(raiz / "formato.json", plantilla=crear_plantilla_sintetica(raiz / "rotulo.pdf"))
    crear_paquete_real(raiz / "input", "a")
    return raiz


def _compone(obra, carpeta, plano):
    """Como `Componer.bat`: el formato, el del Componedor; lo demás, relativo al plano."""
    ruta = obra / carpeta / "plano.json"
    ruta.write_text(json.dumps(plano | {"formato": (obra / "formato.json").as_posix()}), encoding="utf-8")
    try:
        (hoja,) = leer_proyecto(ruta).hojas
        assert not hoja.problemas, hoja.problemas
        componer_plano(hoja.plano, obra / f"{carpeta.replace('/', '_')}.pdf", sobrescribir=True)
    except PlanoNoComponible:
        return False
    return True


@con_node
@pytest.mark.parametrize("dxf_local", [False, True])
def test_el_aviso_dice_lo_mismo_que_componer(obra, dxf_local):
    # El DXF local no existe en ninguna carpeta: componer no lo lee, así que no cuenta.
    plano = _plano({"detalles": [DETALLE]}, version=8, **({"dxf": _dxf("../data/VIA.dxf")} if dxf_local else {}))
    assert aviso(plano)
    assert _compone(obra, "editor", plano) and _compone(obra, "planos", plano)
    assert not _compone(obra, "lejos/otra", plano)
    # Con el paquete por su ruta completa (otro disco) sirve desde cualquiera, y no hay aviso.
    fijo = _plano({"detalles": [DETALLE | {"manifiesto": (obra / "input/a.manifest.json").as_posix()}]},
                  version=8, **({"dxf": _dxf("../data/VIA.dxf")} if dxf_local else {}))
    assert aviso(fijo) == "" and _compone(obra, "lejos/otra", fijo)


def test_la_franja_ya_no_esta_y_el_aviso_solo_al_guardar_en_este_equipo():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    ui = (CARPETA_JS / "editor_ui.js").read_text(encoding="utf-8")
    css = (CARPETA_JS / "editor.css").read_text(encoding="utf-8")
    for resto in ("donde-guardar", "texto-comando", "btn-copiar\"", "<footer", "MISMA carpeta", "carpeta de este editor.html"):
        assert resto not in html and resto not in ui, resto
    assert ".pie" not in css and "--oscuro-codigo" not in css
    assert "enEquipo ? SP.avisoCarpeta(objeto)" in ui
    assert "estado.viejo), true)" in ui  # guardar() en este equipo
    abrir = (CARPETA_JS / "editor_panel_abrir.js").read_text(encoding="utf-8")
    assert "UI().antesDeGuardar(texto, archivo);" in abrir  # en SharePoint, sin el aviso de la carpeta
