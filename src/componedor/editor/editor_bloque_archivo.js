/*
 * Editor de planos — «Agregar bloque»: un DXF por bloque, completo en la hoja. Lógica pura (sin
 * pantalla): navegador (window.EditorBloqueArchivo) y Node (module.exports), para las pruebas.
 *
 * Por dentro el bloque es una zona del Model Space del tamaño de todo el dibujo (editor_zonas.js):
 * se guarda, se exporta y se compone igual. Aquí va lo propio: de qué escala es el dibujo (los
 * textos «ESCALA 1:N» que leyó el servidor), qué escala se sugiere y qué se le dice al usuario:
 *
 * - dice 1:N          → se sugiere 1:N (aunque no quepa: se avisa);
 * - dice 1:1          → está en tamaño real: 1:1 si cabe y, si no, la primera escala que quepa;
 * - no dice nada      → se pregunta; hay una propuesta, pero no se elige sola;
 * - dice varias       → se muestran todas, con la que más se repite marcada;
 * - dice 1:12,5       → el Componedor usa N entero: se pregunta.
 */
(function (raiz, fabrica) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = fabrica(require("./editor_bloques.js"));
  } else {
    raiz.EditorBloqueArchivo = fabrica(raiz.EditorBloques);
  }
})(typeof self !== "undefined" ? self : this, function (B) {
  "use strict";

  const MAX_NOMBRE = 32; // corto: en Windows la ruta entera del paquete no puede pasar de 260 letras
  const ORIGEN = "tomada del texto del dibujo";
  const escalaTexto = (n) => "1:" + String(n).replace(".", ",");

  function cita(candidato) {
    const f = (candidato.fuentes || [])[0];
    const texto = f && f.texto ? f.texto.replace(/\s*\n\s*/g, " · ").trim().slice(0, 80) : "";
    return texto ? " «" + texto + "»" : "";
  }

  /**
   * Qué escala sugerir y qué decir. textos: la respuesta del servidor ({candidatos: [{n, eje,
   * veces, fuentes}]}). Devuelve {estado: "una" | "real" | "ninguna" | "varias" | "decimal",
   * elegida: N marcado de entrada (null: el usuario tiene que elegir), propuesta: N de la primera
   * escala con la que cabe (o null), dibujo: N del dibujo (null si no se sabe o es 1:1),
   * opciones: [{n, etiqueta, veces, elegible}], mensaje}.
   */
  function analizarEscala(textos, tamanoM, margen, area) {
    const candidatos = ((textos && textos.candidatos) || []);
    const propuesta = B.escalaSugerida(tamanoM, margen, area);
    const cabe = (n) => B.cabePorTamano(B.paginaMm(tamanoM, n, margen), area);
    const opciones = candidatos.map((c) => ({ n: c.n, veces: c.veces, elegible: Number.isInteger(c.n),
      etiqueta: (c.eje ? c.eje + " " : "") + escalaTexto(c.n), eje: c.eje || null }));
    const r = { estado: "ninguna", elegida: null, propuesta, dibujo: null, opciones, mensaje: "" };
    const unica = candidatos.length === 1 && !candidatos[0].eje ? candidatos[0] : null;
    if (!candidatos.length) {
      r.mensaje = "No encontré escala en este bloque. ¿Está en 1:1 o a qué escala? Elíjala para poder ponerlo en la hoja" +
        (propuesta ? " (la primera con la que cabe es " + escalaTexto(propuesta) + ")." : ".");
    } else if (unica && unica.n === 1) {
      r.estado = "real";
      r.elegida = cabe(1) ? 1 : propuesta;
      r.mensaje = "Este bloque está en 1:1, tamaño real (escala " + ORIGEN + cita(unica) + "). " + (cabe(1)
        ? "Se sugiere 1:1." : "A 1:1 no cabe en la hoja" + (propuesta ? ": se sugiere " + escalaTexto(propuesta) +
        ", la primera con la que cabe." : "."));
    } else if (unica && !Number.isInteger(unica.n)) {
      r.estado = "decimal";
      r.dibujo = unica.n;
      r.mensaje = "Este bloque está dibujado a escala " + escalaTexto(unica.n) + " (" + ORIGEN + cita(unica) +
        "), pero el Componedor usa escalas enteras: elija cuál (por ejemplo " + escalaTexto(Math.floor(unica.n)) +
        " o " + escalaTexto(Math.ceil(unica.n)) + "). Cambiarán un poco sus dimensiones.";
    } else if (unica) {
      r.estado = "una";
      r.elegida = r.dibujo = unica.n;
      r.mensaje = "Este bloque está dibujado a escala " + escalaTexto(unica.n) + " (" + ORIGEN + cita(unica) +
        "). Se recomienda usar la misma escala para no cambiar sus dimensiones.";
    } else {
      r.estado = "varias";
      const usables = opciones.filter((o) => o.elegible);
      const marcada = usables.reduce((m, o) => (m === null || o.veces > m.veces ? o : m), null);
      if (marcada) {
        r.elegida = marcada.n;
        if (!marcada.eje) r.dibujo = marcada.n;
      }
      r.mensaje = "Este bloque trae varias escalas (" + ORIGEN + "): " + opciones.map((o) => o.etiqueta + " (" +
        o.veces + (o.veces === 1 ? " vez" : " veces") + ")").join(", ") + ". Elija una" +
        (marcada ? "; está marcada la que más se repite." : ".");
    }
    return r;
  }

  /**
   * La escala del dibujo que se guarda con el bloque (para avisar si se pone a otra): la elegida
   * si está entre las del dibujo; si no, la del análisis. null si no se sabe o si es 1:1.
   */
  function escalaDibujo(analisis, n) {
    const esSuya = analisis.opciones.some((o) => o.n === n && !o.eje);
    const d = analisis.estado === "varias" && esSuya ? n : analisis.dibujo;
    return Number.isInteger(d) && d > 1 ? d : null;
  }

  /** Cómo queda a 1:n: {texto, cabe}. */
  function textoTamano(tamanoM, n, margen, area) {
    const p = B.paginaMm(tamanoM, n, margen);
    const e = B.excesoDeTamano(p, area);
    const mm = (v) => v.toFixed(1).replace(".", ",");
    const cabe = e[0] === 0 && e[1] === 0;
    return { cabe, texto: "En la hoja a " + escalaTexto(n) + " (con holgura): " + mm(p[0]) + " × " + mm(p[1]) + " mm. " + (cabe ? "Cabe."
      : "NO CABE: sobran " + mm(e[0]) + " × " + mm(e[1]) + " mm.") };
  }

  /** El aviso si se elige otra escala que la del dibujo, o "". */
  function avisoOtraEscala(analisis, n) {
    const d = escalaDibujo(analisis, n) || (analisis.estado === "decimal" ? analisis.dibujo : null);
    if (!d || d === n) return "";
    const veces = String(Math.round(d / n * 100) / 100).replace(".", ",");
    return "El dibujo es a " + escalaTexto(d) + " y lo va a poner a " + escalaTexto(n) + ": saldrá a " + veces +
      " veces su tamaño (también los textos).";
  }

  /** El nombre del bloque en el plano (y de su paquete): el del archivo, limpio, de hasta 32
   *  letras y sin repetir los que ya se usan. */
  function nombreLibre(archivo, usados) {
    const base = String(archivo).normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/[^A-Za-z0-9._-]/g, "_").replace(/^\.+/, "") || "bloque";
    const ocupados = new Set(Array.from(usados || [], (x) => String(x).toLowerCase()));
    for (let k = 1; ; k++) {
      const fin = k === 1 ? "" : "_" + k;
      const nombre = base.slice(0, MAX_NOMBRE - fin.length) + fin;
      if (!ocupados.has(nombre.toLowerCase())) return nombre;
    }
  }

  /** ¿El DXF (su ruta en el plano) está en la carpeta de bloques o en una subcarpeta? */
  function esDeCarpeta(archivo, carpeta) {
    if (!archivo || !carpeta) return false;
    const limpia = (r) => String(r).replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
    return limpia(archivo).startsWith(limpia(carpeta) + "/");
  }

  /** ¿Solo el nombre, sin carpeta («P.dxf»)? Así guarda el plano lo bajado de SharePoint a la carpeta
   *  local del equipo (sharepoint_local.py): no lleva la ruta local, que tiene el usuario de Windows. */
  function soloNombre(archivo) {
    return typeof archivo === "string" && archivo.trim() !== "" && !/[\\/:]/.test(archivo);
  }

  /** ¿Es de «Agregar bloque»? De la carpeta de bloques, o solo el nombre (bajado de SharePoint) si NO hay
   *  un DXF con ese nombre junto al editor (`junto`: sus nombres en minúsculas): ese sería del flujo viejo
   *  «Cargar DXF», que no cambia. */
  function esBloqueDeArchivo(archivo, carpeta, junto) {
    if (typeof archivo === "string" && archivo.startsWith("sp:")) return true; // de SharePoint (F5, R1b)
    if (esDeCarpeta(archivo, carpeta)) return true;
    return !!carpeta && soloNombre(archivo) && !(junto || []).includes(archivo.toLowerCase());
  }

  /** El aviso cuando un bloque guardado solo con su nombre no está en este equipo. */
  function noEsta(nombre) {
    return "«" + nombre + "» no está en este equipo: ábralo de nuevo desde SharePoint («Abrir ▸ SharePoint»).";
  }

  /** El aviso cuando un DXF de SharePoint («sp:…», o la versión que usa el plano) no está en este equipo: el mismo
   *  texto que el servidor (cache_sharepoint.no_esta), con el nombre del archivo. */
  function noEstaSp(archivo) {
    return "«" + String(archivo).replace(/^sp:/, "").split("/").pop() + "» no está en este equipo: conéctese a " +
      "SharePoint una vez para bajarlo.";
  }

  /** El aviso de un bloque que no se pudo abrir porque no está (404), o null si no es ese caso. */
  function avisoNoEsta(archivo, estadoHttp) {
    if (estadoHttp !== 404) return null;
    if (typeof archivo === "string" && archivo.startsWith("sp:")) return noEstaSp(archivo);
    return soloNombre(archivo) ? noEsta(archivo) : null;
  }

  return { analizarEscala, escalaDibujo, textoTamano, avisoOtraEscala, nombreLibre, esDeCarpeta, escalaTexto,
    soloNombre, esBloqueDeArchivo, noEsta, noEstaSp, avisoNoEsta };
});
