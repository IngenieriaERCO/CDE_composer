"""tools/armar_zip.py (F6): qué entra en el ZIP, requisitos.txt y la revisión que lo hace FALLAR. Sin red."""

import hashlib
import importlib.util
import json
import re
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("armar_zip", RAIZ / "tools" / "armar_zip.py")
AZ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AZ)

R = "Componedor_0.0.2"


def _zip(**archivos) -> dict[str, bytes]:
    """Entradas de un ZIP de mentira: {ruta: texto o bytes}, dentro de la carpeta raíz."""
    return {f"{R}/{k}": (v.encode("utf-8") if isinstance(v, str) else v) for k, v in archivos.items()}


def test_la_version_y_el_exportador_salen_del_pyproject():
    p = AZ.leer_proyecto()
    assert p["version"] == "0.0.2"
    assert p["exportador"] == "cde-exportador-vectorial==0.2.0"
    assert p["exportador_git"].startswith("cde-exportador-vectorial @ git+https://github.com/")
    assert "pymupdf>=1.24,<2" in p["dependencias"] and not any("pytest" in d for d in p["dependencias"])


@pytest.mark.parametrize("ruta, va", [
    ("Instalar.bat", True), ("src/componedor/cli.py", True), ("docs/editor.md", True),
    ("firmas/README.md", True), ("pyproject.toml", True),
    ("tests/test_cli.py", False), ("tools/armar_zip.py", False), ("vendor/README.md", False),
    ("CLAUDE.md", False), (".gitignore", False), (".gitattributes", False),
    ("docs/instalar_zip.md", False),  # va, pero como LEAME.md
    ("docs/desarrollo.md", False),  # la guía de desarrollo es solo del repositorio
    ("docs/estado_proyecto.md", False), ("docs/historial_proyecto.md", False),  # de desarrollo
    ("docs/un_documento_nuevo.md", False),  # un documento nuevo no entra hasta agregarlo a la lista
    ("src/componedor/__pycache__/cli.cpython-312.pyc", False), ("src/componedor.egg-info/PKG-INFO", False),
])
def test_que_archivos_del_repositorio_van(ruta, va):
    assert AZ.incluir(ruta) is va


def test_los_documentos_del_zip_salen_de_la_lista_permitida():
    assert AZ.DOCS_PERMITIDOS == {f"docs/{n}.md" for n in (
        "contrato_paquete", "editor", "formato_editor_datos", "formato_plano", "formato_proyecto",
        "servidor_editor")}
    assert all(AZ.incluir(d) for d in AZ.DOCS_PERMITIDOS)
    docs = {r for r in AZ.archivos_del_arbol() if r.startswith("docs/")}
    assert docs == {d for d in AZ.DOCS_PERMITIDOS if (AZ.RAIZ / d).is_file()}


def _enlaces(ruta: str) -> list[str]:
    """Los archivos que enlaza un .md (sin los de internet ni los de la misma página)."""
    texto = (AZ.RAIZ / ruta).read_text(encoding="utf-8")
    destinos = [m.split("#")[0] for m in re.findall(r"\]\(([^)\s]+)\)", texto)]
    return [d for d in destinos if d and "://" not in d]


def test_los_enlaces_de_las_guias_existen_y_en_el_zip_no_se_rompen():
    """En el repositorio existe todo lo que enlazan; en el ZIP, ningún documento enlaza algo que no va."""
    van = set(AZ.archivos_del_arbol())
    guias = ["README.md", "vendor/README.md", "docs/desarrollo.md", "docs/instalar_zip.md", *sorted(AZ.DOCS_PERMITIDOS)]
    for guia in guias:
        for destino in _enlaces(guia):
            ruta = ((AZ.RAIZ / guia).parent / destino).resolve()
            assert ruta.exists(), f"{guia} → {destino}"
            if guia in van and ruta.is_file():
                assert ruta.relative_to(AZ.RAIZ).as_posix() in van, f"{guia} → {destino} no va en el ZIP"
    assert _enlaces("docs/instalar_zip.md") == []  # en el ZIP es LEAME.md, en otra carpeta


