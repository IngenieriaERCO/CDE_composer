"""La copia del plano de antes de la versión 12 (copias_plano.py, F5 R1b-5): fuera de la carpeta del plano, en
%LOCALAPPDATA%, sin preguntar, y solo las últimas 5 de cada plano. Datos inventados."""

import os

import pytest

from componedor import copias_plano as cp


def test_por_defecto_va_a_la_carpeta_local_del_componedor(monkeypatch):
    monkeypatch.undo()  # sin el cambio de conftest: la de verdad (no se escribe nada)
    monkeypatch.setenv("LOCALAPPDATA", "C:/Ejemplo/AppData/Local")
    assert cp.carpeta_copias().as_posix() == "C:/Ejemplo/AppData/Local/Componedor/copias"


def test_guarda_el_texto_original_con_la_fecha(tmp_path):
    r = cp.guardar_copia("Obra Sintética.json", '{"version": 11}\r\n', tmp_path, ahora=0)
    (copia,) = tmp_path.iterdir()
    assert r["archivo"] == copia.name and copia.name.startswith("Obra Sintética.antes_v12.")
    assert copia.suffix == ".bak" and copia.read_bytes() == b'{"version": 11}\r\n'  # tal cual
    assert cp.guardar_copia("Obra Sintética.json", "{}", tmp_path, ahora=0)["archivo"].endswith("_2.bak")


def test_al_pasar_a_la_13_lleva_su_nombre_y_se_poda_aparte(tmp_path):
    cp.guardar_copia("Obra.json", '{"version": 11}', tmp_path)
    for i in range(7):
        r = cp.guardar_copia("Obra.json", '{"version": 12}', tmp_path, ahora=1_700_000_000 + i * 60, version=13)
    assert r["archivo"].startswith("Obra.antes_v13.")
    assert len(list(tmp_path.glob("*.antes_v13.*"))) == 5 and len(list(tmp_path.glob("*.antes_v12.*"))) == 1
    for mala in (11, 14, True, "13", None):
        with pytest.raises(cp.CopiaInvalida):
            cp.guardar_copia("Obra.json", "{}", tmp_path, version=mala)


def test_va_a_la_carpeta_de_copias_por_defecto():
    r = cp.guardar_copia("Obra.json", "{}")
    assert (cp.carpeta_copias() / r["archivo"]).is_file()


def test_deja_solo_las_ultimas_5_de_cada_plano(tmp_path):
    for i in range(7):
        cp.guardar_copia("Obra.json", f'{{"n": {i}}}', tmp_path, ahora=1_700_000_000 + i * 60)
        ultima = max(tmp_path.iterdir(), key=lambda r: r.name)
        os.utime(ultima, (1_700_000_000 + i * 60,) * 2)
    cp.guardar_copia("Otra.json", "{}", tmp_path)
    obra = sorted(r.read_text(encoding="utf-8") for r in tmp_path.glob("Obra.antes_v12.*.bak"))
    assert obra == [f'{{"n": {i}}}' for i in range(2, 7)]
    assert len(list(tmp_path.glob("Otra.antes_v12.*.bak"))) == 1  # las de otro plano no se tocan


@pytest.mark.parametrize("nombre, base", [
    ("C:\\\\x\\\\Obra.json", "Obra"), ("../Obra.json", "Obra"), ('Ob<r>a?.json', "Ob_r_a_"), ("Obra", "Obra"),
])
def test_el_nombre_se_limpia(nombre, base):
    assert cp.base_del_nombre(nombre) == base


@pytest.mark.parametrize("nombre, texto", [(None, "{}"), ("..", "{}"), ("Obra.json", ""), ("Obra.json", None)])
def test_lo_que_no_vale(tmp_path, nombre, texto):
    with pytest.raises(cp.CopiaInvalida):
        cp.guardar_copia(nombre, texto, tmp_path)


def test_por_http_y_limite_de_5_mb(tmp_path):
    """La ruta del servidor: guarda la copia; un pedido que no vale es 400 (sin rutas del equipo)."""
    import json

    from test_servidor import pedido

    from componedor.aplicacion_editor import AplicacionEditor
    from componedor.servidor import (
        LIMITE_PLANO,
        ServidorEditor,
        limite_cuerpo,
        ruta_conocida,
    )

    assert ruta_conocida("POST", "/api/plano/copia_v12") and limite_cuerpo("/api/plano/copia_v12") == LIMITE_PLANO
    assert ruta_conocida("POST", "/api/sharepoint/preparar")
    assert limite_cuerpo("/api/sharepoint/preparar") == LIMITE_PLANO
    (tmp_path / "editor.html").write_text("<html></html>", encoding="utf-8")
    from conftest import ZONA_A1

    app = AplicacionEditor(tmp_path / "editor.html", ZONA_A1, None)
    s = ServidorEditor(app)
    s.iniciar()
    try:
        estado, datos = pedido(s, "POST", "/api/plano/copia_v12",
                               cuerpo=json.dumps({"nombre": "Obra.json", "texto": '{"version": 11}'}).encode())
        assert estado == 200 and (cp.carpeta_copias() / datos["archivo"]).is_file()
        estado = pedido(s, "POST", "/api/plano/copia_v12", cuerpo=b'{"nombre": "Obra.json"}')[0]
        assert estado == 400
    finally:
        s.detener()
        app.cerrar()
