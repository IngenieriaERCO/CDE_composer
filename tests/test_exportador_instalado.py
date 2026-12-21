"""F4: el Exportador Vectorial como dependencia fija, en el MISMO Python que el Componedor
(exportador_instalado.py). Sin el Exportador real salvo donde se dice; datos sintéticos."""

import json
import re
import sys
import tomllib
from argparse import Namespace
from types import SimpleNamespace

import pytest
from conftest import ZONA_A1
from test_instalacion import _equipo

from componedor import cli, ctb_exportador, exportador_instalado
from componedor.aplicacion_editor import AplicacionEditor
from componedor.configuracion import ConfigExportador, leer_config_exportador
from componedor.instalacion import AVISO, FALTA, OK, hay_faltas, revisar, texto
from componedor.simbolo_dxf import SimboloNoGuardado, _exportar
from componedor.trabajador import TrabajadorNoDisponible, resolver_comando

EI = exportador_instalado


@pytest.fixture
def sin_exportador(monkeypatch):
    """Como en un equipo donde no se instaló el Exportador."""
    monkeypatch.setattr(EI.importlib.util, "find_spec", lambda nombre: None)
    monkeypatch.setattr(EI, "version_instalada", lambda: None)


def test_se_lanza_con_el_mismo_python_sin_el_path():
    assert EI.comando_interno() == (sys.executable, "-P", "-m", "cde_exporter.cli")
    assert EI.es_interno(EI.comando_interno()) and EI.es_interno(["C:/otro/python.exe", "-P", "-m", "cde_exporter.cli"])
    assert not EI.es_interno(("cde-exporter",)) and not EI.es_interno(None) and not EI.es_interno(())


def test_la_version_fijada_sale_del_pyproject(tmp_path, monkeypatch):
    ruta = tmp_path / "pyproject.toml"
    ruta.write_text('[project]\nname = "x"\nversion = "9.9.9"\ndependencies = ["pymupdf>=1.24,<2", '
                    '"cde-exportador-vectorial == 0.2.0", "ezdxf~=1.4.5"]\n', encoding="utf-8")
    assert EI.version_fijada(ruta) == "0.2.0"
    ruta.write_text('[project]\nname = "x"\ndependencies = ["cde-exportador-vectorial>=0.1"]\n', encoding="utf-8")
    assert EI.version_fijada(ruta) is None  # solo un pin exacto (==) cuenta
    # En los extras: la dirección de git (dev) no dice la versión; la dice el «==» de zip.
    ruta.write_text('[project]\nname = "x"\ndependencies = ["ezdxf~=1.4.5"]\n[project.optional-dependencies]\n'
                    'dev = ["pytest", "cde-exportador-vectorial @ git+https://example.com/x@abc"]\n'
                    'zip = ["cde-exportador-vectorial==0.3.0"]\n', encoding="utf-8")
    assert EI.version_fijada(ruta) == "0.3.0"
    # Sin pyproject.toml: de los requisitos instalados, con la marca del extra.
    monkeypatch.setattr(EI.importlib.metadata, "requires", lambda nombre: [
        'cde-exportador-vectorial @ git+https://example.com/x@abc ; extra == "dev"',
        'cde-exportador-vectorial==0.4.0; extra == "zip"'])
    assert EI.version_fijada(tmp_path / "no_existe.toml") == "0.4.0"


