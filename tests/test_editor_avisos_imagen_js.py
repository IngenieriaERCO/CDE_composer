"""Los avisos FIJOS de la imagen de localización en «Advertencias» al abrir el plano (editor_panel_preparar.js y
editor_sharepoint.js, en Node): cambiada, reemplazada, borrada y falta, cada una con su hoja. Datos inventados."""

import json

from test_editor_preparar_js import CARPETA_JS, con_node, js
from test_editor_revisar_dxf_js import DOM_FALSO, node
from test_editor_v13_js import DRIVE, IMAGEN, LOCAL, _plano

NUEVA = IMAGEN | {"quickxor": "QX-NUEVO", "bytes": 99}
OTRA = IMAGEN | {"archivo": "sp:03_Localizacion/otra.jpg", "item": "01OTRA"}


def _resultado(estado="cambiado", imagen=IMAGEN, **mas):
    return {"tipo": "imagen", "archivo": imagen["archivo"], "drive": DRIVE, "item": imagen["item"], "estado": estado,
            "mensaje": "aviso del servidor", "en_cache": True, "version_en_cache": "plano",
            "actual": {k: NUEVA[k] for k in ("archivo", "item", "quickxor", "bytes")}, "bajado": False} | mas


def panel(plano, resultados, codigo, usar=False):
    """El panel de verdad, con un servidor que responde `resultados` a «preparar»."""
    archivos = [str(CARPETA_JS / f) for f in ("editor_sharepoint.js", "editor_panel_preparar.js")]
    antes = f"""
      let elPlano = {json.dumps(plano)};
      const mensajes = [];
      window.EditorUI = {{ textoPlano: () => JSON.stringify(elPlano), mensaje: (t) => mensajes.push(t),
        reabrirSp: (t) => {{ elPlano = JSON.parse(t); EditorPanelPreparar.alCambiarPlano(); }} }};
      window.EditorDialogo = {{ preguntar: async () => {json.dumps(usar)} }};
      let resultado = {{ archivos: {json.dumps(resultados)} }};
      window.EditorServidor = {{ detectar: () => ({{}}), crearCliente: () => ({{
        sharepoint: async (que, c) => {{ if (c.archivos[0].item === "01NUEVA") resultado = {{ archivos: [
          Object.assign({{}}, resultado.archivos[0], {{ item: "01NUEVA", estado: "igual", en_cache: true }})] }}; return {{ descarga: "d" }}; }},
        descargaSharePoint: async () => ({{ estado: "terminada", resultado }}) }}) }};
      const fijos = () => {{ const l = document.getElementById("avisos-imagen-localizacion");
        return !l || l.hidden ? [] : l.children.map((li) => li.textContent); }};
      const poner = (hoja, valor) => {{ elPlano.hojas[hoja].rotulo.localizacion_imagen = valor; EditorPanelPreparar.alCambiarPlano(); }};
    """
    return node(f"const ARCHIVOS = {json.dumps(archivos)};" +
                DOM_FALSO.replace("const vm = require", antes + "\nconst vm = require") +
                "(async () => { const salida = await (async () => { await EditorPanelPreparar.alAbrir(); await esperar(90);" +
                f"{codigo} }})(); process.stdout.write(JSON.stringify(salida)); process.exit(0); }})();")


@con_node
def test_al_abrir_la_cambiada_queda_fija_con_su_hoja_y_se_va_al_elegirla():
    plano = _plano({}, {"localizacion_imagen": IMAGEN})
    al_abrir, elegida, deshecho = panel(plano, [_resultado()], f"""
      const uno = fijos();
      EditorPanelPreparar.alElegirImagen({json.dumps(NUEVA)}); poner(1, {json.dumps(NUEVA)}); await esperar(90);
      const dos = fijos();
      poner(1, {json.dumps(IMAGEN)}); await esperar(90);  // Ctrl+Z: el plano vuelve a nombrar la de antes
      return [uno, dos, fijos()];""")
    (texto,) = al_abrir
    assert texto.startswith("«H1» · Imagen de localización «loc.png»: cambió en SharePoint")
    assert "la versión que guardó el plano" in texto and "«Desde SharePoint…»" in texto
    assert elegida == []
    assert len(deshecho) == 1 and "se usa la actual" in deshecho[0]


