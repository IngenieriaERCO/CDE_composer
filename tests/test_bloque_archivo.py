"""«Agregar bloque»: la carpeta de bloques, la caja completa y los turnos del trabajador (falso)."""

import hashlib
import time

import pymupdf
import pytest
from conftest import ZONA_A1, comando_falso, dxf_falso
from test_aplicacion_editor import esperar_tarea

from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.bloque_archivo import (
    BibliotecaBloques,
    BloqueInvalido,
    avisos_de_caja,
    caja_con_tinta,
    vista_ampliada,
    zona_completa,
)
from componedor.configuracion import ConfigExportador, ConfigInvalida, leer_config_editor
from componedor.dialogo_dxf import DxfInvalido


def escala(texto, n, x=1.0, y=1.0):
    return {"text": texto, "x": x, "y": y, "layer": "0", "scales": [f"1:{n}"]}


def bloque(ruta, caja=(0.0, 0.0, 4.0, 2.0), textos=(), **spec):
    return dxf_falso(ruta, blocks=[], preparar_s=0.02,
                     modelo={"bounds": list(caja), "textos": list(textos)}, **spec)


@pytest.fixture
def armar(tmp_path):
    creadas = []

    def armar(elegido=None, comando=None, carpeta=tmp_path / "bloques"):
        config = ConfigExportador(comando or comando_falso(), tmp_path / "trabajo",
                                  paquetes=tmp_path / "paquetes",
                                  para_borrar=tmp_path / "_para_borrar")
        app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, config,
                               elegir=lambda inicial: elegido(inicial) if callable(elegido)
                               else elegido, carpeta_bloques=carpeta, modelspace=False)
        creadas.append(app)
        return app

    yield armar
    for app in creadas:
        app.cerrar()


def terminada(app, r):
    foto = esperar_tarea(app, r["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    return foto["resultado"]


def abrir(app, ruta):
    app._elegir = lambda inicial: ruta
    return terminada(app, app.elegir_bloque())


# --- la carpeta ---------------------------------------------------------------------------------

def test_solo_archivos_de_la_carpeta_y_sus_subcarpetas(tmp_path):
    b = BibliotecaBloques(tmp_path / "bloques")
    dentro = bloque(tmp_path / "bloques" / "civil" / "TAPA.dxf")
    assert b.validar(dentro) == dentro.resolve()
    fuera = bloque(tmp_path / "bloques2" / "TAPA.dxf")
    with pytest.raises(BloqueInvalido, match="fuera de la carpeta de bloques"):
        b.validar(fuera)
    with pytest.raises(BloqueInvalido):
        b.validar(tmp_path / "bloques" / ".." / "bloques2" / "TAPA.dxf")
    with pytest.raises(DxfInvalido):
        b.validar(tmp_path / "bloques" / "no_existe.dxf")


def test_la_carpeta_de_paquetes_distingue_las_subcarpetas(tmp_path):
    b = BibliotecaBloques(tmp_path)
    assert b.nombre_carpeta(tmp_path.resolve() / "TAPA.dxf") == "TAPA"
    assert b.nombre_carpeta(tmp_path.resolve() / "civil" / "TAPA.dxf") == "civil__TAPA"
    # Corta: en Windows la ruta entera del paquete no puede pasar de 260 letras.
    largos = [b.nombre_carpeta(tmp_path.resolve() / f"046_22_PLACA_TABLEROS_SSFV_PARTE_{i}.dxf")
              for i in (1, 2)]
    assert all(len(n) == 30 for n in largos) and largos[0] != largos[1]


def test_buscar_por_sha256_y_si_el_archivo_cambia(tmp_path):
    b = BibliotecaBloques(tmp_path / "bloques")
    assert b.buscar("ab") is None  # la carpeta todavía no existe
    ruta = bloque(tmp_path / "bloques" / "sub" / "A.dxf")
    bloque(tmp_path / "bloques" / "B.dxf", caja=(0, 0, 9, 9))
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    assert b.buscar(sha) == ruta.resolve()
    time.sleep(0.02)
    bloque(ruta, caja=(0, 0, 50, 50))
    assert b.buscar(sha) is None


# --- la caja completa ---------------------------------------------------------------------------

def test_zona_completa_con_holgura():
    assert zona_completa([0, 0, 4, 2]) == pytest.approx([-0.2, -0.2, 4.2, 2.2])
    x0, y0, x1, y1 = zona_completa([4700000.123456, 2100000.654321, 4700220.5, 2100237.75])
    assert x0 < 4700000.123456 - 11 and y1 > 2100237.75 + 11 and x1 > x0 and y1 > y0
    assert zona_completa([0, 0, 5, 0])[3] > 0  # una línea horizontal también tiene zona
    with pytest.raises(BloqueInvalido, match="nada visible"):
        zona_completa([3, 3, 3, 3])


def test_caja_con_tinta_cubre_el_texto_que_se_sale(tmp_path):
    """100 × 100 px, 10 px por unidad, Y hacia arriba: la tinta va de 3 a 9 en X y de 4 a 6 en Y."""
    def png(rect):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), 1)
        pix.clear_with()
        if rect:
            pix.set_rect(pymupdf.IRect(*rect), (0, 0, 0, 255))
        pix.save(str(tmp_path / "v.png"))
        return tmp_path / "v.png"

    matriz = [10.0, 0.0, 0.0, -10.0, 0.0, 100.0]
    caja, toca = caja_con_tinta(png((30, 40, 90, 60)), matriz, [2.0, 4.5, 8.0, 5.5])
    assert caja == pytest.approx([2.0, 4.0, 9.0, 6.0]) and toca is False
    assert caja_con_tinta(png((30, 40, 100, 60)), matriz, [3.0, 4.0, 5.0, 6.0])[1] is True
    assert caja_con_tinta(png(None), matriz, [1.0, 1.0, 2.0, 2.0]) == ([1.0, 1.0, 2.0, 2.0], False)
    assert vista_ampliada([0, 0, 10, 4], 0.5) == [-5.0, -5.0, 15.0, 9.0]


