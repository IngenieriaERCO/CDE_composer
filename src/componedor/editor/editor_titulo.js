/**
 * Cuadro de título de un detalle (copia de titulo_detalle.py): leer y guardar la clave "titulo"
 * del plano, el nombre que se propone y su valor inicial. Sin DOM (se prueba con Node).
 *
 * En una colocación, `c.titulo` es {texto, marco, desplazamiento_mm?} o no existe (sin cuadro).
 * Nunca se cambia por dentro: cada cambio pone un objeto nuevo (las copias de hoja comparten los
 * objetos de sus colocaciones).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorTitulo = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const CLAVES = ["desplazamiento_mm", "marco", "texto"];
  const LARGO_MAXIMO = 120;
  const DESPLAZAMIENTO_MAXIMO_MM = 2000;
  const PREFIJO = /^\d+_\d+_/;
  // Lo que agrega el nombre del paquete (titulo_detalle._SUFIJO_PAQUETE): hash, `_1-N`, `_p<6>`, `_t`, `_2`.
  const SUFIJO_PAQUETE = /(?:_[0-9a-f]{6})?_1-\d+(?:\.\d+)?(?:_p[0-9a-f]{6})?(?:_t)?(?:_\d+)?$/;

  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const esNumero = (v) => typeof v === "number" && isFinite(v);
  const r2 = (v) => Math.round(v * 100) / 100;
  /** Los espacios de un texto como `" ".join(texto.split())` de Python. */
  const limpio = (t) => t.split(/\s+/).filter(Boolean).join(" ");

  /**
   * La clave "titulo" de un detalle, pendiente o zona → {texto, marco, desplazamiento_mm?}, o null
   * con el problema en `errores` (los mismos casos que titulo_detalle.leer_titulo).
   */
  function leer(valor, donde, errores) {
    const aqui = donde + ".titulo";
    if (!esObjeto(valor)) return errores.push(aqui + ": se esperaba {\"texto\": \"...\", \"marco\": true}."), null;
    const otra = Object.keys(valor).sort().find((k) => !CLAVES.includes(k));
    if (otra) return errores.push(aqui + "." + otra + ": clave desconocida (se admiten " + CLAVES.join(", ") + ")."), null;
    const texto = valor.texto;
    if (typeof texto !== "string" || !texto.trim()) {
      return errores.push(aqui + ".texto: se esperaba el nombre del detalle (un texto no vacío)."), null;
    }
    if (/[\r\n]/.test(texto)) return errores.push(aqui + ".texto: va en una sola línea."), null;
    if (texto.trim().length > LARGO_MAXIMO) {
      return errores.push(aqui + ".texto: tiene " + texto.trim().length + " caracteres; el máximo es " + LARGO_MAXIMO + "."), null;
    }
    if (valor.marco !== undefined && typeof valor.marco !== "boolean") {
      return errores.push(aqui + ".marco: se esperaba true o false."), null;
    }
    const d = valor.desplazamiento_mm;
    if (d !== undefined && !(Array.isArray(d) && d.length === 2 &&
        d.every((v) => esNumero(v) && Math.abs(v) <= DESPLAZAMIENTO_MAXIMO_MM))) {
      return errores.push(aqui + ".desplazamiento_mm: se esperaba [x, y] con 2 números de mm."), null;
    }
    const t = { texto: limpio(texto), marco: valor.marco !== false };
    if (d !== undefined) t.desplazamiento_mm = [d[0], d[1]];
    return t;
  }

  /** La clave "titulo" para el plano.json (lo contrario de `leer`). */
  function paraGuardar(t) {
    const g = { texto: t.texto, marco: t.marco !== false };
    if (t.desplazamiento_mm) g.desplazamiento_mm = [r2(t.desplazamiento_mm[0]), r2(t.desplazamiento_mm[1])];
    return g;
  }

  /** ¿Se guardaría igual? (para conservar tal cual un detalle que no se tocó). */
  function igual(a, b) {
    if (!a || !b) return !a && !b;
    return JSON.stringify(paraGuardar(a)) === JSON.stringify(paraGuardar(b));
  }

  /**
   * El nombre que se propone (titulo_detalle.nombre_por_defecto): sin .dxf, sin «NNN_NN_», sin el sufijo
   * del paquete («_1-500_pb4a909_t»), con
   * espacios en vez de «_», en mayúsculas y con las correcciones de palabras enteras
   * (`correcciones`: {"CIMENTACION": "CIMENTACIÓN", ...}).
   */
  function nombrePorDefecto(nombre, correcciones) {
    const base = String(nombre).trim().replace(/\.dxf$/i, "").replace(SUFIJO_PAQUETE, "").replace(PREFIJO, "");
    const arreglo = {};
    for (const [k, v] of Object.entries(correcciones || {})) arreglo[k.toUpperCase()] = v.toUpperCase();
    const palabras = base.replace(/_/g, " ").toUpperCase().split(/\s+/).filter(Boolean);
    return palabras.map((p) => (Object.prototype.hasOwnProperty.call(arreglo, p) ? arreglo[p] : p)).join(" ")
      || base.toUpperCase();
  }

  /**
   * El título de un bloque recién agregado: activado, con marco y el nombre propuesto, salvo que su
   * dibujo ya traiga su nombre y escala (la misma regla de «Mostrar escala»: `conEscala` false).
   */
  function inicial(nombre, correcciones, conEscala) {
    if (conEscala === false) return null;
    return { texto: nombrePorDefecto(nombre, correcciones), marco: true };
  }

  /** Copias con un cambio (nunca se cambia el objeto de una colocación por dentro). */
  function conTexto(t, texto) {
    return Object.assign({}, t, { texto: limpio(texto) });
  }

  function conMarco(t, marco) {
    return Object.assign({}, t, { marco: !!marco });
  }

  function conDesplazamiento(t, d) {
    const n = Object.assign({}, t);
    if (d) n.desplazamiento_mm = [r2(d[0]), r2(d[1])];
    else delete n.desplazamiento_mm;
    return n;
  }

  /**
   * El desplazamiento que deja el marco (`rect` de la posición de hoy corrido por `mover` [dx, dy])
   * dentro del área: desde su sitio de debajo (`debajo`, del mismo tamaño). Ajustado a 0,01 mm.
   */
  function desplazamientoDentro(debajo, rect, mover, area) {
    let dx = rect[0] + mover[0] - debajo[0];
    let dy = rect[1] + mover[1] - debajo[1];
    const ancho = debajo[2] - debajo[0];
    const alto = debajo[3] - debajo[1];
    // El marco [debajo + d] dentro del área (si no cabe entero, pegado al borde izquierdo / inferior).
    dx = Math.max(area[0] - debajo[0], Math.min(dx, area[2] - ancho - debajo[0]));
    dy = Math.max(area[1] - debajo[1], Math.min(dy, area[3] - alto - debajo[1]));
    // Redondeado hacia dentro: 0,01 mm nunca lo saca del área.
    const adentro = (v, min, max) => Math.min(Math.max(r2(v), Math.ceil(min * 100 - 1e-6) / 100),
      Math.floor(max * 100 + 1e-6) / 100);
    return [adentro(dx, area[0] - debajo[0], area[2] - ancho - debajo[0]),
      adentro(dy, area[1] - debajo[1], area[3] - alto - debajo[1])];
  }

  return {
    CLAVES, LARGO_MAXIMO, leer, paraGuardar, igual, nombrePorDefecto, inicial, conTexto, conMarco,
    conDesplazamiento, desplazamientoDentro,
  };
});
