/*
 * Editor de planos — «Abrir» y «Guardar» en SharePoint: lógica. Sin pantalla: funciona en el navegador
 * (window.EditorSharePoint) y en Node (module.exports), para probarla desde pytest. La pantalla está en
 * editor_panel_abrir.js.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorSharePoint = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** Lo que se puede abrir: título, qué es, extensiones y el botón que lo hace desde este equipo. */
  const TIPOS = {
    plano: { titulo: "Plano", detalle: "un plano.json guardado", extensiones: [".json"], boton: "btn-abrir" },
    bloque: { titulo: "Bloque", detalle: "un dibujo DXF", extensiones: [".dxf"], boton: "btn-agregar-bloque" },
    tabla: { titulo: "Tabla", detalle: "un Excel (.xlsx)", extensiones: [".xlsx"], boton: "btn-agregar-tabla" },
    ortofoto: { titulo: "Ortofoto", detalle: "un GeoTIFF", extensiones: [".tif", ".tiff"], boton: "btn-cargar-ortofoto" },
  };

  const sirve = (nombre, tipo) => TIPOS[tipo].extensiones.some((e) => String(nombre).toLowerCase().endsWith(e));

  /** Lo que se muestra de una carpeta: primero las carpetas, luego los archivos del tipo pedido
   *  (ninguno al guardar), cada grupo por nombre. */
  function visibles(entradas, tipo, soloCarpetas) {
    const orden = (a, b) => a.nombre.localeCompare(b.nombre, "es", { numeric: true, sensitivity: "base" });
    const carpetas = entradas.filter((e) => e.es_carpeta).sort(orden);
    const archivos = soloCarpetas ? [] : entradas.filter((e) => !e.es_carpeta && sirve(e.nombre, tipo)).sort(orden);
    return carpetas.concat(archivos);
  }

  function tamanoTexto(n) {
    if (typeof n !== "number") return "";
    const coma = (v) => v.toFixed(1).replace(".", ",");
    if (n >= 1024 * 1024 * 1024) return coma(n / (1024 * 1024 * 1024)) + " GB";
    if (n >= 1024 * 1024) return coma(n / (1024 * 1024)) + " MB";
    return Math.max(1, Math.round(n / 1024)) + " KB";
  }

  /** El nombre con que se sube el plano: sin caracteres que SharePoint o Windows no admiten y
   *  terminado en .json; "" si no queda nada. */
  function nombreDeGuardado(texto) {
    const limpio = String(texto || "").replace(/[<>:"/\\|?*#%\u0000-\u001f]/g, "_").trim()
      .replace(/\.json$/i, "").replace(/[. ]+$/, "").replace(/^\.+/, "");
    return limpio ? limpio + ".json" : "";
  }

  /** 0 a 100, o null si no se sabe el total. */
  const porcentaje = (bytes, total) => (total > 0 ? Math.min(100, Math.floor((100 * bytes) / total)) : null);

  // ---------------------------------------------------------------------------------------
  // Dónde abre el explorador (F5, R1b): las migas de la carpeta del último bloque (o tabla) que se abrió.
  // El servidor las guarda en carpetas.json de este equipo: solo ids y nombres, nunca una dirección.
  // ---------------------------------------------------------------------------------------

  const esTexto = (v) => typeof v === "string" && v.length > 0;

  /** Un nivel de las migas con solo sus claves, o null: {clase: "sitio", id, texto} o
   *  {clase: "carpeta", drive, item (null = la raíz de la biblioteca), texto}. */
  function nivelLimpio(n) {
    if (!n || !esTexto(n.texto)) return null;
    if (n.clase === "sitio" && esTexto(n.id)) return { clase: "sitio", id: n.id, texto: n.texto };
    if (n.clase === "carpeta" && esTexto(n.drive) && (n.item === null || n.item === undefined || esTexto(n.item))) {
      return { clase: "carpeta", drive: n.drive, item: n.item || null, texto: n.texto };
    }
    return null;
  }

  /** Las migas (sin «Sitios») que se mandan al traer un archivo desde «Explorar»; null si no llevan a una carpeta. */
  function caminoDe(pila) {
    const niveles = (pila || []).filter((n) => n && n.clase !== "sitios").map(nivelLimpio);
    if (!niveles.length || niveles.some((n) => !n) || niveles[niveles.length - 1].clase !== "carpeta") return null;
    return niveles;
  }

  /** Las migas que da el servidor (`inicio`) para empezar: [] si alguna no tiene la forma esperada. */
  function pilaDesde(camino) {
    const niveles = Array.isArray(camino) ? camino.map(nivelLimpio) : [];
    return niveles.some((n) => !n) ? [] : niveles;
  }

  return { TIPOS, sirve, visibles, tamanoTexto, nombreDeGuardado, porcentaje, nivelLimpio, caminoDe, pilaDesde };
});
