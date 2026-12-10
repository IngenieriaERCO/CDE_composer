"""La biblioteca de símbolos en el servidor del editor: guardar lo preparado (con la pregunta si el
id existe), la lista de la biblioteca y la biblioteca de PRUEBA (COMPONEDOR_SIMBOLOS_PRUEBA). Lo
preparado se hace aquí con el recorte de un DXF (Exportador simulado); la captura desde la hoja
(«Sacar convención de la hoja») se prueba en test_simbolo_hoja.py."""

import json
import tempfile
from pathlib import Path

import pymupdf
import pytest
from conftest import ZONA_A1
from test_simbolo_dxf import CASILLA, FALSO, VENTANA, _dxf
from test_simbolos import biblioteca, entorno  # noqa: F401 (fixtures)

from componedor.aplicacion_editor import (
    AplicacionEditor,
    ErrorAplicacion,
)
from componedor.cli import (
    ENTORNO_SIMBOLOS_PRUEBA,
    carpeta_simbolos_efectiva,
    simbolos_del_servidor,
)
from componedor.configuracion import ConfigExportador
from componedor.formato import cargar_formato
from componedor.servidor import ruta_conocida
from componedor.simbolo_dxf import preparar_biblioteca_prueba, preparar_simbolo

DIBUJO = [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [105, 202, 120, 208]},
          {"tipo": "LWPOLYLINE", "capa": "B", "caja": [125, 201, 150, 209]}]


@pytest.fixture
def app(tmp_path):
    cfg = ConfigExportador(FALSO, tmp_path / "trabajo", paquetes=tmp_path / "paquetes",
                           para_borrar=tmp_path / "_para_borrar", estilo_impresion=None)
    a = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, cfg,
                         simbolos={"indice": tmp_path / "simbolos" / "indice.json",
                                   "casilla_mm": CASILLA, "de_prueba": False})
    yield a
    a.cerrar()


def _recortar(app, tmp_path, entidades=DIBUJO):
    """Un símbolo preparado y sin guardar en el servidor (como lo deja una captura)."""
    carpeta = Path(tempfile.mkdtemp(prefix="componedor_simbolo_", dir=tmp_path))
    prep = preparar_simbolo(_dxf(tmp_path / "a.dxf", entidades), list(VENTANA), app.config.comando,
                            CASILLA, carpeta)
    return {"preparado": app._registrar_preparado(prep, carpeta)}


def test_otro_preparado_descarta_el_anterior(app, tmp_path):
    r = _recortar(app, tmp_path)["preparado"]
    assert r["previa"]["data_url"].startswith("data:image/png;base64,")
    assert not (tmp_path / "simbolos").exists()  # nada en la biblioteca todavía
    (prep, carpeta), = app._simbolos_preparados.values()
    assert prep.pdf.is_file() and carpeta.is_dir()
    _recortar(app, tmp_path)  # sus archivos temporales se borran
    assert not carpeta.exists() and len(app._simbolos_preparados) == 1


def test_guardar_y_la_pregunta_antes_de_reemplazar(app, tmp_path):
    token = _recortar(app, tmp_path)["preparado"]["token"]
    r = app.guardar_simbolo(token, "panel", "PANELES")
    assert r["simbolo"]["id"] == "panel" and r["simbolo"]["descripcion"] == "PANELES"
    assert r["simbolo"]["imagen"]["data_url"].startswith("data:image/png") and r["movidos"] == []
    indice = tmp_path / "simbolos" / "indice.json"
    pdf = tmp_path / "simbolos" / "biblioteca" / "panel.pdf"
    viejo = pdf.read_bytes()
    with pytest.raises(ErrorAplicacion, match="ya no está"):  # el token se usa una sola vez
        app.guardar_simbolo(token, "otro", "X")
    # Mismo id: primero pregunta, sin tocar nada.
    token = _recortar(app, tmp_path, [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [101, 201, 139, 209]}])["preparado"]["token"]
    r = app.guardar_simbolo(token, "panel", "NUEVO")
    assert r["existe"] is True and "¿Reemplazarlo?" in r["mensaje"]
    assert pdf.read_bytes() == viejo and not (tmp_path / "_para_borrar").exists()
    # Con reemplazar: el viejo a _para_borrar/simbolos_<fecha>/.
    r = app.guardar_simbolo(token, "panel", "NUEVO", True)
    assert len(r["movidos"]) == 2 and all("simbolos_" in m for m in r["movidos"])
    (carpeta,) = (tmp_path / "_para_borrar").iterdir()
    assert (carpeta / "panel.pdf").read_bytes() == viejo
    datos = json.loads(indice.read_text(encoding="utf-8"))
    assert [(s["id"], s["descripcion"]) for s in datos["simbolos"]] == [("panel", "NUEVO")]