def test_la_guia_de_usuario_es_solo_del_zip():
    texto = (AZ.RAIZ / "docs" / "instalar_zip.md").read_text(encoding="utf-8")
    assert not re.search(r"(?i)\bgit\b|github|\bclon|\bpip\b|powershell|https?://|sharepoint\.com|unblock-file", texto)
    for carpeta in ("firmas", "notas", "simbolos", "planos", "editor", "resultados", "data\\input"):
        assert f"| `{carpeta}` |" in texto, carpeta  # lo que hay que copiar al actualizar
    assert "versiones 13 y 14 necesitan el Componedor 0.0.2" in texto


def test_la_instalacion_no_quita_la_marca_de_descarga_de_windows():
    for bat in ("Instalar.bat", "Abrir editor.bat", "Componer.bat"):
        texto = (AZ.RAIZ / bat).read_text(encoding="utf-8").lower()
        assert "unblock-file" not in texto and "zone.identifier" not in texto, bat


def test_un_documento_fuera_de_la_lista_hace_fallar_la_revision():
    entradas = _zip(**{"docs/editor.md": "# Editor", "docs/historial_proyecto.md": "# Historial",
                       "docs/otro_nuevo.md": "# Nuevo"})
    problemas = AZ.revisar(entradas, [], R)
    assert len(problemas) == 2 and all("lista de documentos permitidos" in x for x in problemas)
    assert not any(x.startswith("docs/editor.md") for x in problemas)


def test_los_archivos_del_arbol_de_este_repositorio():
    rutas = AZ.archivos_del_arbol()
    assert {"Instalar.bat", "Abrir editor.bat", "Componer.bat", "componedor.json", "pyproject.toml",
            "plantillas/rotulo_A1_ERCO_v3.pdf", "src/componedor/lugar_instalacion.py"} <= set(rutas)
    assert not [r for r in rutas if r.startswith(("tests/", "tools/", "data/pruebas", "dist/"))]
    datos = [r for r in rutas if r.startswith(AZ.SOLO_README)]
    assert datos and all(r.endswith("/README.md") for r in datos)  # lo ignorado (datos de ERCO) nunca entra


def test_requisitos_de_los_nombres_de_los_wheels():
    assert AZ.nombre_y_version("Pillow-12.3.0-cp312-cp312-win_amd64.whl") == ("pillow", "12.3.0")
    assert AZ.nombre_y_version("pydantic_settings-2.15.0-py3-none-any.whl") == ("pydantic-settings", "2.15.0")
    texto = AZ.requisitos_txt(["zeta-1.0-py3-none-any.whl", "cde_exportador_vectorial-0.2.0-py3-none-any.whl"])
    assert texto.splitlines()[2:] == ["cde-exportador-vectorial==0.2.0", "zeta==1.0"]
    with pytest.raises(AZ.FalloArmado, match="dos versiones de zeta"):
        AZ.requisitos_txt(["zeta-1.0-py3-none-any.whl", "zeta-2.0-py3-none-any.whl"])
    with pytest.raises(ValueError):
        AZ.nombre_y_version("algo.tar.gz")


def test_el_instalador_de_python_se_comprueba():
    assert len(AZ.PYTHON_SHA256) == 64 and AZ.PYTHON_URL.startswith("https://www.python.org/ftp/python/3.12.")
    with pytest.raises(AZ.FalloArmado, match="no es el esperado"):
        AZ.comprobar_instalador(b"un instalador cambiado")


def test_un_zip_limpio_pasa():
    entradas = _zip(**{"Instalar.bat": "@echo off\r\n", "LEAME.md": "Copie a C:\\Users\\<su usuario>\\Componedor",
                       "firmas/README.md": "una carpeta por persona", f"instalador/{AZ.PYTHON_NOMBRE}": b"MZ",
                       "componedor.json": json.dumps({"sharepoint": {"cliente_id": "1", "tenant_id": "2",
                                                                     "permisos": []}}),
                       "src/componedor/integridad.py": 'motivo = "protegido con contraseña"'})
    assert AZ.revisar(entradas, [("UsuarioSintetico", "el usuario")], R) == []


