"""F5, origen del detalle exportado: el estilo de impresión de cada zona (estilo_zona.py, solo en la versión 12) y
el mensaje de `componer` cuando un detalle exportado no tiene su paquete en este equipo (paquetes_faltantes.py).
Datos inventados."""

import json
from pathlib import Path

import pytest
from conftest import ARIAL, crear_plantilla_sintetica, escribir_formato, rotulo_a1

from componedor.componer import PlanoNoComponible, componer_plano
from componedor.componer_proyecto import componer_archivo_proyecto
from componedor.estilo_zona import leer_estilo_zona
from componedor.plano_proyecto import ProyectoInvalido, leer_proyecto

SHA = "4b1d" + "0" * 60
QX = "AbCdEfGhIjKlMnOpQrStUvWxYz0="
DRIVE = "b!bibliotecaSintetica"


def _dxf(archivo="sp:00_bloques/PLANTA_EJEMPLO.dxf"):
    d = {"id": "d1", "archivo": archivo, "sha256": SHA, "unidades": "m", "margen_mm": 5}
    if archivo.startswith("sp:"):
        d.update({"drive": DRIVE, "item": "01ITEMPLANTA", "quickxor": QX})
    return d


def _zona(**extra):
    return {"dxf": "d1", "nombre": "Zona_01", "zona": [0, 0, 4, 2], "capas": None, "excluir": ["COTAS"],
            "escala": "1:20", "centro_mm": [300, 300], "tamano_m": [4, 2], **extra}


def _proyecto(carpeta: Path, version=12, zona=None, detalles=None, dxf=None) -> Path:
    hoja = {"nombre": "Hoja 1", "detalles": detalles or [], "zonas": [zona or _zona()]}
    datos = {"version": version, "formato": "formato.json", "dxf": [dxf or _dxf()], "hojas": [hoja]}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return ruta


# --- estilo de la zona --------------------------------------------------------------------------

@pytest.mark.parametrize("valor", [{"ctb": "CTB_ERCO_V2.ctb", "transparencia": True},
                                   {"ctb": None, "transparencia": False}, {"ctb": "otro estilo.CTB", "transparencia": True}])
def test_estilo_valido(valor):
    problemas = []
    assert leer_estilo_zona(valor, "z", problemas) == valor and problemas == []


@pytest.mark.parametrize("valor, texto", [
    ({"ctb": "C:/estilos/CTB_ERCO_V2.ctb", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "estilos\\CTB_ERCO_V2.ctb", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "../CTB_ERCO_V2.ctb", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "CTB_ERCO_V2.stb", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "a" * 120 + ".ctb", "transparencia": True}, "z.estilo.ctb"),
    ({"ctb": "CTB_ERCO_V2.ctb", "transparencia": "sí"}, "z.estilo.transparencia"),
    ({"ctb": "CTB_ERCO_V2.ctb"}, "z.estilo: se esperaba"),
    ({"ctb": "CTB_ERCO_V2.ctb", "transparencia": True, "ruta": "x"}, "z.estilo: se esperaba"),
    ("CTB_ERCO_V2.ctb", "z.estilo: se esperaba"),
])
def test_estilo_invalido(valor, texto):
    problemas = []
    assert leer_estilo_zona(valor, "z", problemas) is None
    assert len(problemas) == 1 and problemas[0].startswith(texto)


def test_la_v12_lee_el_estilo_de_una_zona(tmp_path):
    escribir_formato(tmp_path / "formato.json")
    ruta = _proyecto(tmp_path, zona=_zona(estilo={"ctb": "CTB_ERCO_V2.ctb", "transparencia": False}))
    assert leer_proyecto(ruta).problemas == []


def test_un_estilo_con_ruta_no_vale(tmp_path):
    escribir_formato(tmp_path / "formato.json")
    ruta = _proyecto(tmp_path, zona=_zona(estilo={"ctb": "C:/x/CTB_ERCO_V2.ctb", "transparencia": True}))
    with pytest.raises(ProyectoInvalido, match=r"hojas\[0\].zonas\[0\].estilo.ctb"):
        leer_proyecto(ruta)


def test_el_estilo_solo_existe_en_la_v12(tmp_path):
    escribir_formato(tmp_path / "formato.json")
    ruta = _proyecto(tmp_path, version=11, dxf=_dxf("bloques/PLANTA_EJEMPLO.dxf"),
                     zona=_zona(estilo={"ctb": None, "transparencia": True}))
    with pytest.raises(ProyectoInvalido, match=r"hojas\[0\].zonas\[0\].estilo: solo existe en la versión 12"):
        leer_proyecto(ruta)


# --- componer sin el paquete en este equipo -----------------------------------------------------

@pytest.fixture
def obra(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"),
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    return tmp_path


DETALLE = {"id": "Zona_01", "manifiesto": "input/Zona_01_1-20.manifest.json", "posicion_mm": [200, 200],
           "origen": {"zona": "Zona_01"}}


def test_componer_dice_que_se_vuelve_a_exportar_en_el_editor(obra):
    """Proyecto v12 abierto en otro equipo: el detalle salió de una zona de un DXF de SharePoint (en la caché) y
    su paquete no está aquí. Mensaje claro, sin rutas del equipo."""
    ruta = _proyecto(obra, detalles=[DETALLE])
    (hoja,) = leer_proyecto(ruta).hojas
    assert hoja.problemas == []
    with pytest.raises(PlanoNoComponible) as e:
        componer_plano(hoja.plano, obra / "salida.pdf")
    texto = str(e.value)
    assert "1 detalle(s) no están exportados en este equipo" in texto and "- «Zona_01»" in texto
    assert "«Componer PDF»" in texto and "caché de SharePoint" in texto
    assert str(obra) not in texto and "AppData" not in texto
    assert not (obra / "salida.pdf").exists()


def test_componer_bat_tambien(obra):
    with pytest.raises(Exception, match="no están exportados en este equipo"):
        componer_archivo_proyecto(_proyecto(obra, detalles=[DETALLE]), obra / "salida.pdf")
    assert not (obra / "salida.pdf").exists()


def test_un_dxf_de_este_equipo_sigue_con_el_error_de_siempre(obra):
    """Sin SharePoint no se puede volver a exportar desde la caché: el error de siempre (falta el manifiesto)."""
    (obra / "bloques").mkdir()
    ruta = _proyecto(obra, version=11, dxf=_dxf("bloques/PLANTA_EJEMPLO.dxf"), detalles=[DETALLE])
    (hoja,) = leer_proyecto(ruta).hojas
    with pytest.raises(PlanoNoComponible) as e:
        componer_plano(hoja.plano, obra / "salida.pdf")
    assert "no están exportados en este equipo" not in str(e.value)