@con_node
def test_reemplazada_queda_fija_si_no_se_usa_la_nueva():
    actual = _resultado()["actual"] | {"item": "01NUEVA"}
    plano = _plano({"localizacion_imagen": IMAGEN})
    (texto,) = panel(plano, [_resultado("reemplazado", actual=actual)], "return fijos();")
    assert "«H0»" in texto and "se reemplazó en SharePoint" in texto and "la copia que hay en este equipo" in texto
    (texto,) = panel(plano, [_resultado("reemplazado", actual=actual, en_cache=False)], "return fijos();")
    assert "no se puede componer" in texto
    assert panel(plano, [_resultado("reemplazado", actual=actual)],
                 "return [fijos(), elPlano.hojas[0].rotulo.localizacion_imagen.item];", usar=True) == [[], "01NUEVA"]


@con_node
def test_falta_queda_fija_y_se_va_al_elegirla_o_quitarla():
    plano = _plano({"localizacion_imagen": IMAGEN}, {"localizacion_imagen": OTRA})
    faltan = [_resultado("falta", i, en_cache=False, actual=None, version_en_cache=None) for i in (IMAGEN, OTRA)]
    uno, dos, tres = panel(plano, faltan, f"""
      const uno = fijos();
      EditorPanelPreparar.alElegirImagen({json.dumps(IMAGEN)}); poner(0, {json.dumps(IMAGEN)}); await esperar(90);
      const dos = fijos();
      poner(1, {json.dumps(LOCAL)}); await esperar(90);
      return [uno, dos, fijos()];""")
    assert ["«H0»" in uno[0], "«H1»" in uno[1]] == [True, True]
    assert all("»: no está en este equipo" in t and "Conéctese a SharePoint" in t for t in uno)
    assert len(dos) == 1 and "otra.jpg" in dos[0]
    assert tres == []


@con_node
def test_al_abrir_otro_plano_se_van_los_de_antes():
    r = panel(_plano({"localizacion_imagen": IMAGEN}), [_resultado()], f"""
      const uno = fijos().length; elPlano = {json.dumps(_plano({'localizacion_imagen': LOCAL}))};
      await EditorPanelPreparar.alAbrir(); return [uno, fijos()];""")
    assert r == [1, []]


def _por_hoja(plano, *resultados):
    return js(f"return P.avisosImagenPorHoja({json.dumps(plano)}, {json.dumps(resultados)});")


@con_node
def test_cada_hoja_con_su_version():
    """La misma imagen en dos hojas y elegida otra vez solo en una: la otra sigue con aviso."""
    plano = _plano({"localizacion_imagen": NUEVA}, {"localizacion_imagen": IMAGEN})
    r = js(f"return P.avisosImagenPorHoja({json.dumps(plano)}, P.conImagenElegida([{json.dumps(_resultado())}], "
           f"{json.dumps(NUEVA)}));")
    assert [a["hoja"] for a in r] == ["H1"] and "se usa la actual" in r[0]["texto"]


@con_node
def test_los_demas_estados():
    plano = _plano({"localizacion_imagen": IMAGEN})
    def texto(*a, **k):
        return [x["texto"] for x in _por_hoja(plano, _resultado(*a, **k))]
    assert "ya no existe en SharePoint" in texto("no_existe")[0]
    assert "aviso del servidor" in texto("error")[0]
    assert "sin conexión" in texto("sin_verificar", version_en_cache="actual")[0]
    assert texto("sin_verificar") == texto("igual") == [] and _por_hoja(plano, _resultado(tipo="tabla")) == []


@con_node
def test_la_composicion_nombra_la_reemplazada_si_usa_la_copia():
    def avisos(**k):
        return js(f"return P.avisosImagen({json.dumps(_plano({'localizacion_imagen': IMAGEN}))}, [{json.dumps(_resultado(**k))}]);")
    assert "se reemplazó en SharePoint" in avisos(estado="reemplazado")[0]
    assert "ya no existe" in avisos(estado="no_existe")[0]
    assert avisos(estado="reemplazado", en_cache=False) == []  # sin copia no se compone


def test_los_ganchos_del_editor():
    ui = (CARPETA_JS / "editor_ui.js").read_text(encoding="utf-8")
    actualizar = ui[ui.index("  function actualizar() {"):ui.index("  function calcularEtiquetas(")]
    assert "window.EditorPanelPreparar.alCambiarPlano()" in actualizar
    panel_js = (CARPETA_JS / "editor_panel_localizacion.js").read_text(encoding="utf-8")
    assert "window.EditorPanelPreparar.alElegirImagen(valor)" in panel_js