@pytest.mark.parametrize("ruta, contenido, se_espera", [
    ("data/input/bloques/VIA.dxf", "0\nSECTION", "un archivo de CAD"),
    ("planos/obra.json", "{}", "solo va su README.md"),
    ("firmas/Persona Sintética/firma.png", b"\x89PNG", "solo va su README.md"),
    ("notas/generales/nota.txt", "texto", "solo va su README.md"),
    ("resultados/plano.pdf", b"%PDF", "solo va su README.md"),
    ("simbolos/indice.json", "{}", "solo va su README.md"),
    (".git/config", "[core]", ".git, .venv, tests"),
    (".venv/Scripts/python.exe", b"MZ", ".git, .venv, tests"),
    ("tests/test_x.py", "x = 1", ".git, .venv, tests"),
    ("componedor.local.json", "{}", "los ajustes de un equipo"),
    ("wheels/algo.exe", b"MZ", "el único .exe"),
    ("docs/guia.md", "ver C:\\Users\\UsuarioSintetico\\Documentos", "el usuario de este equipo"),
    ("docs/otra.md", "en C:\\Users\\Fulano\\Planos", "una ruta C:\\Users"),
    ("src/componedor/x.py", 'client_secret = "abc"', "un client_secret"),
    ("src/componedor/y.py", "-----BEGIN RSA PRIVATE KEY-----", "una clave privada"),
    ("src/componedor/z.json", '{"refresh_token": "' + "a" * 30 + '"}', "un token"),
    ("src/componedor/w.md", "https://ejemplo.sharepoint.com/x?share=AbCdEfGh123", "«share»"),
    ("docs/Persona Sintética.md", "nada", "un nombre de persona"),
    ("componedor.json", json.dumps({"sharepoint": {"cliente_id": "1", "secreto_cliente": "x"}}), "secreto_cliente"),
])
def test_lo_que_no_debe_ir_hace_fallar(ruta, contenido, se_espera):
    prohibidos = [("UsuarioSintetico", "el usuario de este equipo"), ("Persona Sintética", "un nombre de persona")]
    problemas = AZ.revisar(_zip(**{ruta: contenido}), prohibidos, R)
    assert any(se_espera in p for p in problemas), problemas


def test_fuera_de_la_carpeta_raiz_falla():
    assert AZ.revisar({"suelto.txt": b"x"}, [], R) == [f"suelto.txt: fuera de la carpeta {R}/"]


def test_los_datos_de_este_equipo_que_se_buscan(tmp_path, monkeypatch):
    (tmp_path / "firmas" / "Persona Sintética").mkdir(parents=True)
    (tmp_path / "firmas" / "README.md").write_text("x", encoding="utf-8")
    monkeypatch.setenv("USERNAME", "UsuarioSintetico")
    monkeypatch.setenv("OneDriveCommercial", str(tmp_path / "OneDrive - Empresa Sintética"))
    datos = dict(AZ.datos_de_este_equipo(tmp_path))
    assert datos["UsuarioSintetico"] == "el usuario de Windows de este equipo"
    assert datos["OneDrive - Empresa Sintética"] == "la carpeta de OneDrive de la empresa"
    assert datos["Persona Sintética"] == "un nombre de persona de firmas/"
    assert "README.md" not in datos


def test_escribir_zip_y_leerlo(tmp_path):
    carpeta = tmp_path / "armado"
    (carpeta / "wheels").mkdir(parents=True)
    (carpeta / "Instalar.bat").write_bytes(b"@echo off\r\n")
    (carpeta / "wheels" / "requisitos.txt").write_text("x==1\n", encoding="utf-8", newline="\n")
    entradas = AZ.escribir_zip(carpeta, tmp_path / f"{R}.zip", R)
    assert entradas == {f"{R}/Instalar.bat": b"@echo off\r\n", f"{R}/wheels/requisitos.txt": b"x==1\n"}
    with zipfile.ZipFile(tmp_path / f"{R}.zip.parcial") as z:  # armar() lo renombra solo si pasa la revisión
        assert hashlib.sha256(z.read(f"{R}/Instalar.bat")).hexdigest()
