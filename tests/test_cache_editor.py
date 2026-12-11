"""Caché del editor (cache_editor.py), con paquetes sintéticos: editor.html idéntico sin caché,
con caché fría y con caché caliente; un paquete que cambia se recalcula solo él; la fecha del
archivo no cuenta; una entrada corrupta se recalcula; si no se puede escribir, avisa y sigue."""

import json
import os

import pymupdf
import pytest

from componedor.cache_editor import VARIABLE_SIN_CACHE, CacheEditor
from componedor.cli import main
from componedor.editor_html import generar_editor
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato


@pytest.fixture
def entorno(tmp_path):
    escribir_formato(tmp_path / "formato.json",
                     plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"))
    crear_paquete_real(tmp_path / "input", "a")
    crear_paquete_real(tmp_path / "input", "b", sin_fondo=True)  # miniatura transparente
    crear_paquete_real(tmp_path / "input", "c", desplazar_dibujo_mm=(3.0, 0.0))  # rechazado
    return tmp_path


def _generar(entorno, cache=None) -> tuple[str, str | None]:
    ruta = generar_editor(entorno / "input", entorno / "formato.json", entorno / "editor",
                          sobrescribir=True, cache=cache)
    return ruta.read_text(encoding="utf-8"), (cache.guardar() if cache is not None else None)


def _con_cache(entorno) -> tuple[str, tuple[int, int]]:
    cache = CacheEditor(entorno / "cache")
    html, aviso = _generar(entorno, cache)
    assert aviso is None
    return html, cache.resumen()


def test_mismo_html_sin_cache_con_cache_fria_y_caliente(entorno):
    sin_cache, _ = _generar(entorno)
    fria, resumen_fria = _con_cache(entorno)
    caliente, resumen_caliente = _con_cache(entorno)
    assert resumen_fria == (0, 3) and resumen_caliente == (3, 0)
    assert fria == sin_cache and caliente == sin_cache
    assert len(list((entorno / "cache").glob("*.json"))) == 3
    assert not list((entorno / "cache").glob("*.tmp"))


def test_una_lectura_de_trazos_por_paquete_y_ninguna_con_cache(entorno, monkeypatch):
    leidas = []  # solo las de los PDF de los paquetes (la plantilla del rótulo también lee)
    original = pymupdf.Page.get_drawings
    entrada = str(entorno / "input")

    def contar(self, *a, **k):
        if (self.parent.name or "").startswith(entrada):
            leidas.append(self.parent.name)
        return original(self, *a, **k)

    monkeypatch.setattr(pymupdf.Page, "get_drawings", contar)
    _generar(entorno)
    assert len(leidas) == 3  # una por paquete (antes: 2 por aceptado + 1 del rechazado = 5)
    _con_cache(entorno)
    leidas.clear()
    _con_cache(entorno)
    assert leidas == []


def test_cambiar_un_paquete_recalcula_solo_ese(entorno):
    _con_cache(entorno)
    crear_paquete_real(entorno / "input", "b")  # otro PDF (ahora con fondo) y otro manifiesto
    html, resumen = _con_cache(entorno)
    assert resumen == (2, 1)
    assert html == _generar(entorno)[0]


def test_la_fecha_del_archivo_no_cuenta(entorno):
    _con_cache(entorno)
    for f in (entorno / "input").iterdir():
        os.utime(f, (1_000_000_000, 1_000_000_000))
    assert _con_cache(entorno)[1] == (3, 0)


def test_entrada_corrupta_se_recalcula(entorno):
    sin_cache, _ = _generar(entorno)
    _con_cache(entorno)
    rotas = 0
    for f in sorted((entorno / "cache").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("miniatura") and rotas == 0:
            f.write_text("{no es json", encoding="utf-8")  # el archivo entero
            rotas += 1
        elif d.get("miniatura"):
            d["miniatura"]["sha256"] = "0" * 64  # solo la miniatura
            f.write_text(json.dumps(d), encoding="utf-8")
    html, resumen = _con_cache(entorno)
    assert resumen == (1, 2) and html == sin_cache
    assert _con_cache(entorno)[1] == (3, 0)  # y quedaron bien escritas


def test_si_no_se_puede_escribir_avisa_y_sigue(entorno):
    (entorno / "cache").write_text("no soy una carpeta", encoding="utf-8")
    sin_cache, _ = _generar(entorno)
    html, aviso = _generar(entorno, CacheEditor(entorno / "cache"))
    assert html == sin_cache
    assert aviso.startswith("Aviso: no se pudo guardar la caché del editor") and "\n" not in aviso


def _config(entorno):
    ruta = entorno / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "formato.json",
                                "editor": {"paquetes": "input", "salida": "editor"}}), encoding="utf-8")
    return str(ruta)


def test_cli_cuenta_y_se_puede_apagar(entorno, capsys, monkeypatch):
    config = _config(entorno)
    monkeypatch.delenv(VARIABLE_SIN_CACHE, raising=False)
    assert main(["editor", "--config", config]) == 0
    assert "Caché del editor: 0 paquete(s) de la caché, 3 recalculado(s)." in capsys.readouterr().out
    assert len(list((entorno / "data" / "cache_editor").glob("*.json"))) == 3
    assert main(["editor", "--config", config, "--sobrescribir"]) == 0
    assert "Caché del editor: 3 paquete(s) de la caché, 0 recalculado(s)." in capsys.readouterr().out
    assert main(["editor", "--config", config, "--sobrescribir", "--sin-cache"]) == 0
    assert "Caché del editor: apagada" in capsys.readouterr().out
    monkeypatch.setenv(VARIABLE_SIN_CACHE, "1")
    assert main(["editor", "--config", config, "--sobrescribir"]) == 0
    assert "Caché del editor: apagada" in capsys.readouterr().out


def test_huella_del_codigo_estable_y_de_64_hex():
    from componedor.cache_editor import huella_codigo
    h = huella_codigo()
    assert h is not None and len(h) == 64 and int(h, 16) >= 0
    assert huella_codigo() == h


def test_si_cambia_el_codigo_la_cache_se_recalcula_sola(entorno, monkeypatch):
    from componedor import cache_editor
    sin_cache, _ = _generar(entorno)
    _, resumen = _con_cache(entorno)
    assert resumen == (0, 3)
    _, resumen = _con_cache(entorno)
    assert resumen == (3, 0)
    # Otro código (sin tocar archivos reales): ninguna entrada vieja sirve.
    monkeypatch.setattr(cache_editor, "huella_codigo", lambda: "otro-codigo")
    html, resumen = _con_cache(entorno)
    assert resumen == (0, 3) and html == sin_cache
    _, resumen = _con_cache(entorno)
    assert resumen == (3, 0)
    # Vuelve el código de antes: sus entradas siguen ahí.
    monkeypatch.undo()
    _, resumen = _con_cache(entorno)
    assert resumen == (3, 0)


def test_sin_huella_del_codigo_no_usa_la_cache(entorno, monkeypatch):
    from componedor import cache_editor
    sin_cache, _ = _generar(entorno)
    monkeypatch.setattr(cache_editor, "huella_codigo", lambda: None)
    html, resumen = _con_cache(entorno)
    assert resumen == (0, 3) and html == sin_cache
    assert not list((entorno / "cache").glob("*.json"))
