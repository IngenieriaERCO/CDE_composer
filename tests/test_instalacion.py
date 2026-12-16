"""Carpetas del repositorio con su README, ajustes locales (componedor.local.json) y el comando
«revisar-instalacion» (solo lee). Todo en carpetas temporales."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato

from componedor.cli import main
from componedor.configuracion import ConfigInvalida, leer_config_exportador, ruta_local
from componedor.editor_html import generar_editor
from componedor.instalacion import AVISO, FALTA, OK, hay_faltas, revisar

RAIZ = Path(__file__).parent.parent
CARPETAS = ["plantillas", "simbolos/biblioteca", "firmas", "notas", "planos", "editor", "resultados",
            "_para_borrar", "data", "data/input", "data/input/dxf", "data/input/bloques",
            "data/input/ortofotos", "data/input/localizacion", "data/input/tablas",
            "data/cache_exportador"]


def _equipo(tmp_path, plantilla=True, exportador=None):
    """Una instalación mínima: formato con plantilla, carpetas y componedor.json."""
    for c in ("plantillas", "formatos"):
        (tmp_path / c).mkdir()
    rotulo = crear_plantilla_sintetica(tmp_path / "plantillas" / "rotulo.pdf") if plantilla else (
        tmp_path / "plantillas" / "rotulo.pdf")
    escribir_formato(tmp_path / "formatos" / "f.json", plantilla=str(rotulo))
    crear_paquete_real(tmp_path / "data" / "input", "a")
    for c in ("notas", "firmas"):
        (tmp_path / c).mkdir()
    datos = {"version": 1, "formato": "formatos/f.json",
             "editor": {"paquetes": "data/input", "salida": "editor", "notas": "notas", "firmas": "firmas"},
             "componer": {"resultados": "resultados"}}
    if exportador:
        datos["exportador"] = exportador
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def _niveles(lineas):
    return {x.nivel for x in lineas}


# --- las carpetas del repositorio ---------------------------------------------------------------

@pytest.mark.parametrize("carpeta", CARPETAS)
def test_cada_carpeta_trae_su_readme(carpeta):
    texto = (RAIZ / carpeta / "README.md").read_text(encoding="utf-8")
    assert texto.startswith("# ") and ("no va a git" in texto or "no van a git" in texto)


@pytest.mark.skipif(shutil.which("git") is None, reason="git no está instalado")
def test_git_ignora_el_contenido_pero_no_el_readme():
    dentro = [f"{c}/README.md" for c in CARPETAS] + ["formatos/A1_ERCO.json",
                                                    "plantillas/rotulo_A1_ERCO_v3.pdf"]
    fuera = ["firmas/Ana/matricula.txt", "firmas/Ana/firma.png", "notas/x.txt", "planos/p.json",
             "editor/editor.html", "resultados/p.pdf", "_para_borrar/x/y.pdf", "plantillas/r.pdf", "plantillas/rotulo_A1_ERCO_v2.pdf",
             "simbolos/indice.json", "simbolos/biblioteca/corte.pdf", "simbolos/viejo.pdf", "data/input/a.pdf",
             "data/input/dxf/D/a.manifest.json", "data/input/bloques/b.dxf", "data/cache_exportador/x.log",
             "data/pruebas/README.md", "data/verificacion/README.md", "data/x.json",
             "componedor.local.json"]
    r = subprocess.run(["git", "check-ignore", "--no-index", *dentro, *fuera], cwd=RAIZ,
                       capture_output=True, text=True, encoding="utf-8", check=False)
    ignorados = set(r.stdout.split("\n")) - {""}
    assert ignorados == set(fuera)


def test_el_editor_no_cuenta_el_readme_como_contenido(tmp_path):
    ruta = _equipo(tmp_path)
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "README.md").write_text("# Editor\n", encoding="utf-8")
    html = generar_editor(tmp_path / "data/input", tmp_path / "formatos/f.json", tmp_path / "editor")
    assert html.is_file() and (tmp_path / "editor" / "README.md").read_text(encoding="utf-8") == "# Editor\n"
    (tmp_path / "editor" / "plano.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError):  # otro archivo sí cuenta
        generar_editor(tmp_path / "data/input", tmp_path / "formatos/f.json", tmp_path / "editor")
    assert ruta.is_file()


# --- componedor.local.json --------------------------------------------------------------------

def test_los_ajustes_locales_se_mezclan_encima(tmp_path):
    ruta = _equipo(tmp_path, exportador={"comando": "cde-exporter", "trabajo": "data/cache",
                                         "carpeta_ctb": "../mis_ctb", "margen_mm": 5})
    assert leer_config_exportador(ruta).carpeta_ctb == tmp_path / "../mis_ctb"
    assert ruta_local(ruta) == tmp_path / "componedor.local.json"
    ruta_local(ruta).write_text(json.dumps({"exportador": {"carpeta_ctb": "../Otro/ctb"}}), encoding="utf-8")
    x = leer_config_exportador(ruta)
    assert x.carpeta_ctb == tmp_path / "../Otro/ctb" and x.comando == ("cde-exporter",) and x.margen_mm == 5


@pytest.mark.parametrize("contenido, texto", [
    ("{", "no es un JSON válido"), ("[]", "objeto"), ('{"version": 2}', "version"),
    ('{"exportador": {"otra": 1}}', "clave desconocida"),
])
def test_ajustes_locales_que_no_valen(tmp_path, contenido, texto):
    ruta = _equipo(tmp_path, exportador={"comando": "x", "trabajo": "t"})
    ruta_local(ruta).write_text(contenido, encoding="utf-8")
    with pytest.raises(ConfigInvalida, match=texto):
        leer_config_exportador(ruta)


def test_el_componedor_json_del_repositorio_es_generico():
    datos = json.loads((RAIZ / "componedor.json").read_text(encoding="utf-8"))
    # La CTB sale del Exportador instalado: sin carpeta_ctb y con la oficial de ERCO.
    assert "carpeta_ctb" not in datos["exportador"]
    assert "comando" not in datos["exportador"]  # F4: el Exportador del mismo Python (vendor/README.md)
    assert datos["exportador"]["estilo_impresion"] == "CTB_ERCO_V2.ctb"


# --- revisar-instalacion ---------------------------------------------------------------------

def test_todo_listo(tmp_path):
    lineas = revisar(_equipo(tmp_path))
    assert not hay_faltas(lineas) and FALTA not in _niveles(lineas)
    assert any("sin «Agregar bloque»" in x.texto for x in lineas if x.nivel == AVISO)


def test_sin_plantilla_ni_carpetas_dice_que_falta(tmp_path):
    ruta = _equipo(tmp_path, plantilla=False)
    shutil.rmtree(tmp_path / "notas")
    faltas = [x.texto for x in revisar(ruta) if x.nivel == FALTA]
    assert len(faltas) == 2
    assert "Plantilla del rótulo: falta" in faltas[0] and "rotulo.pdf" in faltas[0]
    assert "no existe la carpeta notas" in faltas[1]


def test_sin_exportador_la_ctb_no_se_revisa(tmp_path):
    ruta = _equipo(tmp_path, exportador={"comando": "no-existe-este-exportador", "trabajo": "t"})
    lineas = revisar(ruta)
    assert any(x.nivel == AVISO and "no se encontró «no-existe-este-exportador»" in x.texto
               and "componedor.local.json" in x.texto for x in lineas)
    assert not any(x.texto.startswith("Estilo de impresión") for x in lineas)


def _exportador_falso(tmp_path):
    """Un Exportador instalado en su .venv, con la CTB dentro de su paquete."""
    exe = tmp_path / "CDE_Extractor" / ".venv" / "Scripts" / "cde-exporter.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"x")
    ctb = tmp_path / "CDE_Extractor" / ".venv" / "Lib" / "site-packages" / "cde_exporter" / "cad" / "ctb"
    ctb.mkdir(parents=True)
    return exe, ctb


def test_sin_la_ctb_por_defecto_no_se_abre(tmp_path):
    exe, ctb = _exportador_falso(tmp_path)
    ruta = _equipo(tmp_path, exportador={"comando": exe.as_posix(), "trabajo": "t"})
    (falta,) = [x for x in revisar(ruta) if x.texto.startswith("Estilo de impresión")]
    assert falta.nivel == FALTA
    assert "Falta la tabla de impresión «CTB_ERCO_V2.ctb»" in falta.texto and str(ctb) in falta.texto
    (ctb / "CTB_ERCO_V2.ctb").write_bytes(b"x")
    (ok,) = [x for x in revisar(ruta) if x.texto.startswith("Estilo de impresión")]
    assert ok.nivel == OK and "CTB_ERCO_V2.ctb" in ok.texto
    # Con null, sin CTB a propósito: no hace falta ninguna tabla.
    ruta_local(ruta).write_text(json.dumps({"exportador": {"estilo_impresion": None}}), encoding="utf-8")
    (ctb / "CTB_ERCO_V2.ctb").unlink()
    (ok,) = [x for x in revisar(ruta) if x.texto.startswith("Estilo de impresión")]
    assert ok.nivel == OK and "sin CTB" in ok.texto


def test_carpeta_ctb_propia_manda(tmp_path):
    exe, _ = _exportador_falso(tmp_path)
    ruta = _equipo(tmp_path, exportador={"comando": exe.as_posix(), "trabajo": "t", "carpeta_ctb": "mis_ctb",
                                         "estilo_impresion": "x.ctb"})
    (falta,) = [x for x in revisar(ruta) if x.texto.startswith("Estilo de impresión")]
    assert falta.nivel == FALTA and "«x.ctb»" in falta.texto and "mis_ctb" in falta.texto
    (tmp_path / "mis_ctb").mkdir()
    (tmp_path / "mis_ctb" / "X.CTB").write_bytes(b"x")  # sin importar mayúsculas
    assert [x.nivel for x in revisar(ruta) if x.texto.startswith("Estilo de impresión")] == [OK]


def test_no_crea_ni_toca_nada(tmp_path):
    ruta = _equipo(tmp_path, plantilla=False)
    antes = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    revisar(ruta)
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == antes


def test_comando(tmp_path, capsys):
    ruta = _equipo(tmp_path)
    assert main(["revisar-instalacion", "--config", str(ruta)]) == 0
    assert "Todo listo para abrir el editor" in capsys.readouterr().out
    (tmp_path / "plantillas" / "rotulo.pdf").unlink()
    assert main(["revisar-instalacion", "--config", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "FALTA" in salida and "el editor no puede abrir" in salida
    assert main(["revisar-instalacion", "--config", str(tmp_path / "no.json")]) == 1
    assert "No se encontró el archivo de configuración" in capsys.readouterr().out


def test_sin_exportador_dice_como_conectarlo(tmp_path):
    equipo = tmp_path / "Componedor"
    equipo.mkdir()
    ruta = _equipo(equipo, exportador={"comando": "C:/no/existe/cde-exporter.exe", "trabajo": "t"})
    (aviso,) = [x.texto for x in revisar(ruta) if x.texto.startswith("Exportador")]
    assert "no existe «C:/no/existe/cde-exporter.exe», la ruta configurada" in aviso
    assert "Busque cde-exporter.exe" in aviso and "componedor.local.json" in aviso and "3. Vuelva" in aviso
    # Si está en una carpeta vecina, lo dice y da el JSON listo para copiar.
    exe = tmp_path / "Mi Exportador" / ".venv" / "Scripts" / "cde-exporter.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"x")
    (aviso,) = [x.texto for x in revisar(ruta) if x.texto.startswith("Exportador")]
    assert f"Lo encontré en {exe}" in aviso
    linea = [r for r in aviso.split("\n") if r.strip().startswith("{")][0]
    assert json.loads(linea) == {"exportador": {"comando": exe.as_posix()}}
    # Con esa línea en componedor.local.json, funciona: es otro Exportador (aviso: su versión no se revisa).
    ruta_local(ruta).write_text(linea, encoding="utf-8")
    (otro,) = [x for x in revisar(ruta) if x.texto.startswith("Exportador")]
    assert otro.nivel == AVISO and "se usa otro" in otro.texto


def test_el_exportador_que_no_esta_en_el_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "vacio"))
    ruta = _equipo(tmp_path, exportador={"comando": "cde-exporter", "trabajo": "t"})
    (aviso,) = [x.texto for x in revisar(ruta) if x.texto.startswith("Exportador")]
    assert "no se encontró «cde-exporter» (no está en el PATH de Windows)" in aviso


def test_tablas_sin_carpeta_o_sin_letra_son_avisos(tmp_path):
    ruta = _equipo(tmp_path)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["carpeta_tablas"] = "data/input/tablas"
    datos["tablas"] = {"fuentes": {"negrita": "no_esta.ttf"}}
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    avisos = [x.texto for x in revisar(ruta) if x.nivel == AVISO]
    assert any("no existe la carpeta data" in a and "Agregar tabla" in a for a in avisos)
    assert any("Letra de las tablas: falta" in a and "no_esta.ttf" in a for a in avisos)
    (tmp_path / "data" / "input" / "tablas").mkdir(parents=True)
    assert any(x.nivel == OK and x.texto.startswith("Tablas de Excel") for x in revisar(ruta))
