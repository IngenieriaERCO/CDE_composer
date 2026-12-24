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

  /** Lo que se puede abrir: título, qué es, extensiones y el botón que lo hace desde este equipo. Sin `boton`, no va
   *  en el menú «Abrir»: la imagen y las notas se eligen en su panel. */
  const TIPOS = {
    plano: { titulo: "Plano", detalle: "un plano.json guardado", extensiones: [".json"], boton: "btn-abrir" },
    bloque: { titulo: "Bloque", detalle: "un dibujo DXF", extensiones: [".dxf"], boton: "btn-agregar-bloque" },
    tabla: { titulo: "Tabla", detalle: "un Excel (.xlsx)", extensiones: [".xlsx"], boton: "btn-agregar-tabla" },
    ortofoto: { titulo: "Ortofoto", detalle: "un GeoTIFF", extensiones: [".tif", ".tiff"], boton: "btn-cargar-ortofoto" },
    imagen: { titulo: "Imagen de localización", detalle: "un PNG o JPG", extensiones: [".png", ".jpg", ".jpeg"] },
    notas: { titulo: "Notas", detalle: "un archivo de texto (.txt)", extensiones: [".txt"] },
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

  // ---------------------------------------------------------------------------------------
  // Abrir un plano versión 12 en cualquier equipo (F5, R1b-3 a R1b-5): sus «sp:» a la caché, los que cambiaron
  // o se reemplazaron, y el aviso de referencias locales al guardar. Todo sobre el objeto plano.json.
  // ---------------------------------------------------------------------------------------

  const esSp = (a) => typeof a === "string" && a.startsWith("sp:");
  const nombreDe = (archivo) => String(archivo).replace(/^sp:/, "").split(/[\\/]/).pop();
  const CLAVES_VERSION = ["quickxor", "modificado"];

  /** Las tablas de un plano: las de cada hoja (versión 8 o más) o las de la hoja sola (versiones viejas). */
  function tablasDe(plano) {
    if (!plano) return [];
    if (Array.isArray(plano.hojas)) return [].concat(...plano.hojas.map((h) => (h && Array.isArray(h.tablas) ? h.tablas : [])));
    return Array.isArray(plano.tablas) ? plano.tablas : [];
  }

  /** Las hojas de un plano (versión 8 o más), o la hoja sola (versiones viejas). */
  const hojasDe = (plano) => (!plano ? [] : Array.isArray(plano.hojas) ? plano.hojas.filter(Boolean) : [plano]);

  /** Las imágenes de localización: los valores del rótulo de cada hoja que guardan un archivo ({archivo, …}). */
  const imagenesDe = (plano) => [].concat(...hojasDe(plano).map((h) => Object.values(h.rotulo || {})
    .filter((v) => v && typeof v === "object" && esTexto(v.archivo))));

  /** Lo que se manda a «preparar»: una referencia por archivo «sp:» (bloques de la lista "dxf", tablas e imágenes). */
  function referenciasSp(plano) {
    const porDefecto = plano && plano.sharepoint && esTexto(plano.sharepoint.drive) ? plano.sharepoint.drive : null;
    const salida = [];
    const vistos = new Set();
    const agregar = (tipo, e) => {
      if (!e || !esSp(e.archivo) || !esTexto(e.item)) return;
      const drive = esTexto(e.drive) ? e.drive : porDefecto;
      if (!drive) return;
      const clave = tipo + "|" + drive + "|" + e.item;
      if (vistos.has(clave)) return;
      vistos.add(clave);
      const r = { tipo, archivo: e.archivo, drive, item: e.item };
      for (const k of CLAVES_VERSION.concat(["sha256"])) if (esTexto(e[k])) r[k] = e[k];
      if (typeof e.bytes === "number") r.bytes = e.bytes;
      salida.push(r);
    };
    ((plano && plano.dxf) || []).forEach((d) => agregar("bloque", d));
    tablasDe(plano).forEach((t) => agregar("tabla", t));
    imagenesDe(plano).forEach((v) => agregar("imagen", v));
    return salida;
  }

  /** Lo que tiene una ruta de este equipo (no «sp:»), sin repetir: [{tipo, nombre}] con tipo "Bloque", "Tabla",
   *  "Imagen de localización" o "Notas" (los .txt de `rotulo.notas.archivos`). */
  function referenciasLocales(plano) {
    const salida = [];
    const vistos = new Set();
    const agregar = (tipo, archivo) => {
      if (!esTexto(archivo) || esSp(archivo) || vistos.has(tipo + "|" + archivo)) return;
      vistos.add(tipo + "|" + archivo);
      salida.push({ tipo, nombre: nombreDe(archivo) });
    };
    ((plano && plano.dxf) || []).forEach((d) => d && agregar("Bloque", d.archivo));
    tablasDe(plano).forEach((t) => t && agregar("Tabla", t.archivo));
    imagenesDe(plano).forEach((v) => agregar("Imagen de localización", v.archivo));
    hojasDe(plano).forEach((h) => {
      const notas = h.rotulo && h.rotulo.notas;
      if (notas && Array.isArray(notas.archivos)) notas.archivos.forEach((a) => agregar("Notas", a));
    });
    return salida;
  }

  const AVISO_LOCALES = "Este plano tiene referencias locales: no podrá abrirse desde SharePoint ni por otros usuarios.";

  /** «Bloque: VIA.dxf» (para la lista del aviso). */
  const textoLocal = (r) => r.tipo + ": " + r.nombre;

  /** Lo que `Componer.bat` no encontraría si el plano se guarda fuera de «editor» y «planos» (Lote B): lo que va con
   *  una ruta relativa. En textos sin rutas: ["2 detalles exportados", "Tabla: T.xlsx", …]. No cuentan: lo «sp:» ni las
   *  rutas completas; un detalle que se puede volver a exportar desde SharePoint (paquetes_faltantes.py); un DXF
   *  (componer no lo lee); una tabla guardada solo por su nombre (se busca en sus carpetas); la ortofoto que ningún
   *  detalle usa; ni el formato (`Componer.bat` usa el de componedor.json). */
  function dependeDeLaCarpeta(plano) {
    const relativa = (a) => esTexto(a) && !esSp(a) && !/^([a-z]:|[\\/])/i.test(a);
    const hojas = hojasDe(plano);
    const deSp = new Set(((plano && plano.dxf) || []).filter((d) => d && esSp(d.archivo)).map((d) => d.id));
    let exportados = 0;
    let conOrtofoto = false;
    for (const h of hojas) {
      const zonasSp = new Set((h.zonas || []).filter((z) => z && deSp.has(z.dxf)).map((z) => z.nombre));
      for (const d of (h.detalles || []).filter(Boolean)) {
        if (d.ortofoto === true) conOrtofoto = true;
        if (relativa(d.manifiesto) && !(d.origen && zonasSp.has(d.origen.zona))) exportados++;
      }
    }
    const salida = new Set();
    const agregar = (tipo, archivo) => relativa(archivo) && salida.add(textoLocal({ tipo, nombre: nombreDe(archivo) }));
    if (exportados) salida.add(exportados === 1 ? "1 detalle exportado" : exportados + " detalles exportados");
    tablasDe(plano).forEach((t) => t && /[\\/]/.test(t.archivo) && agregar("Tabla", t.archivo));
    imagenesDe(plano).forEach((v) => agregar("Imagen de localización", v.archivo));
    hojas.forEach((h) => {
      const notas = h.rotulo && h.rotulo.notas;
      if (notas && Array.isArray(notas.archivos)) notas.archivos.forEach((a) => agregar("Notas", a));
    });
    if (conOrtofoto && plano.ortofoto) agregar("Ortofoto", plano.ortofoto.archivo);
    if (plano) agregar("Plantilla", plano.plantilla);
    return [...salida];
  }

  /** El aviso de la carpeta al guardar en «Este equipo», o "" si el plano sirve igual en cualquiera. */
  function avisoCarpeta(plano) {
    const cosas = dependeDeLaCarpeta(plano);
    return cosas.length ? "Guárdelo en la carpeta editor\\ o en planos\\ del Componedor: desde otra carpeta, Componer.bat no " +
      "encontraría: " + cosas.join("; ") + "." : "";
  }

  /** Lo que se dice después de guardar en «Este equipo» (`descargado`: el navegador lo dejó en Descargas). La carpeta,
   *  solo si importa: como avisoCarpeta. */
  function mensajeGuardado(nombre, descargado, plano) {
    const importa = dependeDeLaCarpeta(plano).length > 0;
    if (descargado) {
      return "Se descargó '" + nombre + "' en la carpeta de descargas del navegador." +
        (importa ? "\nMuévalo a la carpeta editor\\ o a planos\\ del Componedor antes de componer." : "");
    }
    return "Plano guardado como '" + nombre + "'." +
      (importa ? " Verifique que quedó en la carpeta editor\\ o en planos\\ del Componedor." : "");
  }

  /** ¿Hay que dejar la copia del plano de antes? Se abrió en una versión anterior y se guarda en la 12, la 13 o la 14. */
  function necesitaCopiaV12(original, plano) {
    return !!(original && typeof original.texto === "string" && typeof original.version === "number" &&
      !original.copiado && plano && plano.version >= 12 && original.version < plano.version);
  }

  /** La línea que dice dónde quedó la copia (sin la ruta del equipo: con %LOCALAPPDATA%). */
  const textoCopiaV12 = (archivo, version) => "Copia del plano de antes (versión " + version + ") en " +
    "%LOCALAPPDATA%\\Componedor\\copias\\" + archivo + ".";

  /** Lo que dice el editor al terminar «preparar»: {lineas (avisos), reemplazados, movidos, bajados, faltan}. */
  function resumenPreparar(resultado) {
    const archivos = (resultado && resultado.archivos) || [];
    const lineas = [];
    if (resultado && resultado.sin_conexion) {
      lineas.push("SharePoint: " + resultado.sin_conexion + ". Se usa lo que ya está en este equipo.");
    }
    for (const a of archivos) {
      if (["falta", "no_existe", "error", "cambiado"].includes(a.estado) && a.mensaje) lineas.push(a.mensaje);
    }
    return {
      lineas,
      reemplazados: archivos.filter((a) => a.estado === "reemplazado" && a.actual),
      movidos: archivos.filter((a) => a.estado === "igual" && a.actual && esSp(a.actual.archivo) && a.actual.archivo !== a.archivo),
      bajados: archivos.filter((a) => a.bajado).length,
      faltan: archivos.filter((a) => a.estado === "falta").length,
    };
  }

  /** Cambia en el plano (objeto) la referencia {tipo, drive, item} por `actual` ({archivo, item, quickxor,
   *  modificado, bytes}; para un bloque, también `sha256` si se sabe). Devuelve cuántas entradas cambió. */
  function cambiarReferencia(plano, ref, actual) {
    const porDefecto = plano && plano.sharepoint && plano.sharepoint.drive;
    const lista = ref.tipo === "bloque" ? ((plano && plano.dxf) || [])
      : ref.tipo === "imagen" ? imagenesDe(plano) : tablasDe(plano);
    let n = 0;
    for (const e of lista) {
      if (!e || !esSp(e.archivo) || e.item !== ref.item || (esTexto(e.drive) ? e.drive : porDefecto) !== ref.drive) continue;
      if (esSp(actual.archivo)) e.archivo = actual.archivo;
      if (esTexto(actual.item)) e.item = actual.item;
      for (const k of CLAVES_VERSION) {
        if (esTexto(actual[k])) e[k] = actual[k];
        else delete e[k];
      }
      if (typeof actual.bytes === "number") e.bytes = actual.bytes;
      if (ref.tipo === "bloque" && esTexto(actual.sha256)) e.sha256 = actual.sha256;
      if (ref.tipo === "tabla") delete e.sha256; // la tabla nueva: su huella la pone el servidor al abrirla
      n++;
    }
    return n;
  }

  /** ¿El plano ya nombra la versión nueva (la imagen se volvió a elegir)? */
  function yaEsLaNueva(r, actual) {
    const a = actual || {};
    return r.quickxor && a.quickxor ? r.quickxor === a.quickxor : r.modificado === a.modificado && r.bytes === a.bytes;
  }

  const ELEGIR_OTRA_VEZ = "elíjala otra vez con «Desde SharePoint…» (Rótulo ▸ Imagen de localización)";

  /** Qué pasa con una imagen («» si nada), según el resultado `a` de «preparar» y la referencia `r` de su hoja. */
  function problemaImagen(a, r) {
    const copia = a.en_cache ? "se usa la copia que hay en este equipo"
      : "no está en este equipo: no se ve y el plano no se puede componer";
    const otra = a.version_en_cache === "actual";
    if (a.estado === "cambiado" && !yaEsLaNueva(r, a.actual)) {
      return otra ? "cambió en SharePoint y la versión que guardó el plano no está en este equipo: se usa la actual. " +
        "Revísela y, para quitar este aviso, " + ELEGIR_OTRA_VEZ + "."
        : "cambió en SharePoint: se usa la versión que guardó el plano. Para usar la nueva, " + ELEGIR_OTRA_VEZ + ".";
    }
    if (a.estado === "reemplazado") {
      return "se reemplazó en SharePoint por otro archivo con el mismo nombre; " + copia + ". Para usar el nuevo, " +
        ELEGIR_OTRA_VEZ + ".";
    }
    if (a.estado === "no_existe") return "ya no existe en SharePoint; " + copia + ". Para usar otra, " + ELEGIR_OTRA_VEZ + ".";
    if (a.estado === "falta") {
      return copia + ". Conéctese a SharePoint y abra otra vez el plano, o " + ELEGIR_OTRA_VEZ + ".";
    }
    if (a.estado === "error") return "no se pudo revisar en SharePoint (" + (a.mensaje || "sin detalle") + "); " + copia + ".";
    if (a.estado === "sin_verificar" && otra) {
      return "la copia de este equipo no es la versión que guardó el plano, y sin conexión no se pudo bajar. Se usa la copia.";
    }
    return "";
  }

  /** Los avisos FIJOS de las imágenes de localización para «Advertencias» del editor, de todas las hojas:
   *  [{hoja, texto}]. Salen del plano de ahora: al elegir la imagen otra vez, al quitarla o al borrar la hoja, se van. */
  function avisosImagenPorHoja(plano, resultados) {
    const salida = [];
    hojasDe(plano).forEach((h, i) => {
      for (const r of referenciasSp({ sharepoint: plano.sharepoint, hojas: [{ rotulo: h.rotulo }] })) {
        const a = (resultados || []).find((x) => x.tipo === "imagen" && x.drive === r.drive && x.item === r.item);
        const problema = a ? problemaImagen(a, r) : "";
        const hoja = esTexto(h.nombre) ? h.nombre : "Hoja " + (i + 1);
        if (problema) salida.push({ hoja, texto: "«" + hoja + "» · Imagen de localización «" + nombreDe(r.archivo) + "»: " + problema });
      }
    });
    return salida;
  }

  /** Los resultados de «preparar» después de elegir una imagen en SharePoint: en este equipo queda esa versión. Las
   *  hojas que ya la nombran no tienen aviso; otra hoja con la misma imagen y la versión de antes, sí. */
  function conImagenElegida(resultados, ref) {
    return (resultados || []).filter((a) => !(a.tipo === "imagen" && a.drive === ref.drive && a.item === ref.item))
      .concat({ tipo: "imagen", archivo: ref.archivo, drive: ref.drive, item: ref.item, estado: "cambiado",
        version_en_cache: "actual", en_cache: true, actual: ref });
  }

  /** Para «Advertencias» de la composición: las imágenes de localización que cambiaron en SharePoint y de las que se usa
   *  la versión del plano (la de este equipo), y las reemplazadas o borradas de las que se usa la copia. Si en este
   *  equipo quedó otra versión, el aviso lo da `componer`. Una que se volvió a elegir no cuenta. */
  function avisosImagen(plano, resultados) {
    const refs = referenciasSp(plano).filter((r) => r.tipo === "imagen");
    const salida = [];
    for (const a of resultados || []) {
      const r = a.tipo === "imagen" && refs.find((x) => x.drive === a.drive && x.item === a.item);
      if (!r) continue;
      const nombre = "Imagen de localización «" + nombreDe(r.archivo) + "»: ";
      if (a.estado === "cambiado" && a.version_en_cache === "plano" && !yaEsLaNueva(r, a.actual)) {
        salida.push(nombre + "cambió en SharePoint; el PDF salió con la versión que guardó el plano. Para usar la nueva, " +
          "elíjala otra vez con «Desde SharePoint…».");
      } else if (["reemplazado", "no_existe"].includes(a.estado) && a.en_cache) {
        salida.push(nombre + (a.estado === "reemplazado" ? "se reemplazó en SharePoint por otro archivo"
          : "ya no existe en SharePoint") + "; el PDF salió con la copia de este equipo.");
      }
    }
    return salida;
  }

  /** Las entradas "dxf" del plano que usan los bloques y zonas SIN exportar (de todas las hojas). `sinPaquete`: los
   *  nombres de las zonas exportadas cuyo paquete no está en este equipo (se vuelven a exportar: cuentan igual). */
  function dxfPendientes(plano, sinPaquete) {
    const faltan = new Set(Array.isArray(sinPaquete) ? sinPaquete : []);
    const ids = new Set();
    const hojas = plano && Array.isArray(plano.hojas) ? plano.hojas : (plano ? [plano] : []);
    for (const h of hojas) {
      if (!h) continue;
      const exportados = new Set();
      for (const d of h.detalles || []) {
        if (!d) continue;
        if (typeof d.manifiesto === "string") exportados.add(d.id);
        else if (d.origen && esTexto(d.origen.dxf)) ids.add(d.origen.dxf);
      }
      for (const z of h.zonas || []) {
        if (z && esTexto(z.dxf) && (!exportados.has(z.nombre) || faltan.has(z.nombre))) ids.add(z.dxf);
      }
    }
    return ((plano && plano.dxf) || []).filter((d) => d && ids.has(d.id)).map((d) => {
      const drive = esTexto(d.drive) ? d.drive : plano.sharepoint && plano.sharepoint.drive;
      return Object.assign({}, d, drive ? { drive } : {});
    });
  }

  /** Decisión B: los DXF de bloques SIN exportar cuyo archivo cambió en SharePoint y de los que este equipo solo
   *  tiene la versión actual. `pendientes`: las entradas "dxf" que usan los bloques sin exportar;
   *  `cambiados`: los resultados de «preparar» (estado «cambiado»). [{ref, actual, nombre}] */
  function soloVersionActual(pendientes, cambiados) {
    const salida = [];
    for (const d of pendientes || []) {
      const c = (cambiados || []).find((a) => a.tipo === "bloque" && a.item === d.item && a.drive === d.drive &&
        a.estado === "cambiado" && a.version_en_cache === "actual");
      if (c && !salida.some((s) => s.ref.item === c.item && s.ref.drive === c.drive)) {
        salida.push({ ref: { tipo: "bloque", drive: c.drive, item: c.item }, actual: c.actual, nombre: nombreDe(d.archivo) });
      }
    }
    return salida;
  }

  /** El aviso de un detalle que se vuelve a exportar en este equipo con el estilo elegido en el editor, porque el
   *  plano no guardaba el suyo (F5, origen del detalle exportado). `estilo`: {ctb, transparencia} o null. */
  function avisoEstiloEditor(nombre, estilo) {
    const texto = estilo && estilo.ctb ? "«" + estilo.ctb + "»" : "sin CTB";
    const transparencia = estilo && estilo.transparencia === false ? ", sin transparencia" : "";
    return "«" + nombre + "»: se exportó con el estilo " + texto + transparencia + " (el elegido en el editor): el plano " +
      "no guardaba el suyo.";
  }

  // ---------------------------------------------------------------------------------------
  // Guardar el plano en SharePoint (F5, R2a): encima del mismo archivo con su eTag (If-Match), o en otra carpeta.
  // ---------------------------------------------------------------------------------------

  /** De dónde vino (o adónde se guardó) el plano, con solo sus claves: {drive, item, etag, carpeta, en_raiz,
   *  carpeta_texto, nombre}, o null si no tiene esa forma. Vive solo en la memoria del editor (no va al plano). */
  function origenLimpio(o) {
    if (!o || !esTexto(o.drive) || !esTexto(o.item) || !esTexto(o.etag) || !esTexto(o.nombre)) return null;
    if (!o.en_raiz && !esTexto(o.carpeta)) return null;
    return { drive: o.drive, item: o.item, etag: o.etag, carpeta: esTexto(o.carpeta) ? o.carpeta : null,
      en_raiz: !!o.en_raiz, carpeta_texto: esTexto(o.carpeta_texto) ? o.carpeta_texto : "", nombre: o.nombre };
  }

  /** Las migas (sin «Sitios») de la carpeta del plano abierto: [] si no se sabe. */
  function pilaOrigen(origen) {
    const o = origenLimpio(origen);
    if (!o) return [];
    const n = nivelLimpio({ clase: "carpeta", drive: o.drive, item: o.en_raiz ? null : o.carpeta,
      texto: o.carpeta_texto || "Biblioteca" });
    return n ? [n] : [];
  }

  /** ¿Guardar en esa carpeta y con ese nombre es guardar ENCIMA del plano abierto (con su eTag)? */
  function mismoArchivo(origen, nivel, nombre) {
    const o = origenLimpio(origen);
    if (!o || !nivel || nivel.drive !== o.drive || String(nombre).toLowerCase() !== o.nombre.toLowerCase()) return false;
    return nivel.item ? nivel.item === o.carpeta : o.en_raiz;
  }

  /** Lo que se manda a «propuesta» para deducir la carpeta de entregables: [{drive, archivo}] de los «sp:». */
  const referenciasParaPropuesta = (plano) => referenciasSp(plano).map((r) => ({ drive: r.drive, archivo: r.archivo }));

  /** El cuadro cuando el archivo cambió en SharePoint (412) o ya existe uno con ese nombre (409). */
  function preguntaConflicto(nombre, estadoHttp) {
    const cambio = estadoHttp === 412;
    return {
      id: "dialogo-conflicto-sharepoint",
      titulo: cambio ? "El plano cambió en SharePoint" : "Ya existe ese archivo",
      texto: cambio ? "«" + nombre + "» cambió en SharePoint después de que usted lo abrió (otra persona u otro " +
        "equipo lo guardó)." : "Ya existe «" + nombre + "» en esa carpeta.",
      nota: "«Reemplazar de todos modos» pone su versión encima; SharePoint conserva la anterior en su historial.",
      botones: [{ texto: "Guardar como copia", valor: "copia", principal: true, id: "btn-guardar-copia" },
        { texto: "Reemplazar de todos modos", valor: "reemplazar", id: "btn-reemplazar-igual" },
        { texto: "Cancelar", valor: "cancelar", id: "btn-cancelar-conflicto" }],
    };
  }

  /** El aviso cuando no hay conexión: el plano quedó en la carpeta del editor, NO en SharePoint. */
  const textoSinConexion = (archivo) => "No hay conexión con SharePoint: el plano NO se guardó allí. Quedó una copia " +
    "en la carpeta del editor: «" + archivo + "». Use «Guardar ▸ SharePoint» cuando vuelva la conexión.";

  // ---------------------------------------------------------------------------------------
  // El PDF junto al plano (F5, R2b): el del último «Componer PDF» de ESTE mismo plano, con el mismo nombre (.pdf).
  // ---------------------------------------------------------------------------------------

  /** ¿El último PDF compuesto ({tarea, texto}) es de este mismo texto del plano? */
  const pdfVigente = (ultimo, texto) => !!(ultimo && esTexto(ultimo.tarea) && typeof texto === "string" &&
    ultimo.texto === texto);

  /** El PDF que va junto al plano: «plano.json» → «plano.pdf». */
  const nombrePdf = (nombre) => String(nombre).replace(/\.json$/i, "") + ".pdf";

  /** Lo que se revisa antes de subir los dos: [{nombre, etag}] con la versión que conoce el editor de cada uno (null si
   *  no conoce ninguna: si ya existe, es un conflicto). */
  function archivosParaRevisar(nivel, archivo, origen, origenPdf) {
    const pdf = nombrePdf(archivo);
    return [{ nombre: archivo, etag: mismoArchivo(origen, nivel, archivo) ? origenLimpio(origen).etag : null },
      { nombre: pdf, etag: mismoArchivo(origenPdf, nivel, pdf) ? origenLimpio(origenPdf).etag : null }];
  }

  /** El cuadro cuando el plano o su PDF cambiaron en SharePoint o ya existen (un solo cuadro para los dos). */
  function preguntaConflictoPar(nombres) {
    const lista = (nombres || []).map((n) => "«" + n + "»").join(" y ");
    return {
      id: "dialogo-conflicto-sharepoint",
      titulo: "Ya hay otra versión en SharePoint",
      texto: lista + (nombres && nombres.length > 1 ? " ya están" : " ya está") + " en esa carpeta con otra versión " +
        "(otra persona u otro equipo los guardó, o no se abrieron desde aquí).",
      nota: "«Guardar como copia» guarda el plano y el PDF con un nombre nuevo, el mismo para los dos. «Reemplazar de " +
        "todos modos» pone los suyos encima; SharePoint conserva las versiones anteriores en su historial.",
      botones: [{ texto: "Guardar como copia", valor: "copia", principal: true, id: "btn-guardar-copia" },
        { texto: "Reemplazar de todos modos", valor: "reemplazar", id: "btn-reemplazar-igual" },
        { texto: "Cancelar", valor: "cancelar", id: "btn-cancelar-conflicto" }],
    };
  }

  /** La pregunta cuando se pide el PDF y el que hay no es de este plano (o no hay). */
  function preguntaPdfViejo(hayUno) {
    return {
      id: "dialogo-pdf-viejo",
      titulo: "El PDF no está al día",
      texto: hayUno ? "El plano cambió después del último «Componer PDF»: ese PDF ya no es de este plano."
        : "Este plano no tiene un PDF compuesto en este editor.",
      botones: [{ texto: "Componer y guardar los dos", valor: "componer", principal: true, id: "btn-componer-y-guardar" },
        { texto: "Guardar solo el plano", valor: "plano", id: "btn-solo-plano" },
        { texto: "Cancelar", valor: "cancelar", id: "btn-cancelar-pdf-viejo" }],
    };
  }

  /** «Subiendo «x.pdf»: 12 MB de 30 MB (40 %)…» */
  function textoSubida(nombre, bytes, total) {
    const p = porcentaje(bytes, total);
    return "Subiendo «" + nombre + "» a SharePoint: " + tamanoTexto(bytes || 0) + " de " + tamanoTexto(total || 0) +
      (p === null ? "" : " (" + p + " %)") + "…";
  }

  /** El aviso que queda en el registro de la composición (decisión B). */
  const avisoVersionActual = (nombre) => "«" + nombre + "»: se usó la versión actual de SharePoint (el PDF salió " +
    "con el DXF nuevo, no con el que tenía el plano).";

  return { TIPOS, sirve, visibles, tamanoTexto, nombreDeGuardado, porcentaje, nivelLimpio, caminoDe, pilaDesde,
    referenciasSp, referenciasLocales, AVISO_LOCALES, textoLocal, avisoCarpeta, mensajeGuardado, necesitaCopiaV12, textoCopiaV12, resumenPreparar,
    cambiarReferencia, avisosImagen, avisosImagenPorHoja, conImagenElegida,
    dxfPendientes, soloVersionActual, avisoVersionActual, avisoEstiloEditor,
    origenLimpio, pilaOrigen, mismoArchivo, referenciasParaPropuesta, preguntaConflicto, textoSinConexion,
    pdfVigente, nombrePdf, archivosParaRevisar, preguntaConflictoPar, preguntaPdfViejo, textoSubida };
});
