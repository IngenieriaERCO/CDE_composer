/*
 * Editor de planos — «Sacar convención de la hoja» (Convenciones): lo que se ve en un rectángulo de la
 * hoja se guarda como símbolo de la biblioteca, literal (como Impr Pant), vector. Lógica pura (sin
 * pantalla): navegador (window.EditorSimboloHoja) y Node (module.exports), para las pruebas.
 *
 * El rectángulo va en mm de papel (origen abajo a la izquierda, Y arriba), recortado a la hoja. El
 * servidor arma la hoja como está (sin ortofoto), deja solo lo de dentro y avisa: trazos y palabras
 * que el borde corta, la ortofoto omitida, la letra más pequeña ya reducida a la casilla. El plano no
 * cambia: el símbolo va a la biblioteca y se marca después en Convenciones.
 */
(function (raiz, fabrica) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = fabrica();
  } else {
    raiz.EditorSimboloHoja = fabrica();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const ID = /^[A-Za-z0-9_-]+$/;
  const LADO_MINIMO_MM = 1; // como simbolo_hoja.LADO_MINIMO_MM: menos es un clic, no un rectángulo

  /** [x0, y0, x1, y1] (mm) entre dos esquinas {x, y}, ordenado y recortado a la hoja (ancho × alto). */
  function rectDe(a, b, anchoMm, altoMm) {
    const lim = (v, max) => Math.min(Math.max(v, 0), max);
    return [lim(Math.min(a.x, b.x), anchoMm), lim(Math.min(a.y, b.y), altoMm),
      lim(Math.max(a.x, b.x), anchoMm), lim(Math.max(a.y, b.y), altoMm)];
  }

  /** ¿Sirve como rectángulo de captura? (cada lado de al menos 1 mm). */
  function valido(rect) {
    return !!rect && rect[2] - rect[0] >= LADO_MINIMO_MM && rect[3] - rect[1] >= LADO_MINIMO_MM;
  }

  function numero(v, decimales) {
    return v.toFixed(decimales === undefined ? 1 : decimales).replace(".", ",");
  }

  /** «120,5 × 32,0 mm» (lo que mide el rectángulo mientras se dibuja). */
  function medidas(rect) {
    return numero(rect[2] - rect[0]) + " × " + numero(rect[3] - rect[1]) + " mm";
  }

  /** Lo que se manda a /api/simbolos/hoja. */
  function cuerpoCaptura(texto, hoja, rect, archivo) {
    const cuerpo = { texto, hoja, rect: rect.map((v) => Math.round(v * 1000) / 1000) };
    if (archivo) cuerpo.archivo = archivo;
    return cuerpo;
  }

  /** Los avisos de la vista previa: [{texto, ilegible}] (el de la letra pequeña, resaltado). */
  function avisos(p) {
    const ilegible = p.texto && p.texto.ilegible ? p.texto.aviso : null;
    return (p.avisos || []).map((t) => ({ texto: t, ilegible: t === ilegible }));
  }

  /** «Dibujo 120,69 × 32,81 mm · en la casilla al 17 % (20,24 × 8,36 mm) · 94 trazos». */
  function resumen(p) {
    const pct = Math.round(p.reduccion * 100);
    return "Dibujo " + numero(p.tamano_mm[0], 2) + " × " + numero(p.tamano_mm[1], 2) + " mm · " +
      (pct >= 100 ? "entra a tamaño real" : "en la casilla al " + pct + " %") +
      " (casilla " + numero(p.casilla_mm[0], 2) + " × " + numero(p.casilla_mm[1], 2) + " mm) · " + p.trazos + " trazos";
  }

  /** Px de pantalla por px del PNG de la vista previa (`pxPorMm` px por mm), para verlo como queda
   *  en la casilla a `k` px de pantalla por mm: con la reducción que le aplica componer. */
  function escalaPrevia(p, pxPorMm, k) {
    const r = typeof p.reduccion === "number" && p.reduccion > 0 ? Math.min(p.reduccion, 1) : 1;
    return k / pxPorMm * r;
  }

  /** null si el id vale; si no, por qué. */
  function revisarId(id) {
    if (!id) return "Escriba el id del símbolo.";
    if (!ID.test(id)) return "El id solo puede tener letras sin tilde, números, «_» o «-» (es el nombre de su PDF).";
    return null;
  }

  /** Un id propuesto a partir de la descripción («Paneles 3V» → «paneles_3v»). */
  function idSugerido(texto) {
    return String(texto || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
      .replace(/[^a-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "");
  }

  /** Pone `nuevos` en `lista` (la de DATOS.rotulo.simbolos, la MISMA lista): reemplaza por id o agrega al final. */
  function fusionar(lista, nuevos) {
    let cambiados = 0;
    for (const s of nuevos || []) {
      const i = lista.findIndex((x) => x.id === s.id);
      if (i < 0) {
        lista.push(s);
        cambiados++;
      } else if (JSON.stringify(lista[i]) !== JSON.stringify(s)) {
        lista[i] = s;
        cambiados++;
      }
    }
    return cambiados;
  }

  return { LADO_MINIMO_MM, rectDe, valido, medidas, cuerpoCaptura, avisos, resumen, escalaPrevia, revisarId, idSugerido, fusionar };
});