def test_el_pyproject_del_repositorio_fija_el_exportador():
    """dev: un commit completo (no una rama ni una etiqueta, que se pueden mover); zip: el número exacto; y
    nada en `dependencies`: pip lo buscaría en PyPI, donde no está, y «.[dev]» fallaría."""
    proyecto = tomllib.loads((EI.PROYECTO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = proyecto["optional-dependencies"]
    assert not [r for r in proyecto["dependencies"] if r.startswith(EI.DISTRIBUCION)]
    (de_git,) = [r for r in extras["dev"] if r.startswith(EI.DISTRIBUCION)]
    assert re.fullmatch(r"cde-exportador-vectorial @ git\+https://github\.com/IngenieriaERCO/CDE_extractor"
                        r"@[0-9a-f]{40}", de_git)
    assert extras["zip"] == [f"cde-exportador-vectorial=={EI.version_fijada()}"]
    assert EI.version_componedor()


def test_falta_o_es_otra_version_y_lo_dice_claro(monkeypatch, sin_exportador):
    motivo = EI.motivo_no_disponible()
    assert motivo.startswith("Falta el Exportador Vectorial (cde-exportador-vectorial")
    assert "pip install" in motivo and "vendor\\README.md" in motivo
    assert "<versión>" not in motivo  # la orden se puede copiar tal cual
    monkeypatch.setattr(EI.importlib.util, "find_spec", lambda nombre: object())
    monkeypatch.setattr(EI, "version_instalada", lambda: "0.0.9")
    monkeypatch.setattr(EI, "version_fijada", lambda: "0.2.0")
    assert "es la versión 0.0.9 y el Componedor necesita la 0.2.0" in EI.motivo_no_disponible()
    monkeypatch.setattr(EI, "version_instalada", lambda: "0.2.0")
    assert EI.motivo_no_disponible() is None


def test_la_orden_de_instalar_trae_el_nombre_del_wheel(monkeypatch, tmp_path):
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    monkeypatch.setattr(EI, "PROYECTO", tmp_path)
    # El de la versión fijada, esté o no; uno de otra versión no sirve.
    assert EI.wheel_de_vendor("0.2.0") == "cde_exportador_vectorial-0.2.0-py3-none-any.whl"
    (vendor / "cde_exportador_vectorial-0.1.0-py3-none-any.whl").write_bytes(b"x")
    assert EI.wheel_de_vendor("0.2.0") == "cde_exportador_vectorial-0.2.0-py3-none-any.whl"
    assert EI.wheel_de_vendor() == "cde_exportador_vectorial-0.1.0-py3-none-any.whl"  # sin saber cuál: el único
    # En la carpeta del ZIP (sin Git): el wheel, sin buscarlo en internet, y después el resto.
    orden = EI.orden_instalar("0.2.0")
    assert orden.startswith(".\\.venv\\Scripts\\python.exe -m pip install --no-index --no-deps "
                            ".\\vendor\\cde_exportador_vectorial-0.2.0-py3-none-any.whl; ")
    assert orden.endswith('pip install -e ".[zip]"')
    # En una copia de Git: una sola orden (lo baja de GitHub).
    (tmp_path / ".git").mkdir()
    assert EI.orden_instalar("0.2.0") == '.\\.venv\\Scripts\\python.exe -m pip install -e ".[dev]"'


def test_resolver_comando_del_mismo_python(monkeypatch, sin_exportador):
    with pytest.raises(TrabajadorNoDisponible, match="Falta el Exportador Vectorial"):
        resolver_comando(EI.comando_interno())
    monkeypatch.setattr(EI, "motivo_no_disponible", lambda: None)
    assert resolver_comando(EI.comando_interno()) == list(EI.comando_interno())  # sin buscar en el PATH


def test_sin_comando_en_la_configuracion_es_el_del_mismo_python(tmp_path):
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "exportador": {"trabajo": "t"}}), encoding="utf-8")
    assert leer_config_exportador(ruta).comando == EI.comando_interno()
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "exportador": {
        "trabajo": "t", "comando": "C:/otro/cde-exporter.exe"}}), encoding="utf-8")
    assert leer_config_exportador(ruta).comando == ("C:/otro/cde-exporter.exe",)  # reemplazo opcional


def test_la_ctb_del_mismo_python_por_find_spec(monkeypatch, tmp_path):
    ctb = tmp_path / "site" / "cde_exporter" / "cad" / "ctb"
    ctb.mkdir(parents=True)
    spec = SimpleNamespace(submodule_search_locations=[str(tmp_path / "site" / "cde_exporter")])
    monkeypatch.setattr(ctb_exportador.importlib.util, "find_spec", lambda nombre: spec)
    assert ctb_exportador.carpeta_ctb_del_exportador(EI.comando_interno()) == ctb
    monkeypatch.setattr(ctb_exportador.importlib.util, "find_spec", lambda nombre: None)
    assert ctb_exportador.carpeta_ctb_del_exportador(EI.comando_interno()) is None


@pytest.mark.skipif(not EI.instalado(), reason="el Exportador no está en este Python")
def test_la_ctb_real_viene_en_el_paquete():
    carpeta = ctb_exportador.carpeta_ctb_del_exportador(EI.comando_interno())
    assert carpeta is not None and (carpeta / "CTB_ERCO_V2.ctb").is_file()


# --- revisar-instalacion: las dos versiones; sin Exportador, FALTA pero el editor abre ----------------