def test_avisos_de_caja():
    grupo = lambda n, caja: {"numero": 1, "entidades": n, "caja": caja}  # noqa: E731
    capa = lambda n, estado: {"nombre": "X", "entidades": n, "estado_cad": estado}  # noqa: E731
    cerca = [grupo(50, [0, 0, 2, 2]), grupo(5, [3, 0, 4, 2])]
    assert avisos_de_caja([0, 0, 4, 2], cerca, [capa(50, None)]) == []
    lejos = [grupo(50, [0, 0, 2, 2]), grupo(1, [900, 0, 901, 1])]
    assert "muy lejos" in avisos_de_caja([0, 0, 901, 2], lejos, [])[0]
    avisos = avisos_de_caja([0, 0, 4, 2], cerca, [capa(7, "congelada"), capa(2, "apagada")], 1)
    assert avisos[0].startswith("9 objeto(s) en capas apagadas") and avisos[1].startswith("1 ")


# --- abrir un bloque ----------------------------------------------------------------------------

def test_agregar_bloque_abre_el_cuadro_en_la_carpeta_y_lo_ve_completo(armar, tmp_path):
    ruta = bloque(tmp_path / "bloques" / "033_18_TAPA.dxf",
                  textos=[escala("PLANTA\nESC-1:15", 15), escala("VISTA\nESC-1:15", 15)])
    carpetas = []
    app = armar(elegido=lambda inicial: carpetas.append(inicial) or ruta)
    r = app.elegir_bloque()
    assert r["elegido"] == "033_18_TAPA.dxf" and carpetas == [(tmp_path / "bloques").resolve()]
    b = terminada(app, r)
    assert b["nombre"] == "033_18_TAPA"
    assert b["zona"] == pytest.approx([-0.2, -0.2, 4.2, 2.2])
    assert b["tamano_m"] == pytest.approx([4.4, 2.4])
    assert b["dibujo_m"] == pytest.approx([4.0, 2.0])  # sin la holgura: lo que mide el dibujo
    # Para «Ajustar recuadro»: lo más que se puede ver (el bloque con su holgura) y hasta dónde llega el dibujo.
    assert b["caja_completa"] == pytest.approx([-0.2, -0.2, 4.2, 2.2]) and b["tinta"] == pytest.approx([0, 0, 4, 2])
    assert b["textos"]["propuesta"] == 15 and b["textos"]["candidatos"][0]["veces"] == 2
    assert b["catalogo"]["dxf"]["archivo_plano"] == "../bloques/033_18_TAPA.dxf"
    assert "bloques" not in b["catalogo"]  # la lista de bloques internos no se manda
    assert app.estado()["dxf"] is None  # no toca el DXF de «Cargar DXF»
    assert app.estado()["modelspace"] is False


