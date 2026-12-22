"""lugar_instalacion: Instalar.bat no instala en una carpeta sincronizada con OneDrive ni en una ruta muy larga."""

import subprocess
import sys
from pathlib import Path

from componedor import carpeta_sincronizada, lugar_instalacion

SRC = Path(lugar_instalacion.__file__).resolve().parents[1]


def _sin_onedrive(monkeypatch, puntos=()):
    """Sin OneDrive en este equipo (salvo `puntos`), y con un .venv poco hondo: la carpeta temporal de pytest ya es
    larga."""
    monkeypatch.setattr(lugar_instalacion, "MAS_HONDO", 40)
    monkeypatch.setattr(carpeta_sincronizada, "_del_registro", lambda: [str(p) for p in puntos])
    for v in carpeta_sincronizada.VARIABLES:
        monkeypatch.delenv(v, raising=False)


def test_una_carpeta_normal_sirve(tmp_path, monkeypatch, capsys):
    _sin_onedrive(monkeypatch)
    carpeta = tmp_path / "Prueba Ñandú" / "Componedor 0.0.1"
    carpeta.mkdir(parents=True)
    assert lugar_instalacion.problemas(carpeta) == []
    assert lugar_instalacion.main([str(carpeta)]) == 0 and capsys.readouterr().out == ""


def test_sincronizada_con_onedrive_no_sirve(tmp_path, monkeypatch, capsys):
    raiz = tmp_path / "OneDrive - Empresa Sintética"
    (raiz / "Documentos" / "Componedor").mkdir(parents=True)
    _sin_onedrive(monkeypatch)
    monkeypatch.setenv("OneDriveCommercial", str(raiz))
    (motivo,) = lugar_instalacion.problemas(raiz / "Documentos" / "Componedor")
    assert "sincronizada con OneDrive" in motivo and "C:\\Users\\<su usuario>\\Componedor" in motivo
    assert lugar_instalacion.main([str(raiz / "Documentos" / "Componedor")]) == 1
    assert capsys.readouterr().out.startswith("NO SE PUEDE INSTALAR AQUÍ: La carpeta está sincronizada")
    # Una biblioteca de SharePoint sincronizada (registro), también.
    _sin_onedrive(monkeypatch, [tmp_path / "Biblioteca"])
    assert lugar_instalacion.problemas(tmp_path / "Biblioteca" / "Componedor")


def test_ruta_muy_larga_no_sirve(tmp_path, monkeypatch):
    _sin_onedrive(monkeypatch)
    sobra = lugar_instalacion.largo_maximo() - len(str(tmp_path.resolve())) - 1
    justa = tmp_path / ("a" * sobra)
    assert len(str(justa.resolve())) == lugar_instalacion.largo_maximo()
    assert lugar_instalacion.problemas(justa) == []
    (motivo,) = lugar_instalacion.problemas(tmp_path / ("a" * (sobra + 1)))
    assert f"el máximo es {lugar_instalacion.largo_maximo()}" in motivo


def test_las_dos_cosas_a_la_vez(tmp_path, monkeypatch):
    _sin_onedrive(monkeypatch, [tmp_path])
    assert len(lugar_instalacion.problemas(tmp_path / ("b" * 300))) == 2


def test_se_corre_con_el_python_de_base_sin_nada_instalado(tmp_path):
    # Instalar.bat lo corre antes de crear el .venv: solo la biblioteca estándar, con src/ en PYTHONPATH.
    codigo = ("import sys; sys.path.insert(0, sys.argv[1]); from componedor import lugar_instalacion; "
              "print(sorted(m for m in sys.modules if m.split('.')[0] not in sys.stdlib_module_names "
              "and m != '__main__'))")
    r = subprocess.run([sys.executable, "-I", "-c", codigo, str(SRC)], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == "['componedor', 'componedor.carpeta_sincronizada', 'componedor.lugar_instalacion']"


def test_sin_argumentos(capsys):
    assert lugar_instalacion.main([]) == 2
