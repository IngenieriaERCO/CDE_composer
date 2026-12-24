/*
 * Proyecto de varias hojas en UN archivo (plano versión 8, subfase 8b; 9 con tablas, 10 con ventanas): lógica sin pantalla,
 * la misma en el navegador y en las pruebas de Node. Igual que plano_proyecto.py:
 *
 *   {"version": 8, "formato", "plantilla", "dxf": [...], "ortofoto": {...},
 *    "hojas": [{"nombre", "detalles", "zonas": [{"dxf": id, ...}], "rosa_vientos", "rotulo",
 *               "copiado_de"}]}
 *
 * Cada hoja se lee y se escribe con lo de siempre (EditorLogica.leerPlano / objetoPlano) como si
 * fuera un plano versión 7; aquí solo se arma y se desarma el proyecto. Hoja, de y número de plano
 * salen de la posición de la hoja (como hojas_proyecto.automaticos_de_lista).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorProyecto = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const enNode = typeof module === "object" && module.exports;
  const L = enNode ? require("./editor_logica.js") : self.EditorLogica;
  const O = enNode ? require("./editor_ortofoto.js") : self.EditorOrtofoto;
  const B = enNode ? require("./editor_bloques.js") : self.EditorBloques;

  const VERSION = 8;
  // Versión 9 = la 8 más "tablas" (tablas de Excel) en cada hoja; solo si alguna hoja las tiene.
  const VERSION_TABLAS = 9;
  // Versión 10 = la 9 más "ventana" (recuadro fijo con pan y giro) en los detalles y "rosas" (de 8 puntas)
  // en las hojas; solo si alguna hoja usa una de las dos.
  const VERSION_VENTANAS = 10;
  // Versión 11 = la 10 más "ventana" en una zona BORRADOR (un bloque pendiente con pan y giro); solo si
  // algún borrador la tiene. Igual que plano_proyecto.VERSION_BORRADOR_GIRADO.
  const VERSION_BORRADOR_GIRADO = 11;
  // Versión 12 = la 11 más archivos de SharePoint: "sharepoint" (la carpeta del proyecto) y archivos «sp:…» con
  // "item", "quickxor" y "modificado" (plano_sharepoint.py). Se escribe solo si algún archivo es «sp:».
  const VERSION_SHAREPOINT = 12;
  // Versión 13 = la 12 más la imagen de localización «sp:» en el rótulo de cada hoja (imagen_sharepoint.py). Se escribe
  // solo si alguna hoja la tiene.
  const VERSION_IMAGEN_SP = 13;
  // Versión 14 = la 13 más "orden" en una hoja: detalles y tablas en una sola pila (editor_pila.js). Se escribe solo si
  // en alguna hoja una tabla queda debajo de un detalle.
  const VERSION_ORDEN = 14;
  const VERSION_MAXIMA = 14; // como versiones_plano.VERSION_MAXIMA
  const VERSIONES = [VERSION, VERSION_TABLAS, VERSION_VENTANAS, VERSION_BORRADOR_GIRADO, VERSION_SHAREPOINT,
    VERSION_IMAGEN_SP, VERSION_ORDEN];
  const conVentanas = (version) => version >= VERSION_VENTANAS && version <= VERSION_MAXIMA;
  const conBorradorGirado = (version) => version >= VERSION_BORRADOR_GIRADO && version <= VERSION_MAXIMA;
  const esSp = (archivo) => typeof archivo === "string" && archivo.startsWith("sp:");

  /** Los campos del rótulo de una hoja que guardan un archivo «sp:» (la imagen de localización): [[campo, valor]]. */
  function imagenesSp(hoja) {
    const rotulo = esObjeto(hoja) && esObjeto(hoja.rotulo) ? hoja.rotulo : {};
    return Object.entries(rotulo).filter(([, v]) => esObjeto(v) && esSp(v.archivo));
  }

  /** Lo que no vale de las imágenes «sp:» de una hoja: antes de la versión 13 no existen; cada una lleva sus ids. */
  function erroresImagenSp(proyecto, hoja) {
    const errores = [];
    for (const [campo, v] of imagenesSp(hoja)) {
      if (proyecto.version < VERSION_IMAGEN_SP) {
        errores.push("rotulo." + campo + ": una imagen de SharePoint («sp:») solo existe en la versión 13 del proyecto.");
      } else if (typeof v.item !== "string" || !v.item) {
        errores.push("rotulo." + campo + ".item: se esperaba el id del archivo en SharePoint.");
      } else if (typeof v.drive !== "string" || !v.drive) {
        errores.push("rotulo." + campo + ".drive: se esperaba el id de la biblioteca de SharePoint.");
      }
    }
    return errores;
  }

  /** El aviso de un plano de un Componedor más nuevo (como versiones_plano.mas_nueva), o null. */
  function masNueva(version) {
    if (!Number.isInteger(version) || version <= VERSION_MAXIMA) return null;
    return "Este plano es de una versión más nueva del Componedor (versión " + version + "; este Componedor " +
      "entiende hasta la " + VERSION_MAXIMA + "): actualícelo.";
  }
  const T = enNode ? require("./editor_tablas.js") : self.EditorTablas;
  const PL = enNode ? require("./editor_pila.js") : self.EditorPila; // la pila de detalles y tablas (versión 14)
  const RS = enNode ? require("./editor_rosas.js") : self.EditorRosas; // rosas de 8 puntas (R3, versión 10)
  const clonar = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

  /** La hoja `h` de un proyecto como un plano versión 7 (lo del proyecto + lo suyo). */
  function planoDeHoja(proyecto, h) {
    const plano = { version: 7, formato: proyecto.formato };
    if ("plantilla" in proyecto) plano.plantilla = proyecto.plantilla;
    const zonas = Array.isArray(h.zonas) ? h.zonas : [];
    if (Array.isArray(proyecto.dxf)) {
      plano.dxf = proyecto.dxf.map((d) => {
        const e = clonar(d);
        if (!esObjeto(e)) return e;
        delete e.zonas;
        const propias = zonas.filter((z) => esObjeto(z) && z.dxf === e.id).map((z) => {
          const sin = clonar(z);
          delete sin.dxf;
          return sin;
        });
        if (propias.length) e.zonas = propias;
        return e;
      });
    }
    if (proyecto.ortofoto !== undefined) {
      plano.ortofoto = clonar(proyecto.ortofoto);
      // La cuadrícula es de cada hoja (Fase 13); la que no la trae usa la de la ortofoto.
      if (h.cuadricula !== undefined && esObjeto(plano.ortofoto)) plano.ortofoto.cuadricula = clonar(h.cuadricula);
    }
    plano.detalles = clonar(Array.isArray(h.detalles) ? h.detalles : []);
    for (const clave of ["rosa_vientos", "rotulo", "copiado_de"]) if (h[clave] !== undefined) plano[clave] = clonar(h[clave]);
    return plano;
  }

  /**
   * Lee un plano.json para el editor: {version, hojas: [{nombre, resultado}], errores}. Un proyecto
   * versión 8 da una hoja por entrada de "hojas"; un plano de las versiones 1 a 7, una sola hoja
   * («Hoja 1»). `resultado` es lo de EditorLogica.leerPlano. Con errores no se abre nada.
   */
  function leerProyecto(texto, datos) {
    let proyecto;
    try {
      proyecto = JSON.parse(texto);
    } catch (e) {
      return { version: null, hojas: [], errores: ["El archivo no es un JSON válido: " + e.message] };
    }
    if (esObjeto(proyecto) && masNueva(proyecto.version)) {
      return { version: proyecto.version, hojas: [], errores: [masNueva(proyecto.version)] };
    }
    if (!esObjeto(proyecto) || !VERSIONES.includes(proyecto.version)) {
      const r = L.leerPlano(texto, datos);
      return { version: esObjeto(proyecto) ? proyecto.version : null, hojas: r.errores.length ? []
        : [{ nombre: "Hoja 1", resultado: r, cuadricula: cuadriculaLeida(r) }], ortofoto: r.ortofoto, errores: r.errores };
    }
    const errores = [];
    const sp = proyecto.version >= VERSION_SHAREPOINT;
    // La 14 puede no tener nada de SharePoint: entonces un detalle sin su paquete es un error, como en la 11.
    const deSp = sp && (proyecto.version < VERSION_ORDEN || proyecto.sharepoint !== undefined || tieneSp(proyecto));
    const validas = ["version", "formato", "plantilla", "dxf", "ortofoto", "hojas"].concat(sp ? ["sharepoint"] : []);
    for (const clave of Object.keys(proyecto)) {
      if (clave === "sharepoint" && !sp) errores.push("sharepoint: solo existe en la versión 12 del proyecto.");
      else if (!validas.includes(clave)) errores.push(clave + ": campo no reconocido en un proyecto (lo de cada hoja va en «hojas»).");
    }
    if (sp && proyecto.sharepoint !== undefined && !(esObjeto(proyecto.sharepoint) &&
        typeof proyecto.sharepoint.drive === "string" && typeof proyecto.sharepoint.carpeta === "string")) {
      errores.push("sharepoint: se esperaba {drive, carpeta, nombre} (la carpeta del proyecto).");
    }
    if (!Array.isArray(proyecto.hojas) || !proyecto.hojas.length) {
      errores.push("hojas: se esperaba la lista de hojas del proyecto (al menos una).");
      return { version: proyecto.version, hojas: [], errores };
    }
    const nombres = new Set();
    const zonas = new Map();
    const hojas = [];
    proyecto.hojas.forEach((h, i) => {
      const nombre = esObjeto(h) && typeof h.nombre === "string" ? h.nombre.trim() : "";
      const donde = "Hoja " + (i + 1) + (nombre ? " («" + nombre + "»)" : "");
      if (!nombre) return errores.push(donde + ": falta su «nombre».");
      if (nombres.has(nombre.toLowerCase())) return errores.push(donde + ": el nombre está repetido.");
      nombres.add(nombre.toLowerCase());
      for (const z of Array.isArray(h.zonas) ? h.zonas : []) {
        if (!esObjeto(z) || typeof z.nombre !== "string") continue;
        if (zonas.has(z.nombre)) errores.push(donde + ": la zona «" + z.nombre + "» ya es de la hoja " + zonas.get(z.nombre) + " (cada zona da un paquete).");
        else zonas.set(z.nombre, i + 1);
      }
      const r = L.leerPlano(JSON.stringify(planoDeHoja(proyecto, h)), datos,
        { ventanas: conVentanas(proyecto.version), ventanaEnZonas: conBorradorGirado(proyecto.version), sp: deSp });
      for (const e of r.errores.concat(erroresImagenSp(proyecto, h))) errores.push(donde + ": " + e);
      // Lo del proyecto queda sin la cuadrícula de la hoja: así se guarda igual si no se toca.
      if (esObjeto(r.original) && proyecto.ortofoto !== undefined) r.original.ortofoto = clonar(proyecto.ortofoto);
      const t = T.leer(esObjeto(h) ? h.tablas : undefined, { sp });
      if (esObjeto(h) && h.tablas !== undefined && proyecto.version === VERSION) {
        errores.push(donde + ": «tablas» solo existe en la versión 9 (o 10) del proyecto.");
      }
      for (const e of t.errores) errores.push(donde + ": " + e);
      const rs = RS.leer(esObjeto(h) ? h.rosas : undefined);
      if (esObjeto(h) && h.rosas !== undefined && !conVentanas(proyecto.version)) {
        errores.push(donde + ": «rosas» solo existe en la versión 10 del proyecto.");
      }
      for (const e of rs.errores) errores.push(donde + ": " + e);
      let orden = [];
      if (h.orden !== undefined && proyecto.version !== VERSION_ORDEN) {
        errores.push(donde + ": «orden» solo existe en la versión 14 del proyecto.");
      } else if (h.orden !== undefined) {
        const ids = PL.idsDeHoja(h);
        const o = PL.leer(h.orden, ids.detalles, ids.tablas);
        for (const e of o.errores) errores.push(donde + ": " + e);
        orden = o.orden;
        r.colocaciones = PL.ordenar(orden, PL.DETALLE, r.colocaciones); // también lo que no está exportado
        t.tablas = PL.ordenar(orden, PL.TABLA, t.tablas);
      }
      hojas.push({ nombre, resultado: r, tablas: t.tablas, rosas: rs.rosas, orden,
        cuadricula: cuadriculaLeida(r, esObjeto(h) ? h.cuadricula : undefined) });
    });
    const ortofoto = proyecto.ortofoto === undefined ? null : O.leerOrtofoto(proyecto.ortofoto, []);
    const sharepoint = sp && esObjeto(proyecto.sharepoint) ? clonar(proyecto.sharepoint) : null;
    return { version: proyecto.version, hojas: errores.length ? [] : hojas, ortofoto, sharepoint, errores };
  }

  /** ¿Algún archivo del proyecto es de SharePoint («sp:»): un DXF, una tabla o una imagen de localización? */
  function tieneSp(proyecto) {
    const lista = (v) => (Array.isArray(v) ? v.filter(esObjeto) : []);
    return lista(proyecto.dxf).some((d) => esSp(d.archivo)) || lista(proyecto.hojas).some((h) =>
      imagenesSp(h).length > 0 || lista(h.tablas).some((t) => esSp(t.archivo)));
  }

  /** La cuadrícula escrita en el archivo como {visible, intervalo_m} (para comparar). */
  const deEscrita = (e) => ({ visible: e.visible === true, intervalo_m: typeof e.intervalo_m === "number" ? e.intervalo_m : null });

  /** La cuadrícula de una hoja leída: {visible, intervalo_m, escrita: la de su archivo o undefined}. Sin
   *  ortofoto vale la escrita: la usan los detalles con ventana y «Cuadrícula» (versión 10). */
  function cuadriculaLeida(resultado, escrita) {
    const base = !resultado.ortofoto && esObjeto(escrita) ? deEscrita(escrita) : O.cuadriculaDe(resultado.ortofoto);
    return Object.assign(base, { escrita: clonar(escrita) });
  }

  /** "cuadricula" de la hoja para guardar; undefined si es la del proyecto y no la traía escrita. Sin
   *  ortofoto solo se guarda si algún detalle de la hoja la usa (`conCasilla`: «Cuadrícula», versión 10). */
  function cuadriculaParaGuardar(c, ortofoto, conCasilla) {
    if (!c || (!ortofoto && !conCasilla)) return undefined;
    if (esObjeto(c.escrita) && O.igualCuadricula(c, deEscrita(c.escrita))) return clonar(c.escrita);
    if (c.escrita === undefined && O.igualCuadricula(c, O.cuadriculaDe(ortofoto || null))) return undefined;
    const s = { visible: c.visible };
    if (c.intervalo_m !== null) s.intervalo_m = c.intervalo_m;
    return s;
  }

  /**
   * El objeto plano.json versión 8 del proyecto. `hojas`: [{nombre, colocaciones, extra, cuadricula, orden}] con el
   * `extra` de EditorLogica.objetoPlano de cada hoja (rosa, rotulo, original, copiado); `comun`:
   * {ortofoto, sharepoint}. Los DXF reciben el mismo id en todas las hojas (mismo sha256 = mismo DXF). Con algún
   * archivo «sp:» (de SharePoint) es la versión 12 (la 13 si es una imagen de
   * localización), con "sharepoint" solo si el plano la traía (las referencias
   * «sp:» se bastan solas); sin ninguno, se escribe como antes. Si en alguna hoja una tabla queda debajo de un
   * detalle es la 14, y esa hoja lleva su «orden». `comun.ordenSiempre`: el orden de todas las hojas (para deshacer,
   * no para guardar).
   */
  function objetoProyecto(hojas, datos, comun) {
    comun = comun || {};
    const dxfs = [];
    for (const h of hojas) {
      for (const c of h.colocaciones) {
        if (c.bloque && c.bloque.dxf) dxfs.push(c.bloque.dxf);
        else if (c.zona && c.zona.dxf) dxfs.push(c.zona.dxf);
      }
    }
    B.asignarIdsDxf(dxfs);
    const salida = { version: VERSION };
    const lista = new Map();
    const hojasSalida = [];
    hojas.forEach((h, i) => {
      const o = L.objetoPlano(h.colocaciones, datos, Object.assign({}, h.extra || {}, { ortofoto: comun.ortofoto || null }));
      if (i === 0) {
        salida.formato = o.formato;
        if ("plantilla" in o) salida.plantilla = o.plantilla;
      }
      const hoja = { nombre: h.nombre, detalles: o.detalles };
      const zonas = [];
      for (const d of o.dxf || []) {
        const e = clonar(d);
        for (const z of e.zonas || []) zonas.push(Object.assign({ dxf: e.id }, z));
        delete e.zonas;
        if (!lista.has(e.id)) lista.set(e.id, e);
      }
      if (zonas.length) hoja.zonas = zonas;
      const conCasilla = o.detalles.some((d) => esObjeto(d) && d.cuadricula === true);
      const cuadricula = cuadriculaParaGuardar(h.cuadricula, comun.ortofoto, conCasilla);
      if (cuadricula !== undefined) hoja.cuadricula = cuadricula;
      if (o.rosa_vientos !== undefined) hoja.rosa_vientos = o.rosa_vientos;
      if (o.rotulo !== undefined) hoja.rotulo = o.rotulo;
      if (o.copiado_de !== undefined) hoja.copiado_de = o.copiado_de;
      if (h.tablas && h.tablas.length) hoja.tablas = h.tablas;
      if (h.rosas && h.rosas.length) hoja.rosas = h.rosas; // ya como para guardar (RS.paraGuardar)
      const orden = PL.paraGuardar(h.orden, h.colocaciones, hoja);
      if (comun.ordenSiempre || PL.tablaDebajo(orden)) hoja.orden = orden;
      if (comun.ortofoto && o.ortofoto && salida.ortofoto === undefined) salida.ortofoto = o.ortofoto;
      hojasSalida.push(hoja);
    });
    if (lista.size) salida.dxf = [...lista.values()];
    salida.hojas = hojasSalida;
    if (hojasSalida.some((h) => h.tablas)) salida.version = VERSION_TABLAS;
    if (hojasSalida.some((h) => h.rosas || h.detalles.some((d) => esObjeto(d) && d.ventana !== undefined))) {
      salida.version = VERSION_VENTANAS;
    }
    if (hojasSalida.some((h) => (h.zonas || []).some((z) => z.ventana !== undefined))) salida.version = VERSION_BORRADOR_GIRADO;
    const conImagen = hojasSalida.some((h) => imagenesSp(h).length > 0);
    const conSp = tieneSp(salida);
    const conOrden = hojasSalida.some((h) => h.orden !== undefined);
    if (conSp) {
      const ordenada = {};
      for (const [k, v] of Object.entries(salida)) {
        ordenada[k] = v;
        if (esObjeto(comun.sharepoint) && k === (salida.plantilla !== undefined ? "plantilla" : "formato")) {
          ordenada.sharepoint = clonar(comun.sharepoint);
        }
      }
      ordenada.version = conOrden ? VERSION_ORDEN : conImagen ? VERSION_IMAGEN_SP : VERSION_SHAREPOINT;
      return ordenada;
    }
    if (conOrden) salida.version = VERSION_ORDEN;
    return salida;
  }

  function serializarProyecto(hojas, datos, comun) {
    return JSON.stringify(objetoProyecto(hojas, datos, comun), null, 2).replace(/\r\n/g, "\n") + "\n";
  }

  /** «Hoja N» con el primer N (desde 2) que no está en `usados` (sin mayúsculas). */
  function nombreHojaNueva(usados) {
    const u = new Set((usados || []).map((n) => String(n).toLowerCase()));
    for (let n = 2; n < 10000; n++) if (!u.has(("Hoja " + n).toLowerCase())) return "Hoja " + n;
    return "Hoja";
  }

  /** El número con su último grupo de cifras sumado en 1 (como hojas_proyecto.siguiente_numero). */
  function siguienteNumero(numero) {
    if (typeof numero !== "string") return null;
    const m = /(\d+)(?!.*\d)/.exec(numero);
    if (!m) return null;
    return numero.slice(0, m.index) + String(Number(m[1]) + 1).padStart(m[1].length, "0") + numero.slice(m.index + m[1].length);
  }

  const escrito = (v) => (typeof v === "number" ? String(v) : typeof v === "string" && v.trim() ? v.trim() : null);

  /** {campo: valor} automáticos de la hoja `posicion` (lo escrito a mano manda). `rotulos`: los de
   *  todas las hojas en orden; `campos`: {campo: "hoja_actual" | "total_hojas" | "numero_siguiente"}. */
  function automaticosDeLista(rotulos, posicion, campos) {
    const actual = rotulos[posicion] || {};
    const salida = {};
    for (const [campo, tipo] of Object.entries(campos || {})) {
      if (escrito(actual[campo]) !== null) continue;
      if (tipo === "hoja_actual") salida[campo] = String(posicion + 1);
      else if (tipo === "total_hojas") salida[campo] = String(rotulos.length);
      else if (tipo === "numero_siguiente") {
        for (let i = posicion - 1, pasos = 1; i >= 0; i--, pasos++) {
          let n = escrito((rotulos[i] || {})[campo]);
          if (n === null) continue;
          for (let k = 0; k < pasos && n !== null; k++) n = siguienteNumero(n);
          if (n !== null) salida[campo] = n;
          break;
        }
      }
    }
    return salida;
  }

  /** Nombre sugerido al guardar: el del proyecto abierto; un plano viejo o un índice, otro
   *  nombre que no pisa el original («<nombre>_proyecto.json»). */
  function nombreParaGuardar(archivo, viejo) {
    if (!archivo) return "proyecto.json";
    const base = String(archivo).replace(/\.hojas\.json$/i, "").replace(/\.json$/i, "");
    return viejo ? base + "_proyecto.json" : base + ".json";
  }

  /** Al duplicar una hoja: los nombres de sus zonas (borradores y exportadas) cambian para no
   *  repetirse en el proyecto. `usados`: los nombres de zona de todas las hojas. */
  function nombreZonaLibre(nombre, usados) {
    return L.idUnico(nombre, usados);
  }

  return { VERSION, VERSION_TABLAS, VERSION_VENTANAS, VERSION_BORRADOR_GIRADO, VERSION_SHAREPOINT, VERSION_IMAGEN_SP, VERSION_ORDEN,
    VERSION_MAXIMA,
    VERSIONES, masNueva, esSp, planoDeHoja, leerProyecto, objetoProyecto, serializarProyecto, nombreHojaNueva,
    siguienteNumero, automaticosDeLista, nombreParaGuardar, nombreZonaLibre };
});
