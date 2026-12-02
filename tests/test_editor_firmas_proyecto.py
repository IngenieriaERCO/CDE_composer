"""Las personas de firmas/ (nada de ellas va en editor.html) y `editor --proyecto` (4.3b): proyecto.json se valida y se incrusta. Firmas
sintéticas generadas en tmp."""

import base64
import json

import pymupdf
import pytest

from componedor.cli import main
from componedor.datos_editor import construir_datos_editor
from componedor.editor_html import datos_incrustados
from componedor.firmas import personas_firmas
from conftest import ARIAL, crear_paquete_real, escribir_formato, requiere_arial, rotulo_a1


def _png(ruta, color=(10, 20, 120, 255)):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, color)
    pix.save(ruta)
    return ruta.read_bytes()


def test_personas_solo_nombres_validos_y_con_png(tmp_path):
    firmas = tmp_path / "firmas"
    _png(firmas / "Líber Álamo Peñón" / "firma.png")
    _png(firmas / "Mirta Peñaz" / "azul.png")  # sin firma.png, pero con un PNG: vale
    (firmas / "Sin Imagen").mkdir()
    (firmas / "Sin Imagen" / "leame.txt").write_text("x", encoding="utf-8")
    _png(firmas / "mal.nombre" / "firma.png")
    (firmas / "suelto.png").write_bytes(b"no es carpeta")
    personas, avisos = personas_firmas(firmas)
    assert [(p["nombre"], p["firma"]) for p in personas] == [
        ("Líber Álamo Peñón", True), ("Mirta Peñaz", True), ("Sin Imagen", False)]
    assert avisos == [
        "firmas: se omitió la carpeta 'mal.nombre' (el nombre solo admite letras, números, "
        "espacio, «_» y «-»)"]


def test_personas_carpeta_inexistente_o_vacia(tmp_path):
    assert personas_firmas(tmp_path / "no") == ([], [f"firmas: no se encontró la carpeta '{tmp_path / 'no'}'"])
    (tmp_path / "vacia").mkdir()
    assert personas_firmas(tmp_path / "vacia")[1] == [
        f"firmas: la carpeta '{tmp_path / 'vacia'}' no tiene carpetas de personas"]


@pytest.fixture
def entorno(tmp_path):
    ruta = escribir_formato(tmp_path / "formato.json", rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a")
    return tmp_path, ruta


@requiere_arial
def test_en_editor_html_no_va_nada_de_las_personas(entorno):
    """Con la carpeta de firmas configurada: ni nombres, ni matrículas, ni imágenes (Fase 14)."""
    tmp_path, formato = entorno
    imagen = _png(tmp_path / "firmas" / "Persona Uno" / "firma.png")
    (tmp_path / "firmas" / "Persona Uno" / "matricula.txt").write_text("99999-123 XYZ", encoding="utf-8")
    config = tmp_path / "c.json"
    config.write_text(json.dumps({"version": 1, "formato": formato.name, "editor": {
        "paquetes": "input", "salida": "editor", "firmas": "firmas"}}), encoding="utf-8")
    assert main(["editor", "--config", str(config), "--sobrescribir"]) == 0
    html = (tmp_path / "editor" / "editor.html").read_text(encoding="utf-8")
    assert "personas_firmas" not in datos_incrustados(html)["rotulo"]
    assert "Persona Uno" not in html and "99999-123" not in html
    assert base64.b64encode(imagen).decode("ascii") not in html
    assert str(tmp_path / "firmas") not in html and "carpeta_firmas" not in html
    assert [p.name for p in (tmp_path / "editor").iterdir()] == ["editor.html"]


@requiere_arial
def test_editor_sin_firmas_ni_proyecto_son_null(entorno):
    tmp_path, formato = entorno
    datos, _ = construir_datos_editor(tmp_path / "input", formato, tmp_path / "editor")
    assert datos["rotulo"]["proyecto"] is None


@requiere_arial
def test_editor_proyecto_se_valida_y_se_incrusta(entorno, capsys):
    tmp_path, formato = entorno
    proyecto = {"version": 1, "nombre": "PROYECTO FICTICIO", "disenador": "DISEÑO S.A.S.",
                "prefijo_no_plano": "ERCO-X-",
                "firmas": {"dibujo": {"nombre": "LANP", "matricula": "PRACTICANTE"}}}
    (tmp_path / "proyecto.json").write_text(json.dumps(proyecto), encoding="utf-8")
    assert main(["editor", str(tmp_path / "input"), "--formato", str(formato), "--salida",
                 str(tmp_path / "editor"), "--proyecto", str(tmp_path / "proyecto.json")]) == 0
    out = capsys.readouterr().out
    assert ("Proyecto «PROYECTO FICTICIO»: prellena un plano nuevo con disenador, "
            "prefijo_no_plano, firmas.dibujo.") in out
    html = (tmp_path / "editor" / "editor.html").read_text(encoding="utf-8")
    assert datos_incrustados(html)["rotulo"]["proyecto"] == proyecto

    (tmp_path / "proyecto.json").write_text(json.dumps({"version": 1, "revisr": "x"}), encoding="utf-8")
    assert main(["editor", str(tmp_path / "input"), "--formato", str(formato), "--salida",
                 str(tmp_path / "editor"), "--proyecto", str(tmp_path / "proyecto.json"),
                 "--sobrescribir"]) == 1
    err = capsys.readouterr().err
    assert "tiene 1 problema:\n- proyecto.revisr: campo no reconocido" in err
