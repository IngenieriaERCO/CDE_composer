"""«DXF cambiado» (F2, etapa 2): revisar_dxf.py y su ruta. Datos sintéticos: «DXF» de texto y manifiestos
mínimos con `source`. Nada se descarga, se cambia ni se exporta."""

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from componedor import revisar_dxf as rd
from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.bloque_archivo import BibliotecaBloques
from componedor.servidor import LIMITE_PLANO, limite_cuerpo, ruta_conocida


def sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def escribir(ruta: Path, datos: bytes) -> Path:
    """Escribe y, si ya existía, le pone una fecha posterior: dos escrituras en el mismo milisegundo pueden
    dejar la misma fecha en Windows y la caché del SHA-256 (ruta, tamaño y fecha) no vería el cambio. En el
    uso real entre un cálculo y el cambio siguiente pasa más tiempo."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    antes = ruta.stat().st_mtime_ns if ruta.exists() else None
    ruta.write_bytes(datos)
    if antes is not None and ruta.stat().st_mtime_ns <= antes:
        os.utime(ruta, ns=(ruta.stat().st_atime_ns, antes + 10**7))
    return ruta


def paquete(obra: Path, carpeta: str, nombre: str, dxf: str, contenido: bytes, **fuente) -> str:
    """Un manifiesto mínimo en paquetes/<carpeta>/ que dice de qué DXF salió. Su ruta, relativa a editor/."""
    m = escribir(obra / "paquetes" / carpeta / f"{nombre}.manifest.json", json.dumps({
        "source": {"dxf_name": dxf, "dxf_sha256": sha(contenido), "dxf_bytes": len(contenido), **fuente}}).encode())
    return "../" + m.relative_to(obra).as_posix()


@pytest.fixture
def obra(tmp_path):
    (tmp_path / "editor").mkdir()
    return tmp_path


def revisor(obra, bloques=True):
    biblioteca = BibliotecaBloques(obra / "bloques") if bloques else None
    return rd.RevisorDxf(obra / "editor", biblioteca.carpeta if biblioteca else None,
                         biblioteca.nombre_carpeta if biblioteca else None)


# --- la comparación -------------------------------------------------------------------------------

def test_tamano_distinto_es_cambiado_sin_leer_el_contenido(tmp_path):
    ruta = escribir(tmp_path / "A.dxf", b"version nueva, mas larga")
    leidos = []
    estado, motivo = rd.comparar(ruta, 5, sha(b"vieja"), lambda r, e: leidos.append(r) or "x")
    assert (estado, leidos) == (rd.CAMBIADO, []) and "5 → 24 bytes" in motivo


def test_mismo_tamano_compara_el_sha256(tmp_path):
    ruta = escribir(tmp_path / "A.dxf", b"BBBB")
    h = rd.Huellas()
    assert rd.comparar(ruta, 4, sha(b"AAAA"), h.sha256) == (rd.CAMBIADO, "el contenido cambió (el SHA-256 es otro)")
    assert rd.comparar(ruta, 4, sha(b"BBBB"), h.sha256) == (rd.IGUAL, None)
    assert rd.comparar(ruta, None, sha(b"BBBB"), h.sha256) == (rd.IGUAL, None)  # plano sin «bytes»


def test_solo_en_la_nube_no_se_lee(tmp_path, monkeypatch):
    ruta = escribir(tmp_path / "A.dxf", b"AAAA")
    monkeypatch.setattr(rd, "solo_en_la_nube", lambda estado: True)

    def no_leer(r, e):
        raise AssertionError("no debe abrir un archivo que está solo en la nube")

    estado, motivo = rd.comparar(ruta, 4, sha(b"AAAA"), no_leer)
    assert estado == rd.NO_VERIFICADO and "solo en la nube" in motivo
    # Pero si el tamaño ya es otro, está cambiado (el tamaño se sabe sin descargar).
    assert rd.comparar(ruta, 9, sha(b"AAAA"), no_leer)[0] == rd.CAMBIADO


def test_atributos_de_la_nube():
    assert not rd.solo_en_la_nube(SimpleNamespace(st_file_attributes=0x20))  # ARCHIVE: en el disco
    for atributo in (0x1000, 0x40000, 0x400000):  # OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS
        assert rd.solo_en_la_nube(SimpleNamespace(st_file_attributes=0x20 | atributo))
    assert not rd.solo_en_la_nube(SimpleNamespace())  # fuera de Windows


def test_la_cache_del_sha256_es_por_ruta_tamano_y_fecha(tmp_path, monkeypatch):
    ruta = escribir(tmp_path / "A.dxf", b"AAAA")
    lecturas = []
    real = rd.hashlib.file_digest
    monkeypatch.setattr(rd.hashlib, "file_digest", lambda f, alg: lecturas.append(1) or real(f, alg))
    h = rd.Huellas()
    assert h.sha256(ruta) == h.sha256(ruta) == sha(b"AAAA") and len(lecturas) == 1
    ruta.write_bytes(b"BBBBB")  # otro tamaño: se vuelve a leer
    assert h.sha256(ruta) == sha(b"BBBBB") and len(lecturas) == 2
    os.utime(ruta, ns=(ruta.stat().st_atime_ns, ruta.stat().st_mtime_ns + 10**9))  # otra fecha: también
    assert h.sha256(ruta) == sha(b"BBBBB") and len(lecturas) == 3


# --- de dónde salió cada detalle ------------------------------------------------------------------

def test_origenes_de_exportados_pendientes_y_zonas(obra):
    m = paquete(obra, "A", "A_1-20", "A.dxf", b"AAAA")
    viejo = escribir(obra / "input" / "v.manifest.json", json.dumps({"pdf": {}}).encode())  # sin «source»
    datos = {"version": 11, "dxf": [{"id": "d1", "archivo": "../bloques/B.dxf", "sha256": sha(b"BB"), "bytes": 2}],
             "hojas": [{"nombre": "Planta", "detalles": [{"id": "A", "manifiesto": m},
                                                        {"id": "v", "manifiesto": "../input/v.manifest.json"},
                                                        {"id": "P", "origen": {"dxf": "d1"}}]},
                       {"nombre": "Cortes", "detalles": [{"id": "A2", "manifiesto": m}],
                        "zonas": [{"dxf": "d1", "nombre": "Zona_B"}, {"dxf": "nada", "nombre": "Z"}]}]}
    assert viejo.is_file()
    o = {x.nombre: x for x in rd.origenes(datos, obra / "editor")}
    assert set(o) == {"A.dxf", "B.dxf"}
    assert o["A.dxf"].carpeta_paquete == "A" and o["A.dxf"].bytes == 4 and o["A.dxf"].archivo is None
    assert o["A.dxf"].detalles == [{"hoja": 0, "nombre_hoja": "Planta", "id": "A"},
                                   {"hoja": 1, "nombre_hoja": "Cortes", "id": "A2"}]
    assert o["B.dxf"].archivo == obra / "editor" / "../bloques/B.dxf"
    assert [d["id"] for d in o["B.dxf"].detalles] == ["P", "Zona_B"]


def test_origenes_de_un_plano_de_una_hoja_con_zonas_en_dxf(obra):
    datos = {"version": 6, "detalles": [], "dxf": [{"id": "d1", "archivo": "obra.dxf", "sha256": sha(b"X"),
                                                     "zonas": [{"nombre": "Zona_01"}]}]}
    (o,) = rd.origenes(datos, obra / "editor")
    assert o.nombre == "obra.dxf" and o.bytes is None and o.detalles == [{"hoja": 0, "nombre_hoja": None, "id": "Zona_01"}]


def test_una_zona_exportada_cuenta_una_vez_por_su_manifiesto(obra):
    """Al exportar una zona, el plano guarda su detalle exportado y conserva el borrador en «zonas» (para
    volver a exportarla): el detalle sale de su manifiesto, no dos veces."""
    escribir(obra / "bloques" / "B.dxf", b"BB")
    m = paquete(obra, "B", "Zona_B_1-20", "B.dxf", b"BB")
    datos = {"version": 11, "dxf": [{"id": "d2", "archivo": "../bloques/B.dxf", "sha256": sha(b"BB")}],
             "hojas": [{"nombre": "Planta", "detalles": [], "zonas": [{"dxf": "d2", "nombre": "Zona_B"}]},
                       {"nombre": "Cortes", "detalles": [{"id": "Zona_B", "manifiesto": m}],
                        "zonas": [{"dxf": "d2", "nombre": "Zona_B"}]}]}
    o = rd.origenes(datos, obra / "editor")
    detalles = sorted((d["hoja"], d["id"], x.carpeta_paquete) for x in o for d in x.detalles)
    # En «Cortes», del manifiesto (carpeta B); en «Planta» sigue sin exportar: de la lista «dxf».
    assert detalles == [(0, "Zona_B", None), (1, "Zona_B", "B")]
    escribir(obra / "bloques" / "B.dxf", b"BBB")
    r = revisor(obra).revisar(datos)
    assert sorted((x["dxf"], x["estado"], [d["hoja"] for d in x["detalles"]]) for x in r) == [
        ("B.dxf", "cambiado", [0]), ("B.dxf", "cambiado", [1])]  # cada detalle una sola vez
    datos["hojas"][0]["zonas"] = []  # solo la exportada: un aviso
    (uno,) = revisor(obra).revisar(datos)
    assert uno["detalles"] == [{"hoja": 1, "nombre_hoja": "Cortes", "id": "Zona_B"}]


# --- el revisor completo --------------------------------------------------------------------------

def test_un_dxf_cambiado_despues_de_exportar(obra):
    escribir(obra / "bloques" / "A.dxf", b"AAAA")
    datos = {"version": 11, "hojas": [{"nombre": "Planta", "detalles": [
        {"id": "A", "manifiesto": paquete(obra, "A", "A_1-20", "A.dxf", b"AAAA")}]}]}
    r = revisor(obra)
    assert r.revisar(datos) == []  # igual: no se dice nada
    escribir(obra / "bloques" / "A.dxf", b"ABCD")  # mismo tamaño, otro contenido
    (malo,) = r.revisar(datos)
    assert malo == {"dxf": "A.dxf", "estado": "cambiado", "motivo": "el contenido cambió (el SHA-256 es otro)",
                    "detalles": [{"hoja": 0, "nombre_hoja": "Planta", "id": "A"}]}
    escribir(obra / "bloques" / "A.dxf", b"ABCDE")
    assert "4 → 5 bytes" in r.revisar(datos)[0]["motivo"]


def test_homonimos_en_subcarpetas_se_eligen_por_la_carpeta_del_paquete(obra):
    escribir(obra / "bloques" / "civil" / "TAPA.dxf", b"civil")
    escribir(obra / "bloques" / "electrico" / "TAPA.dxf", b"otro!")
    datos = {"version": 11, "hojas": [{"nombre": "H", "detalles": [
        {"id": "T", "manifiesto": paquete(obra, "civil__TAPA", "TAPA_1-20", "TAPA.dxf", b"civil")}]}]}
    assert revisor(obra).revisar(datos) == []  # el de civil/, que no cambió (el otro es distinto)
    escribir(obra / "bloques" / "civil" / "TAPA.dxf", b"civiL")
    assert revisor(obra).revisar(datos)[0]["estado"] == "cambiado"


# --- copia bajada de SharePoint (bloques/sharepoint/) junto al archivo original ----------------------

def _copia_sharepoint(obra, nombre_copia="P.dxf", contenido=b"VIEJO-1234"):
    """Como «traer de SharePoint»: la copia en bloques/sharepoint/ y su paquete en sharepoint__<nombre>."""
    escribir(obra / "bloques" / "sharepoint" / nombre_copia, contenido)
    carpeta = BibliotecaBloques(obra / "bloques").nombre_carpeta(obra / "bloques" / "sharepoint" / nombre_copia)
    m = paquete(obra, carpeta, "P_1-15", nombre_copia, contenido)
    return {"version": 11, "hojas": [{"nombre": "Planta", "detalles": [{"id": "P", "manifiesto": m}]}]}


def test_copia_de_sharepoint_igual_y_el_original_distinto_es_cambiado(obra):
    """El caso de la prueba a mano (2026-12-15): se exportó de bloques/sharepoint/P.dxf (la copia que bajó
    «traer de SharePoint») y el usuario cambió bloques/P.dxf. Antes: sin aviso; ahora, «cambiado»."""
    datos = _copia_sharepoint(obra)
    escribir(obra / "bloques" / "P.dxf", b"VIEJO-1234")
    assert revisor(obra).revisar(datos) == []  # copia y original iguales: nada que decir
    escribir(obra / "bloques" / "P.dxf", b"NUEVO, otro dibujo")
    (r,) = revisor(obra).revisar(datos)
    assert r == {"dxf": "P.dxf", "estado": "cambiado", "detalles": [{"hoja": 0, "nombre_hoja": "Planta", "id": "P"}],
                 "motivo": ("se exportó de la copia bajada de SharePoint («sharepoint\\P.dxf»), que no cambió; "
                            "«P.dxf» de la carpeta de bloques es distinto")}
    escribir(obra / "bloques" / "P.dxf", b"NUEVO-1234")  # mismo tamaño, otro contenido: el SHA-256
    assert revisor(obra).revisar(datos)[0]["estado"] == "cambiado"


def test_copia_de_sharepoint_junto_al_original(obra, monkeypatch):
    """La copia junto al original: con « (2)» (la descarga no pisó un archivo distinto), el original en otra
    subcarpeta, solo en la nube, y si cambia la copia misma."""
    datos = _copia_sharepoint(obra, "P (2).dxf")
    escribir(obra / "bloques" / "obra" / "P.dxf", b"VIEJO-1234")
    assert revisor(obra).revisar(datos) == []
    original = escribir(obra / "bloques" / "obra" / "P.dxf", b"NUEVO")
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "cambiado" and "«sharepoint\\P (2).dxf»" in r["motivo"] and "«obra\\P.dxf»" in r["motivo"]
    # El original solo en la nube y del mismo tamaño (si no, el tamaño ya dice «cambiado»): no se descarga.
    escribir(original, b"NUEVO-1234")
    os.utime(original, ns=(original.stat().st_atime_ns, 123_456_789_000_000_000))
    monkeypatch.setattr(rd, "solo_en_la_nube", lambda estado: estado.st_mtime_ns == 123_456_789_000_000_000)
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "no_verificado" and "no se pudo comparar «obra\\P.dxf»" in r["motivo"]
    monkeypatch.setattr(rd, "solo_en_la_nube", lambda estado: False)
    # Si cambia la copia misma, se dice como siempre.
    escribir(obra / "bloques" / "sharepoint" / "P (2).dxf", b"COPIA CAMBIADA")
    assert "el tamaño cambió" in revisor(obra).revisar(datos)[0]["motivo"]


def test_sin_copia_de_sharepoint_los_homonimos_siguen_como_antes(obra):
    """Solo la subcarpeta sharepoint/ de la carpeta de bloques es «copia»: otra carpeta llamada sharepoint
    más adentro no, y los homónimos normales no se comparan entre sí."""
    escribir(obra / "bloques" / "civil" / "sharepoint" / "TAPA.dxf", b"civil")
    escribir(obra / "bloques" / "TAPA.dxf", b"otro dibujo")
    carpeta = BibliotecaBloques(obra / "bloques").nombre_carpeta(obra / "bloques" / "civil" / "sharepoint" / "TAPA.dxf")
    datos = {"version": 11, "hojas": [{"nombre": "H", "detalles": [
        {"id": "T", "manifiesto": paquete(obra, carpeta, "TAPA_1-20", "TAPA.dxf", b"civil")}]}]}
    assert revisor(obra).revisar(datos) == []


def test_un_pendiente_que_apunta_a_la_copia_de_sharepoint(obra):
    escribir(obra / "bloques" / "sharepoint" / "P.dxf", b"VIEJO")
    escribir(obra / "bloques" / "P.dxf", b"NUEVO!")
    datos = {"version": 11, "dxf": [{"id": "d1", "archivo": "../bloques/sharepoint/P.dxf", "sha256": sha(b"VIEJO")}],
             "hojas": [{"nombre": "H", "detalles": [{"id": "P", "origen": {"dxf": "d1"}}]}]}
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "cambiado" and "copia bajada de SharePoint" in r["motivo"]


def test_la_subcarpeta_es_la_de_sharepoint_editor():
    from componedor.sharepoint_editor import SUBCARPETA
    assert rd.SUBCARPETA_SHAREPOINT == SUBCARPETA == "sharepoint"


def test_un_dxf_que_no_se_encuentra_o_esta_en_la_nube_no_se_verifica(obra, monkeypatch):
    datos = {"version": 11, "hojas": [{"nombre": "H", "detalles": [
        {"id": "A", "manifiesto": paquete(obra, "A", "A_1-20", "A.dxf", b"AAAA")}]}]}
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "no_verificado" and "no se encontró «A.dxf»" in r["motivo"]
    (r,) = revisor(obra, bloques=False).revisar(datos)
    assert r["estado"] == "no_verificado"
    escribir(obra / "bloques" / "A.dxf", b"AAAA")
    # El DXF (4 bytes) solo en la nube; el manifiesto, en el disco.
    monkeypatch.setattr(rd, "solo_en_la_nube", lambda estado: estado.st_size == 4)
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "no_verificado" and "«A.dxf» está solo en la nube" in r["motivo"]
    # El paquete (su manifiesto) solo en la nube: no se descarga para saber de qué DXF salió.
    monkeypatch.setattr(rd, "solo_en_la_nube", lambda estado: True)
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "no_verificado" and "su paquete («A_1-20.manifest.json») está solo en la nube" in r["motivo"]
    assert r["detalles"] == [{"hoja": 0, "nombre_hoja": "H", "id": "A"}]


def test_un_pendiente_se_compara_con_la_lista_dxf_del_plano(obra):
    escribir(obra / "bloques" / "B.dxf", b"BB")
    datos = {"version": 11, "dxf": [{"id": "d1", "archivo": "../bloques/B.dxf", "sha256": sha(b"BB"), "bytes": 2}],
             "hojas": [{"nombre": "Cortes", "detalles": [], "zonas": [{"dxf": "d1", "nombre": "Zona_B"}]}]}
    assert revisor(obra).revisar(datos) == []
    escribir(obra / "bloques" / "B.dxf", b"BBB")
    (r,) = revisor(obra).revisar(datos)
    assert r["estado"] == "cambiado" and r["detalles"] == [{"hoja": 0, "nombre_hoja": "Cortes", "id": "Zona_B"}]


# --- la aplicación y la ruta ----------------------------------------------------------------------

def test_aplicacion_y_ruta(obra):
    escribir(obra / "bloques" / "A.dxf", b"AAAA")
    app = AplicacionEditor(obra / "editor" / "editor.html", (22.7, 22.7, 662.4, 571.3), None,
                           carpeta_bloques=obra / "bloques", modelspace=False)
    try:
        datos = {"version": 11, "hojas": [{"nombre": "H", "detalles": [
            {"id": "A", "manifiesto": paquete(obra, "A", "A_1-20", "A.dxf", b"AAAA")}]}]}
        assert app.revisar_dxf(json.dumps(datos)) == {"dxf": []}
        escribir(obra / "bloques" / "A.dxf", b"AAAAA")
        assert app.revisar_dxf(json.dumps(datos))["dxf"][0]["estado"] == "cambiado"
        for malo in (None, "", "no es json", "[1]"):
            with pytest.raises(ErrorAplicacion) as e:
                app.revisar_dxf(malo)
            assert e.value.estado_http == 400
    finally:
        app.cerrar()
    assert ruta_conocida("POST", "/api/dxf/revisar") and limite_cuerpo("/api/dxf/revisar") == LIMITE_PLANO


# --- DXF de SharePoint por Graph (F5, R1b-4) --------------------------------------------------------

QX_VIEJO, QX_NUEVO = "A" * 27 + "=", "B" * 27 + "="


def _ficha(item, quickxor=QX_VIEJO, tamano=10, modificado="2026-12-01T08:00:00Z"):
    return SimpleNamespace(drive="b!biblio", item=item, quickxor=quickxor, bytes=tamano, modificado=modificado)


def _plano_sp(contenido=b"dxf sp", **extra):
    entrada = {"id": "d1", "archivo": "sp:Proyecto/00_bloques/VIA.dxf", "sha256": sha(contenido), "bytes": 10,
               "drive": "b!biblio", "item": "i_via", "quickxor": QX_VIEJO, "modificado": "2026-12-01T08:00:00Z",
               "margen_mm": 5} | extra
    return {"version": 12, "dxf": [entrada], "hojas": [{"nombre": "Planta", "detalles": [
        {"id": "B1", "origen": {"dxf": "d1", "bloque": "B", "handle": "1A"}}]}]}


def _revisor_sp(obra, respuesta, cache=None):
    pedidos = []

    def fichas(pares):
        pedidos.append(list(pares))
        return {p: respuesta(p) for p in pares}

    return rd.RevisorDxf(obra / "editor", cache=cache, fichas_sp=fichas), pedidos


def test_sp_igual_si_graph_da_el_mismo_quickxor(obra):
    r, pedidos = _revisor_sp(obra, lambda p: _ficha(p[1], tamano=999))  # el tamaño no cuenta con quickXor
    assert r.revisar(_plano_sp()) == [] and pedidos == [[("b!biblio", "i_via")]]


def test_sp_cambiado_si_graph_da_otro_quickxor(obra):
    r, _ = _revisor_sp(obra, lambda p: _ficha(p[1], QX_NUEVO))
    (aviso,) = r.revisar(_plano_sp())
    assert aviso["estado"] == rd.CAMBIADO and aviso["dxf"] == "VIA.dxf" and "cambió en SharePoint" in aviso["motivo"]
    assert aviso["detalles"] == [{"hoja": 0, "nombre_hoja": "Planta", "id": "B1"}]


def test_sp_sin_quickxor_compara_tamano_y_fecha(obra):
    r, _ = _revisor_sp(obra, lambda p: _ficha(p[1], None, modificado="2026-12-09T08:00:00Z"))
    (aviso,) = r.revisar(_plano_sp(quickxor=None))
    assert aviso["estado"] == rd.CAMBIADO and "tamaño o fecha" in aviso["motivo"]


def test_sp_sin_conexion_es_no_verificado(obra):
    r, _ = _revisor_sp(obra, lambda p: "sin conexión con Microsoft Graph")
    (aviso,) = r.revisar(_plano_sp())
    assert aviso["estado"] == rd.NO_VERIFICADO and "sin conexión" in aviso["motivo"]
    assert rd.RevisorDxf(obra / "editor").revisar(_plano_sp())[0]["estado"] == rd.NO_VERIFICADO  # sin Graph


def test_sp_exportado_se_une_a_su_dxf_por_el_sha_del_paquete(obra):
    """Un detalle exportado de un DXF de SharePoint: el de la lista del plano o, si ya no está, el de la caché."""
    contenido = b"dxf sp"
    m = paquete(obra, "VIA", "B1_1-50", "VIA.dxf", contenido)
    datos = _plano_sp(contenido)
    datos["hojas"][0]["detalles"].append({"id": "B2", "manifiesto": m, "posicion_mm": [10, 10]})
    r, pedidos = _revisor_sp(obra, lambda p: _ficha(p[1], QX_NUEVO))
    (aviso,) = r.revisar(datos)
    assert [d["id"] for d in aviso["detalles"]] == ["B1", "B2"] and pedidos == [[("b!biblio", "i_via")]]
    # Sin la entrada en la lista (ya no hay pendientes de ese DXF): por la copia de la caché.
    cache = SimpleNamespace(por_sha256=lambda s: {"drive": "b!biblio", "item": "i_via", "quickxor": QX_VIEJO,
                                                    "bytes": 10} if s == sha(contenido) else None)
    solo = {"version": 12, "dxf": [], "hojas": [{"nombre": "Planta", "detalles": [datos["hojas"][0]["detalles"][1]]}]}
    r, _ = _revisor_sp(obra, lambda p: _ficha(p[1], QX_NUEVO), cache)
    assert [d["id"] for d in r.revisar(solo)[0]["detalles"]] == ["B2"]
    r, _ = _revisor_sp(obra, lambda p: _ficha(p[1]), cache)
    assert r.revisar(solo) == []