def test_fuera_de_la_carpeta_y_sin_carpeta(armar, tmp_path):
    fuera = bloque(tmp_path / "otra" / "X.dxf")
    app = armar(elegido=fuera)
    with pytest.raises(ErrorAplicacion, match="fuera de la carpeta de bloques") as e:
        app.elegir_bloque()
    assert e.value.estado_http == 400 and app.canal is None
    assert (tmp_path / "bloques").is_dir()  # se crea al usarla
    assert armar(elegido=None).elegir_bloque() == {"elegido": None, "tarea": None}
    with pytest.raises(ErrorAplicacion, match="carpeta_bloques") as e:
        armar(carpeta=None).elegir_bloque()
    assert e.value.estado_http == 409


@pytest.mark.parametrize("spec, codigo", [
    ({"units": {"name": None, "millimeters_per_unit": None, "verified": False}}, "SIN_UNIDADES"),
    ({"error_interno": ["TypeError", "x"]}, "INTERNAL"),
])
def test_bloques_que_no_se_pueden_abrir(armar, tmp_path, spec, codigo):
    ruta = bloque(tmp_path / "bloques" / "A.dxf", **spec)
    app = armar(elegido=ruta)
    foto = esperar_tarea(app, app.elegir_bloque()["tarea"]["id"])
    assert foto["estado"] == "fallida" and foto["error"]["codigo"] == codigo
    bueno = abrir(app, bloque(tmp_path / "bloques" / "B.dxf"))  # el canal sigue atendiendo
    assert bueno["nombre"] == "B"


def test_exportador_viejo_sin_textos(armar, tmp_path):
    ruta = bloque(tmp_path / "bloques" / "A.dxf")
    app = armar(elegido=ruta, comando=comando_falso("--protocolo", "1.2"))
    foto = esperar_tarea(app, app.elegir_bloque()["tarea"]["id"])
    assert foto["error"]["codigo"] == "PROTOCOLO"


def test_abrir_un_bloque_de_un_plano_guardado_por_su_sha256(armar, tmp_path):
    ruta = bloque(tmp_path / "bloques" / "sub" / "A.dxf")
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    app = armar()
    b = terminada(app, app.abrir_bloque(sha))
    assert b["catalogo"]["dxf"]["sha256"] == sha and b["nombre"] == "A"
    with pytest.raises(ErrorAplicacion, match="ya no está en la carpeta de bloques") as e:
        app.abrir_bloque("0" * 64)
    assert e.value.estado_http == 404
    with pytest.raises(ErrorAplicacion, match="Falta «sha256»"):
        app.abrir_bloque(None)


def test_usar_la_version_actual_de_un_dxf_de_sharepoint_abre_la_copia_de_la_cache(armar, tmp_path):
    """Decisión B (F5, R1b): el DXF cambió en SharePoint y en este equipo solo está la versión actual. Por su SHA
    del plano no se encuentra; con «Usar la versión actual» se abre la copia de la caché, por biblioteca e id."""
    app = armar()
    cache = app.sharepoint.cache
    copia = bloque(cache.carpeta("b!biblio", "i_via") / "VIA.dxf")
    datos = copia.read_bytes()
    cache._guardar_indice({"b!biblio|i_via": {
        "drive": "b!biblio", "item": "i_via", "nombre": "VIA.dxf", "bytes": len(datos),
        "sha256": hashlib.sha256(datos).hexdigest(), "ruta_sp": "Proyecto/00_bloques/VIA.dxf"}})
    with pytest.raises(ErrorAplicacion) as e:
        app.abrir_bloque("0" * 64)  # el SHA que guardó el plano (la versión de antes)
    assert e.value.estado_http == 404
    b = terminada(app, app.abrir_bloque(None, actual={"drive": "b!biblio", "item": "i_via"}))
    assert b["catalogo"]["dxf"]["sha256"] == hashlib.sha256(datos).hexdigest()
    assert b["catalogo"]["dxf"]["archivo_plano"] == "sp:Proyecto/00_bloques/VIA.dxf"
    assert b["catalogo"]["dxf"]["sp"]["item"] == "i_via"
    with pytest.raises(ErrorAplicacion, match="no está en este equipo: conéctese a SharePoint una vez para bajarlo") as e:
        app.abrir_bloque(None, actual={"drive": "b!biblio", "item": "i_otro"})
    assert e.value.estado_http == 404
    for malo in ({"drive": "b!biblio"}, {"drive": "b!biblio", "item": "../x"}, "x"):
        with pytest.raises(ErrorAplicacion) as e:
            app.abrir_bloque(None, actual=malo)
        assert e.value.estado_http == 400


