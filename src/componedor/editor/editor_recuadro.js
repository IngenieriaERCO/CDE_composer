/*
 * Editor de planos — «Ajustar recuadro» de un bloque de «Agregar bloque»: mover un lado o una
 * esquina del recuadro para ver más o menos del dibujo, SIN cambiar la escala ni deformar. Lógica
 * pura (sin pantalla): navegador (window.EditorRecuadro) y Node (module.exports), para las pruebas.
 *
 * El recuadro es la zona del Model Space (rect CAD [x0, y0, x1, y1], unidades del dibujo). En la
 * hoja, el centro del bloque (c.centro, mm de papel) es el centro de ese rect y k = mm de papel por
 * unidad CAD (mm_por_unidad / escala). Al mover un lado, el dibujo se queda quieto en la hoja: el
 * centro se corre lo mismo que el centro del rect.
 *
 * Tiradores: "n" (arriba), "s" (abajo), "e" (derecha), "o" (izquierda) y las esquinas "ne", "no",
 * "se", "so". Papel y CAD con Y hacia arriba.
 */
(function (raiz, fabrica) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = fabrica();
  } else {
    raiz.EditorRecuadro = fabrica();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const TIRADORES = ["no", "n", "ne", "e", "se", "s", "so", "o"];
  const MINIMO_MM = 5; // el recuadro más chico, en mm de papel (sin el margen)
  const EPS = 1e-9;
  const CURSORES = { n: "ns-resize", s: "ns-resize", e: "ew-resize", o: "ew-resize", ne: "nesw-resize", so: "nesw-resize",
    no: "nwse-resize", se: "nwse-resize" };

  /** Qué lados mueve un tirador: {x: -1 (izquierdo) | 0 | 1 (derecho), y: -1 (abajo) | 0 | 1 (arriba)}. */
  function lados(t) {
    return { x: t.includes("e") ? 1 : t.includes("o") ? -1 : 0, y: t.includes("n") ? 1 : t.includes("s") ? -1 : 0 };
  }

  const alPaso = (v, paso) => (paso > 0 ? Math.round(v / paso) * paso : v);
  const centro = (r) => [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2];

  /**
   * El rect CAD al arrastrar el tirador `t` una distancia `delta` ([dx, dy], mm de papel) desde
   * `rect`. El corrimiento va en pasos de `paso` mm (el de la barra); nunca más allá de `caja` (el
   * bloque completo, con su holgura) ni más chico que `minimoMm` de papel.
   */
  function ajustar(rect, t, delta, k, opciones) {
    const o = Object.assign({ paso: 0, caja: null, minimoMm: MINIMO_MM }, opciones);
    const l = lados(t);
    const r = rect.slice();
    const min = o.minimoMm / k;
    const caja = o.caja || [-Infinity, -Infinity, Infinity, Infinity];
    const lim = [Math.min(caja[0], rect[0]), Math.min(caja[1], rect[1]), Math.max(caja[2], rect[2]), Math.max(caja[3], rect[3])];
    const d = [alPaso(delta[0], o.paso) / k, alPaso(delta[1], o.paso) / k];
    if (l.x < 0) r[0] = Math.min(Math.max(rect[0] + d[0], lim[0]), rect[2] - min);
    if (l.x > 0) r[2] = Math.max(Math.min(rect[2] + d[0], lim[2]), rect[0] + min);
    if (l.y < 0) r[1] = Math.min(Math.max(rect[1] + d[1], lim[1]), rect[3] - min);
    if (l.y > 0) r[3] = Math.max(Math.min(rect[3] + d[1], lim[3]), rect[1] + min);
    return r;
  }

  /** El centro en la hoja con el rect nuevo, para que el dibujo no se mueva. */
  function nuevoCentro(centroHoja, rectViejo, rectNuevo, k) {
    const a = centro(rectViejo);
    const b = centro(rectNuevo);
    return [centroHoja[0] + (b[0] - a[0]) * k, centroHoja[1] + (b[1] - a[1]) * k];
  }

  /** Los lados por donde el recuadro corta la tinta del dibujo: [] si la deja entera. */
  function cortes(rect, tinta) {
    if (!tinta) return [];
    const tol = 1e-6 * Math.max(1, Math.abs(tinta[2] - tinta[0]), Math.abs(tinta[3] - tinta[1]));
    const salida = [];
    if (rect[0] > tinta[0] + tol) salida.push("izquierda");
    if (rect[2] < tinta[2] - tol) salida.push("derecha");
    if (rect[1] > tinta[1] + tol) salida.push("abajo");
    if (rect[3] < tinta[3] - tol) salida.push("arriba");
    return salida;
  }

  /** ¿Es el bloque completo? */
  const esCompleto = (rect, caja) => !!caja && rect.every((v, i) => Math.abs(v - caja[i]) <= EPS * Math.max(1, Math.abs(v)) + 1e-9);

  /** Dónde va cada tirador sobre la página [x0, y0, x1, y1] (mm de papel): [{t, x, y, cursor}]. */
  function puntos(pagina) {
    const [x0, y0, x1, y1] = pagina;
    const xm = (x0 + x1) / 2;
    const ym = (y0 + y1) / 2;
    const p = { no: [x0, y1], n: [xm, y1], ne: [x1, y1], e: [x1, ym], se: [x1, y0], s: [xm, y0], so: [x0, y0], o: [x0, ym] };
    return TIRADORES.map((t) => ({ t, x: p[t][0], y: p[t][1], cursor: CURSORES[t] }));
  }

  /** El texto de los cortes para el usuario, o "". */
  function avisoCortes(lista) {
    if (!lista.length) return "";
    return "El recuadro corta el dibujo (" + lista.join(", ") + "): lo de afuera no saldrá en el plano.";
  }

  return { TIRADORES, MINIMO_MM, lados, ajustar, nuevoCentro, cortes, esCompleto, puntos, avisoCortes };
});
