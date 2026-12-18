"""F3, limpieza del panel izquierdo («Detalles disponibles»): «Exportar bloques del plano» y «Volver a exportar…»
dentro de «Avanzado» (plegado por defecto), «Exportar todas las hojas» a la vista, y la lista sin miniaturas.

La pantalla se prueba en Edge (data/verificacion, fuera de git); aquí, la plantilla, el editor generado con un
paquete sintético y el código de los dos módulos. Datos inventados.
"""

import re
from pathlib import Path

import componedor
from componedor.editor_html import MARCADORES

CARPETA = Path(componedor.__file__).parent / "editor"


def _funcion(codigo: str, cabecera: str) -> str:
    """El cuerpo de `function <cabecera>` hasta la llave que la cierra (los módulos van con 2 espacios)."""
    inicio = codigo.index("  function " + cabecera)
    fin = codigo.index("\n  }\n", inicio)
    return codigo[inicio:fin]


def test_la_plantilla_no_cambia_lo_que_otros_usan_ni_trae_nada_de_afuera():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    assert '<button id="btn-cargar-dxf" type="button" disabled>Cargar DXF</button>' in html
    assert '<div id="panel-dxf" class="panel-dxf" hidden></div>' in html
    assert not re.search(r"https?://|xmlns|<img\s[^>]*src|<link\s[^>]*href|<script\s[^>]*src", html)


def test_no_hay_modulo_nuevo():
    """F3 no agrega JS: todos los .js del editor siguen en MARCADORES (y ninguno de más)."""
    en_carpeta = {p.name for p in CARPETA.glob("*.js")}
    assert en_carpeta == {a for a in MARCADORES.values() if a.endswith(".js")}


def test_las_tarjetas_de_la_lista_van_sin_miniatura():
    ui = (CARPETA / "editor_ui.js").read_text(encoding="utf-8")
    tarjeta = _funcion(ui, "tarjeta(detalle, habilitada)")
    assert "img" not in tarjeta and "miniatura." not in tarjeta  # ni <img> ni su data_url
    assert "sin-miniatura" in tarjeta and '"Agregar al plano"' in tarjeta  # el botón de siempre
    assert "img" not in _funcion(ui, "pintarCatalogo()")
    # La miniatura sigue siendo la imagen del detalle EN LA HOJA.
    assert ui.count("c.detalle.miniatura.data_url") == 2


def test_avanzado_lleva_exportar_y_volver_a_exportar_y_deja_afuera_exportar_todas():
    dxf = (CARPETA / "editor_panel_dxf.js").read_text(encoding="utf-8")
    seccion = _funcion(dxf, "seccionExportar()")
    # Los mismos ids y textos de antes.
    for texto in ('id: "btn-exportar"', 'id: "btn-reexportar-zonas"', 'id: "btn-reexportar-todas"',
                  'id: "btn-exportar-todas"', '"Exportar bloques del plano ("', '"Volver a exportar "',
                  '"Exportar todas las hojas ("'):
        assert texto in seccion, texto
    # A «Avanzado»: el de este plano y los dos «Volver a exportar»; «Exportar todas» va directo a la caja.
    assert "avanzados.unshift(boton)" in seccion and "avanzados.push(re)" in seccion and "avanzados.push(otra)" in seccion
    assert "caja.appendChild(todas)" in seccion and "avanzados.push(todas)" not in seccion
    assert "caja.appendChild(boton)" not in seccion and "caja.appendChild(otra)" not in seccion
    assert "caja.appendChild(seccionAvanzado(avanzados))" in seccion
    # El avance, «Cargar ese DXF…» y los avisos siguen fuera de «Avanzado».
    for afuera in ("caja.appendChild(filaDxfViejo())", "caja.appendChild(cajaTodas())", '"avisos-dxf"',
                   "caja.appendChild(fila)", '"Cancelar todo"'):
        assert afuera in seccion, afuera


def test_avanzado_plegado_por_defecto_y_recordado():
    dxf = (CARPETA / "editor_panel_dxf.js").read_text(encoding="utf-8")
    avanzado = _funcion(dxf, "seccionAvanzado(botones)")
    assert 'nodo("details", { class: "avanzado-exportar", id: "avanzado-exportar" })' in avanzado
    assert 'nodo("summary", {}, "Avanzado")' in avanzado
    assert "d.open = vista.avanzado" in avanzado and '"toggle"' in avanzado
    assert "avanzado: false," in dxf  # cerrado al abrir el editor
    assert "abrirAvanzado," in dxf and "vista.avanzado = true" in _funcion(dxf, "abrirAvanzado()")


def test_el_aviso_que_nombra_exportar_bloques_abre_avanzado():
    ui = (CARPETA / "editor_ui.js").read_text(encoding="utf-8")
    ajuste = _funcion(ui, "terminarAjuste()")
    assert "«Exportar bloques del plano», en " in ajuste and "EditorPanelDxf.abrirAvanzado()" in ajuste
    # Ningún otro aviso del editor manda a «Exportar bloques del plano» o a «Volver a exportar bloques».
    for archivo in CARPETA.glob("*.js"):
        codigo = archivo.read_text(encoding="utf-8")
        for linea in codigo.splitlines():
            if "mensaje(" in linea and ("«Exportar bloques del plano" in linea or "«Volver a exportar bloques" in linea):
                assert archivo.name == "editor_ui.js" and "expórtelo" in linea, (archivo.name, linea)


def test_el_editor_generado_trae_la_lista_y_los_textos_de_siempre(tmp_path):
    from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato

    from componedor.editor_html import generar_editor

    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"))
    crear_paquete_real(tmp_path / "input", "detalle_inventado")
    html = generar_editor(tmp_path / "input", tmp_path / "formato.json", tmp_path / "editor").read_text(encoding="utf-8")
    assert '<button id="btn-cargar-dxf" type="button" disabled>Cargar DXF</button>' in html
    assert '<div id="panel-dxf" class="panel-dxf" hidden></div>' in html
    assert html.count('id: "avanzado-exportar"') == 1 and ".tarjeta.sin-miniatura" in html
    cuerpo = html.split("<script")[0]  # el HTML antes de los scripts: nada que se cargue de afuera
    assert not re.search(r"https?://|<img\s|<link\s[^>]*href|<script\s[^>]*src", cuerpo)
