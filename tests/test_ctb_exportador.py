"""La CTB por defecto (ctb_exportador.py): la carpeta cde_exporter/cad/ctb del Exportador
instalado, hallada desde su comando (instalación normal, editable con .pth o junto a su .venv), y
el mensaje cuando falta."""

import json
from argparse import Namespace

import pytest

from componedor import cli
from componedor.configuracion import leer_config_exportador
from componedor.ctb_exportador import (
    CTB_POR_DEFECTO,
    carpeta_ctb_del_exportador,
    falta_ctb,
    mensaje_falta_ctb,
    programa_del_exportador,
)

SUB = ("cde_exporter", "cad", "ctb")


def _exe(raiz):
    exe = raiz / "Scripts" / "cde-exporter.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"x")
    return exe


def test_instalacion_normal_en_site_packages(tmp_path):
    exe = _exe(tmp_path / ".venv")
    ctb = tmp_path.joinpath(".venv", "Lib", "site-packages", *SUB)
    assert carpeta_ctb_del_exportador([str(exe)]) is None  # todavía no está
    ctb.mkdir(parents=True)
    assert carpeta_ctb_del_exportador([str(exe), "--algo"]) == ctb.resolve()


def test_instalacion_editable_con_pth(tmp_path):
    """pip install -e: el .pth dice dónde está src (puede estar en otra carpeta)."""
    exe = _exe(tmp_path / "Python312")
    site = tmp_path / "Python312" / "Lib" / "site-packages"
    site.mkdir(parents=True)
    src = tmp_path / "Exportador Vectorial" / "src"
    (site / "__editable__.cde_exportador_vectorial-0.1.0.pth").write_text(
        f"# comentario\nimport algo\n{src}\n", encoding="utf-8")
    src.joinpath(*SUB).mkdir(parents=True)
    assert carpeta_ctb_del_exportador([str(exe)]) == src.joinpath(*SUB)


def test_repositorio_junto_a_su_venv(tmp_path):
    exe = _exe(tmp_path / "CDE_Extractor" / ".venv")
    ctb = tmp_path.joinpath("CDE_Extractor", "src", *SUB)
    ctb.mkdir(parents=True)
    assert carpeta_ctb_del_exportador([str(exe)]) == ctb.resolve()


def test_sin_exportador(tmp_path):
    assert programa_del_exportador(None) is None and programa_del_exportador([]) is None
    assert carpeta_ctb_del_exportador(["no-existe-este-exportador-xyz"]) is None
    assert carpeta_ctb_del_exportador([str(tmp_path / "no.exe")]) is None


def test_falta_ctb(tmp_path):
    assert falta_ctb(tmp_path, None) is None  # sin CTB a propósito
    m = falta_ctb(tmp_path, CTB_POR_DEFECTO)
    assert m == mensaje_falta_ctb(CTB_POR_DEFECTO, tmp_path)
    assert f"Falta la tabla de impresión «{CTB_POR_DEFECTO}». Debe estar en «{tmp_path}»." in m
    assert "Viene con el Exportador" in m and "exportador.carpeta_ctb" in m and '"estilo_impresion": null' in m
    (tmp_path / "ctb_erco_v2.CTB").write_bytes(b"x")  # Windows: sin importar mayúsculas
    assert falta_ctb(tmp_path, CTB_POR_DEFECTO) is None
    assert "No se encontró la carpeta de tablas del Exportador" in falta_ctb(None, CTB_POR_DEFECTO)
    assert f"Debe estar en «{tmp_path / 'no_esta'}»" in falta_ctb(tmp_path / "no_esta", CTB_POR_DEFECTO)


def test_la_configuracion_toma_la_carpeta_del_exportador(tmp_path):
    exe = _exe(tmp_path / ".venv")
    ctb = tmp_path.joinpath(".venv", "Lib", "site-packages", *SUB)
    ctb.mkdir(parents=True)
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "exportador": {
        "comando": exe.as_posix(), "trabajo": "t"}}), encoding="utf-8")
    c = leer_config_exportador(ruta)
    assert c.carpeta_ctb == ctb.resolve() and c.estilo_impresion == CTB_POR_DEFECTO


def test_el_servidor_no_arranca_sin_la_ctb(tmp_path, monkeypatch):
    """preparar_servidor para con el mensaje de qué falta y dónde (antes de abrir nada)."""
    exe = _exe(tmp_path / ".venv")
    tmp_path.joinpath(".venv", "Lib", "site-packages", *SUB).mkdir(parents=True)
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "exportador": {
        "comando": exe.as_posix(), "trabajo": "t"}}), encoding="utf-8")

    class Config:
        salida = tmp_path
        formato = tmp_path / "f.json"
    (tmp_path / "editor.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(cli, "leer_config_editor", lambda ruta: Config)
    monkeypatch.setattr(cli, "cargar_formato", lambda *a, **k: None)
    with pytest.raises(ValueError, match=f"Falta la tabla de impresión «{CTB_POR_DEFECTO}»"):
        cli.preparar_servidor(Namespace(config=ruta, puerto=0))