def test_guardar_revisa_id_y_descripcion(app, tmp_path):
    token = _recortar(app, tmp_path)["preparado"]["token"]
    with pytest.raises(ErrorAplicacion, match="descripción"):
        app.guardar_simbolo(token, "panel", "  ")
    with pytest.raises(ErrorAplicacion, match="solo letras"):
        app.guardar_simbolo(token, "con espacio", "X")
    assert "simbolo" in app.guardar_simbolo(token, "panel", "X")


def test_sin_biblioteca(app):
    app.simbolos = None
    with pytest.raises(ErrorAplicacion, match="biblioteca de símbolos"):
        app.biblioteca_simbolos()


def test_la_lista_de_la_biblioteca_y_cerrar_borra_lo_no_guardado(app, tmp_path):
    token = _recortar(app, tmp_path)["preparado"]["token"]
    app.guardar_simbolo(token, "uno", "UNO")
    _recortar(app, tmp_path)
    (_, carpeta), = app._simbolos_preparados.values()
    r = app.biblioteca_simbolos()
    assert [s["id"] for s in r["simbolos"]] == ["uno"] and r["de_prueba"] is False
    assert r["carpeta"] == str(tmp_path / "simbolos")
    app.cerrar()
    assert not carpeta.exists()


def test_rutas_del_servidor():
    assert ruta_conocida("GET", "/api/simbolos")
    assert ruta_conocida("POST", "/api/simbolos/hoja") and ruta_conocida("POST", "/api/simbolos/guardar")
    assert not ruta_conocida("GET", "/api/simbolos/hoja")
    # El recorte desde un DXF salió del editor (queda la orden recortar-simbolo).
    assert not ruta_conocida("POST", "/api/simbolos/recortar")


# --- la biblioteca de PRUEBA --------------------------------------------------------------------

def test_biblioteca_de_prueba_copia_la_real_una_vez(entorno, tmp_path, monkeypatch):  # noqa: F811
    real = entorno / "simbolos"
    antes = sorted((p.name, p.read_bytes()) for p in real.rglob("*") if p.is_file())
    prueba = tmp_path / "prueba"
    monkeypatch.delenv(ENTORNO_SIMBOLOS_PRUEBA, raising=False)
    assert carpeta_simbolos_efectiva(None, entorno / "formato.json") is None  # sin la variable, nada cambia
    monkeypatch.setenv(ENTORNO_SIMBOLOS_PRUEBA, str(prueba))
    assert carpeta_simbolos_efectiva(None, entorno / "formato.json") == prueba.resolve()
    assert (prueba / "indice.json").read_bytes() == (real / "indice.json").read_bytes()
    assert sorted(p.name for p in (prueba / "biblioteca").iterdir()) == sorted(p.name for p in (real / "biblioteca").iterdir())
    # Lo que se escriba en la de prueba no toca la real, y la segunda vez no se vuelve a copiar.
    (prueba / "indice.json").write_text('{"version": 2, "simbolos": []}', encoding="utf-8")
    assert carpeta_simbolos_efectiva(None, entorno / "formato.json") == prueba.resolve()
    assert (prueba / "indice.json").read_text(encoding="utf-8") == '{"version": 2, "simbolos": []}'
    assert sorted((p.name, p.read_bytes()) for p in real.rglob("*") if p.is_file()) == antes
    formato = cargar_formato(entorno / "formato.json", usar_plantilla=False)
    sim = simbolos_del_servidor(prueba.resolve(), formato)
    assert sim["indice"] == prueba.resolve() / "indice.json" and sim["de_prueba"] is True


def test_biblioteca_de_prueba_sin_real_empieza_vacia(tmp_path):
    assert preparar_biblioteca_prueba(tmp_path / "p", tmp_path / "no_hay" / "indice.json")
    assert json.loads((tmp_path / "p" / "indice.json").read_text(encoding="utf-8")) == {"version": 2, "simbolos": []}
    assert not preparar_biblioteca_prueba(tmp_path / "p", tmp_path / "no_hay" / "indice.json")


def test_el_pdf_guardado_es_vector(app, tmp_path):
    token = _recortar(app, tmp_path)["preparado"]["token"]
    app.guardar_simbolo(token, "panel", "X")
    with pymupdf.open(tmp_path / "simbolos" / "biblioteca" / "panel.pdf") as doc:
        assert doc[0].get_images(full=True) == [] and len(doc[0].get_drawings()) == 2