# --- por turnos ---------------------------------------------------------------------------------

def test_vistas_previas_y_exportar_de_varios_bloques_por_turnos(armar, tmp_path):
    """El trabajador tiene un DXF a la vez: cada pedido carga en su turno el que le toca."""
    a_ruta = bloque(tmp_path / "bloques" / "A.dxf", caja=(0.0, 0.0, 4.0, 2.0))
    b_ruta = bloque(tmp_path / "bloques" / "B.dxf", caja=(100.0, 100.0, 103.0, 106.0))
    app = armar()
    a, b = abrir(app, a_ruta), abrir(app, b_ruta)
    sha = {k: r["catalogo"]["dxf"]["sha256"] for k, r in (("a", a), ("b", b))}
    # Todos encolados antes de que termine el primero, alternados.
    previas = [(r, app.pedir_previa_zona(zona=r["zona"], vista=r["zona"], sha256=sha[k]))
               for k, r in (("a", a), ("b", b), ("a", a))]
    for r, p in previas:
        assert terminada(app, p)["vista"] == pytest.approx(r["zona"])
    tareas = [app.exportar_zona(zona=r["zona"], escala=20, nombre=r["nombre"], sha256=sha[k],
                                centro_mm=[300.0, 300.0]) for k, r in (("a", a), ("b", b))]
    for r, t in zip((a, b), tareas, strict=True):
        e = terminada(app, t)
        assert e["paquete"] == f"{r['nombre']}_1-20" and e["zona"] == r["zona"]
        assert (tmp_path / "paquetes" / r["nombre"] / f"{r['nombre']}_1-20.pdf").is_file()
    # Otra vez el mismo: sale de la caché, sin trabajador.
    otra = terminada(app, app.exportar_zona(zona=a["zona"], escala=20, nombre="A", sha256=sha["a"],
                                            centro_mm=[300.0, 300.0]))
    assert otra["en_cache"] is True


def test_el_dxf_de_cargar_y_los_bloques_se_turnan(armar, tmp_path):
    grande = dxf_falso(tmp_path / "obra.dxf", blocks=[{"name": "V", "handle": "1A"}],
                       modelo={"bounds": [0.0, 0.0, 50.0, 50.0]})
    chico = bloque(tmp_path / "bloques" / "A.dxf")
    app = armar(elegido=grande)
    terminada(app, app.elegir_y_cargar())
    a = abrir(app, chico)
    r = app.exportar_zona(zona=[0, 0, 5, 5], escala=50, nombre="Z")
    assert terminada(app, r)["paquete"] == "Z_1-50"  # volvió a cargar obra.dxf en su turno
    assert terminada(app, app.pedir_previa_zona(zona=a["zona"], sha256=a["catalogo"]["dxf"]["sha256"]))
    assert terminada(app, app.pedir_previa(app.estado()["dxf"]["bloques"][0]["ref"]))


def test_si_el_trabajador_se_reinicia_el_bloque_se_vuelve_a_cargar(armar, tmp_path):
    app = armar()
    a = abrir(app, bloque(tmp_path / "bloques" / "A.dxf"))
    app.reiniciar()
    sha = a["catalogo"]["dxf"]["sha256"]
    assert terminada(app, app.pedir_previa_zona(zona=a["zona"], vista=a["zona"], sha256=sha))


def test_un_bloque_que_cambio_en_el_disco(armar, tmp_path):
    ruta = bloque(tmp_path / "bloques" / "A.dxf")
    app = armar()
    a = abrir(app, ruta)
    abrir(app, bloque(tmp_path / "bloques" / "B.dxf", caja=(0, 0, 9, 9)))
    time.sleep(0.02)
    bloque(ruta, caja=(0, 0, 7, 7))
    sha = a["catalogo"]["dxf"]["sha256"]
    foto = esperar_tarea(app, app.pedir_previa_zona(zona=a["zona"], sha256=sha)["tarea"]["id"])
    assert foto["estado"] == "fallida" and foto["error"]["codigo"] == "DXF_CHANGED"
    with pytest.raises(ErrorAplicacion, match="cambió en el disco") as e:
        app.exportar_zona(zona=a["zona"], escala=20, nombre="A", sha256=sha)
    assert e.value.estado_http == 400