def test_revisar_muestra_las_dos_versiones(monkeypatch, tmp_path):
    monkeypatch.setattr(EI, "version_instalada", lambda: "0.1.0")
    monkeypatch.setattr(EI, "version_fijada", lambda: "0.1.0")
    monkeypatch.setattr(EI, "version_componedor", lambda: "0.1.0")
    (linea,) = [x for x in revisar(_equipo(tmp_path)) if x.texto.startswith("Versiones")]
    assert linea.nivel == OK
    assert linea.texto == ("Versiones: Componedor 0.1.0 · Exportador Vectorial 0.1.0 en este Python "
                           "(fijada en pyproject.toml: 0.1.0)")


def test_sin_exportador_falta_pero_el_editor_abre(tmp_path, sin_exportador, capsys):
    ruta = _equipo(tmp_path, exportador={"trabajo": "t"})
    lineas = revisar(ruta)
    (falta,) = [x for x in lineas if x.nivel == FALTA]
    assert falta.texto.startswith("Exportador: Falta el Exportador Vectorial") and not falta.bloquea
    (versiones,) = [x for x in lineas if x.texto.startswith("Versiones")]
    assert versiones.nivel == AVISO and "Exportador Vectorial (no instalado)" in versiones.texto  # nunca OK
    assert "El editor abre igual" in falta.texto
    assert not hay_faltas(lineas)  # «Abrir editor.bat» sigue
    assert "El editor abre, pero falta el Exportador Vectorial" in texto(lineas, ruta)
    assert not any(x.texto.startswith("Estilo de impresión") for x in lineas)  # sin Exportador, la CTB no
    assert cli.main(["revisar-instalacion", "--config", str(ruta)]) == 0
    assert "FALTA" in capsys.readouterr().out


def test_otra_version_del_exportador_falta(monkeypatch, tmp_path):
    monkeypatch.setattr(EI, "instalado", lambda: True)
    monkeypatch.setattr(EI, "version_instalada", lambda: "0.0.9")
    monkeypatch.setattr(EI, "version_fijada", lambda: "0.2.0")
    lineas = revisar(_equipo(tmp_path, exportador={"trabajo": "t"}))
    (falta,) = [x for x in lineas if x.nivel == FALTA]
    assert "necesita la 0.2.0" in falta.texto and not hay_faltas(lineas)
    assert [x.nivel for x in lineas if x.texto.startswith("Versiones")] == [AVISO]


# --- el editor y los recortes: mensaje claro en vez de un error técnico -------------------------------

def test_el_editor_dice_que_falta_el_exportador(tmp_path, sin_exportador):
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html>", encoding="utf-8")
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1,
                           ConfigExportador(EI.comando_interno(), tmp_path / "t"))
    try:
        assert app.motivo_sin_exportador().startswith("Falta el Exportador Vectorial")
        assert app.estado()["exportador"]["mensaje"].startswith("Falta el Exportador Vectorial")
    finally:
        app.cerrar()


def test_el_servidor_arranca_sin_exportador(tmp_path, monkeypatch, sin_exportador):
    """Sin el Exportador no se revisa la CTB al arrancar: el editor abre igual (y lo dice al exportar)."""
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "exportador": {"trabajo": "t"}}),
                    encoding="utf-8")
    assert not cli._exportador_disponible(leer_config_exportador(ruta))

    class Parar(Exception):
        pass

    def despues_de_la_ctb(*a, **k):
        raise Parar  # llegó a armar SharePoint: ya pasó la revisión de la CTB sin pararse

    (tmp_path / "editor.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(cli, "leer_config_editor", lambda ruta: SimpleNamespace(
        salida=tmp_path, formato=tmp_path / "f.json", carpeta_bloques=None, carpeta_tablas=None, paquetes=tmp_path))
    monkeypatch.setattr(cli, "cargar_formato", lambda *a, **k: None)
    monkeypatch.setattr(cli, "SharePointEditor", despues_de_la_ctb)
    with pytest.raises(Parar):
        cli.preparar_servidor(Namespace(config=ruta, puerto=0))


def test_recortar_un_simbolo_sin_exportador(tmp_path, sin_exportador):
    with pytest.raises(SimboloNoGuardado, match="Falta el Exportador Vectorial"):
        _exportar(EI.comando_interno(), tmp_path / "x.dxf", (0, 0, 1, 1), 50, tmp_path / "p", None, None, None,
                  True)
