"""renombrar.reemplazar: el renombre final del PDF aguanta un «Acceso denegado» de un instante
(WinError 5/32, p. ej. el antivirus revisando el PDF recién escrito). Con un os.replace falso."""

import errno
import os
from pathlib import Path

import pytest

from componedor import componer, componer_proyecto, renombrar, temporal_local


def _momentaneo(winerror: int = 5) -> PermissionError:
    e = PermissionError(errno.EACCES, "Acceso denegado")
    e.winerror = winerror
    return e


@pytest.fixture
def esperas(monkeypatch):
    """Las esperas pedidas, sin esperar de verdad."""
    pedidas: list[float] = []
    monkeypatch.setattr(renombrar, "_esperar", pedidas.append)
    return pedidas


def _replace_que_falla(monkeypatch, errores: list[OSError]) -> list[tuple[str, str]]:
    """os.replace (y os.rename: sin pisar) que lanza `errores` en orden y después renombra de verdad. Devuelve los
    intentos."""
    intentos: list[tuple[str, str]] = []

    def falso(real):
        def renombra(origen, destino):
            intentos.append((Path(origen).name, Path(destino).name))
            if errores:
                raise errores.pop(0)
            return real(origen, destino)
        return renombra

    for nombre in ("replace", "rename"):
        monkeypatch.setattr(renombrar.os, nombre, falso(getattr(os, nombre)))
    return intentos


def _pdf(carpeta: Path, nombre: str = ".a.pdf.componiendo.pdf") -> Path:
    ruta = carpeta / nombre
    ruta.write_bytes(b"%PDF-1.7 sintetico")
    return ruta


@pytest.mark.parametrize("winerror", [5, 32])
def test_falla_dos_veces_y_despues_renombra(tmp_path, monkeypatch, esperas, winerror):
    intentos = _replace_que_falla(monkeypatch, [_momentaneo(winerror), _momentaneo(winerror)])
    origen = _pdf(tmp_path)
    renombrar.reemplazar(origen, tmp_path / "a.pdf")
    assert (tmp_path / "a.pdf").read_bytes() == b"%PDF-1.7 sintetico" and not origen.exists()
    assert len(intentos) == 3 and esperas == [0.1, 0.25]


def test_si_sigue_fallando_sale_el_mismo_error(tmp_path, monkeypatch, esperas):
    errores = [_momentaneo() for _ in range(10)]
    ultimo = errores[5]
    intentos = _replace_que_falla(monkeypatch, errores)
    origen = _pdf(tmp_path)
    with pytest.raises(PermissionError) as e:
        renombrar.reemplazar(origen, tmp_path / "a.pdf")
    assert e.value is ultimo  # el de Windows, tal cual (los mensajes de siempre no cambian)
    assert len(intentos) == 6 and esperas == [0.1, 0.25, 0.5, 1.0, 2.0]
    assert origen.exists() and not (tmp_path / "a.pdf").exists()


@pytest.mark.parametrize("error", [
    PermissionError(errno.EACCES, "Sin permiso"),  # sin WinError: no es el caso momentáneo
    FileNotFoundError(errno.ENOENT, "No existe"),
    OSError(errno.ENOSPC, "Sin espacio"),
], ids=["permiso_sin_winerror", "no_existe", "sin_espacio"])
def test_otros_errores_no_se_reintentan(tmp_path, monkeypatch, esperas, error):
    intentos = _replace_que_falla(monkeypatch, [error])
    with pytest.raises(OSError) as e:
        renombrar.reemplazar(_pdf(tmp_path), tmp_path / "a.pdf")
    assert e.value is error and len(intentos) == 1 and esperas == []


def test_otro_disco_no_se_reintenta(tmp_path, monkeypatch, esperas):
    e17 = OSError(errno.EXDEV, "Otra unidad")
    e17.winerror = 17
    intentos = _replace_que_falla(monkeypatch, [e17])
    with pytest.raises(OSError):
        renombrar.reemplazar(_pdf(tmp_path), tmp_path / "a.pdf")
    assert len(intentos) == 1 and esperas == []


def test_publicar_aguanta_un_acceso_denegado_momentaneo(tmp_path, monkeypatch, esperas):
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = _pdf(tmp_path / "local", "a.pdf")
    _replace_que_falla(monkeypatch, [_momentaneo(32)])
    temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert (tmp_path / "res" / "a.pdf").is_file() and not origen.exists() and esperas == [0.1]


def test_publicar_entre_discos_reintenta_el_renombre_del_parcial(tmp_path, monkeypatch, esperas):
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = _pdf(tmp_path / "local", "a.pdf")
    e17 = OSError(errno.EXDEV, "Otra unidad")
    e17.winerror = 17
    intentos = _replace_que_falla(monkeypatch, [e17, _momentaneo()])
    temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert intentos[-1] == (".a.pdf.parcial", "a.pdf") and len(intentos) == 3 and esperas == [0.1]
    assert [r.name for r in (tmp_path / "res").iterdir()] == ["a.pdf"] and not origen.exists()


@pytest.mark.skipif(os.name != "nt", reason="os.rename solo se niega a pisar en Windows")
def test_sin_pisar_no_toca_un_archivo_que_ya_existe(tmp_path, esperas):
    origen = _pdf(tmp_path)
    (tmp_path / "a.pdf").write_bytes(b"ajeno")
    with pytest.raises(FileExistsError):
        renombrar.reemplazar(origen, tmp_path / "a.pdf", pisar=False)
    assert (tmp_path / "a.pdf").read_bytes() == b"ajeno" and origen.exists() and esperas == []
    renombrar.reemplazar(origen, tmp_path / "b.pdf", pisar=False)
    assert (tmp_path / "b.pdf").is_file() and not origen.exists()


def test_publicar_si_sigue_bloqueado_conserva_el_pdf_local(tmp_path, monkeypatch, esperas):
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = _pdf(tmp_path / "local", "a.pdf")
    _replace_que_falla(monkeypatch, [_momentaneo(32) for _ in range(6)])
    with pytest.raises(PermissionError):
        temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert origen.exists() and not any((tmp_path / "res").iterdir())


def test_el_pdf_de_la_hoja_y_el_del_proyecto_usan_reemplazar():
    """Los dos renombres finales del motor pasan por renombrar.reemplazar (solo el renombre cambió)."""
    for modulo in (componer, componer_proyecto):
        assert modulo.reemplazar is renombrar.reemplazar
        assert "os.replace(" not in Path(modulo.__file__).read_text(encoding="utf-8")