def test_dos_archivos_iguales_de_nombre_en_subcarpetas_no_comparten_paquetes(armar, tmp_path):
    app = armar()
    for sub, caja in (("civil", (0, 0, 4, 2)), ("electrico", (0, 0, 3, 3))):
        r = abrir(app, bloque(tmp_path / "bloques" / sub / "TAPA.dxf", caja=caja))
        terminada(app, app.exportar_zona(zona=r["zona"], escala=20, nombre="TAPA",
                                         sha256=r["catalogo"]["dxf"]["sha256"]))
        assert (tmp_path / "paquetes" / f"{sub}__TAPA" / "TAPA_1-20.pdf").is_file()


def test_bloque_que_no_esta_abierto(armar):
    with pytest.raises(ErrorAplicacion, match="no está abierto"):
        armar().pedir_previa_zona(zona=[0, 0, 1, 1], sha256="0" * 64)


def test_cancelar_mientras_se_prepara(armar, tmp_path):
    ruta = bloque(tmp_path / "bloques" / "A.dxf")
    lento = dxf_falso(tmp_path / "bloques" / "L.dxf", blocks=[], preparar_s=8.0,
                      modelo={"bounds": [0.0, 0.0, 4.0, 2.0]})
    app = armar(elegido=lento)
    t = app.elegir_bloque()["tarea"]
    fin = time.monotonic() + 10
    while not app.preparacion._sesiones and time.monotonic() < fin:
        time.sleep(0.02)
    app.cancelar(t["id"])
    assert esperar_tarea(app, t["id"], 5)["estado"] == "cancelada"
    assert abrir(app, ruta)["nombre"] == "A"


# --- configuración ------------------------------------------------------------------------------

def test_configuracion_de_bloques_y_modelspace(tmp_path):
    import json

    ruta = tmp_path / "componedor.json"
    base = {"version": 1, "formato": "f.json", "editor": {"paquetes": "p", "salida": "e"}}
    escribir = lambda **k: ruta.write_text(json.dumps({**base, **k}), encoding="utf-8")  # noqa: E731
    escribir()
    c = leer_config_editor(ruta, verificar_rutas=False)
    assert c.carpeta_bloques is None and c.modelspace is True
    escribir(carpeta_bloques="data/bloques", modelspace=False)
    c = leer_config_editor(ruta, verificar_rutas=False)
    assert c.carpeta_bloques == tmp_path / "data/bloques" and c.modelspace is False
    escribir(carpeta_bloques=3, modelspace="no")
    with pytest.raises(ConfigInvalida) as e:
        leer_config_editor(ruta, verificar_rutas=False)
    assert "carpeta_bloques" in str(e.value) and "modelspace" in str(e.value)


def test_dos_consultas_a_la_vez_limpian_la_preparacion_una_sola_vez(armar, tmp_path, monkeypatch):
    """El editor sigue varias exportaciones a la vez: una carpeta no se limpia dos veces."""
    import threading

    import componedor.aplicacion_editor as modulo

    app, llamadas = armar(), []
    app._preparaciones["t-99"] = tmp_path / "prep"
    monkeypatch.setattr(modulo, "limpiar_preparacion",
                        lambda *a: (time.sleep(0.05), llamadas.append(a)))
    hilos = [threading.Thread(target=app.limpiar_preparaciones) for _ in range(4)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(llamadas) == 1


def test_la_holgura_no_impide_poner_el_bloque_a_su_escala(armar, tmp_path):
    """12,2 m a 1:20 = 610 mm: cabe en el área (639,7), pero no con 5 % por borde (671)."""
    textos = [escala("ESC: 1:20", 20)]
    app = armar()
    justo = abrir(app, bloque(tmp_path / "bloques" / "J.dxf", caja=(0, 0, 12.2, 4), textos=textos))
    assert justo["zona"] == pytest.approx([-0.122, -0.122, 12.322, 4.122])  # 1 %
    tres = abrir(app, bloque(tmp_path / "bloques" / "T.dxf", caja=(0, 0, 12.0, 4), textos=textos))
    assert tres["zona"][0] == pytest.approx(-0.36)  # 3 %: 636 + 2 mm de margen
    nunca = abrir(app, bloque(tmp_path / "bloques" / "N.dxf", caja=(0, 0, 50, 4), textos=textos))
    assert nunca["zona"][0] == pytest.approx(-2.5)  # no cabe de ninguna forma: la de siempre
