/*
 * La pila de una hoja: detalles y tablas en UN solo orden, de abajo hacia arriba (el último queda encima). Lógica sin
 * pantalla, la misma en el navegador (window.EditorPila) y en las pruebas de Node. Igual que pila_hoja.py:
 *
 *   [{"tipo": "tabla", "id": "003_PRES03"}, {"tipo": "detalle", "id": "PLANTA"}]
 *
 * «detalle» es todo lo que sale de un DXF, exportado o no: al exportar un bloque su id no cambia, así que conserva su
 * lugar. En el plano.json va en «orden» de cada hoja (versión 14), solo si una tabla queda debajo de un detalle; si no,
 * alcanza con el orden de «detalles» y «tablas», con las tablas encima (como en las versiones de antes).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorPila = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const DETALLE = "detalle";
  const TABLA = "tabla";
  const clave = (tipo, id) => tipo + ":" + id;
  const claveDe = (e) => clave(e.tipo, e.id);

  /**
   * La pila al día con lo que hay en la hoja: sale lo que ya no está y entra lo nuevo. Un detalle nuevo va justo encima
   * del que lo precede en `detalles` (uno recién agregado: encima de todos los detalles, debajo de las tablas que
   * estaban sobre ellos; el primero, debajo de todo); una tabla nueva, encima de todo. `detalles` y `tablas`: ids.
   */
  function completar(orden, detalles, tablas) {
    const hay = new Set(detalles.map((id) => clave(DETALLE, id)).concat(tablas.map((id) => clave(TABLA, id))));
    const pila = [];
    const puestos = new Set();
    for (const e of orden || []) {
      const k = claveDe(e);
      if (!hay.has(k) || puestos.has(k)) continue;
      puestos.add(k);
      pila.push({ tipo: e.tipo, id: e.id });
    }
    detalles.forEach((id, i) => {
      if (puestos.has(clave(DETALLE, id))) return;
      puestos.add(clave(DETALLE, id));
      const previo = i ? pila.findIndex((e) => e.tipo === DETALLE && e.id === detalles[i - 1]) : -1;
      pila.splice(previo + 1, 0, { tipo: DETALLE, id });
    });
    for (const id of tablas) {
      if (puestos.has(clave(TABLA, id))) continue;
      puestos.add(clave(TABLA, id));
      pila.push({ tipo: TABLA, id });
    }
    return pila;
  }

  /** Los objetos de la hoja en el orden de la pila (ya completa): [{tipo, objeto}], de abajo hacia arriba. */
  function elementos(pila, detalles, tablas) {
    return [].concat(...pila.map((e) => (e.tipo === TABLA ? tablas : detalles).filter((x) => x.id === e.id)
      .map((objeto) => ({ tipo: e.tipo, objeto }))));
  }

  /** Los `objetos` de ese tipo en el orden de la pila; los que no están en ella, al final, como venían. */
  function ordenar(pila, tipo, objetos) {
    const lugar = new Map(pila.map((e, i) => [claveDe(e), i]));
    const de = (x) => { const i = lugar.get(clave(tipo, x.id)); return i === undefined ? pila.length : i; };
    return objetos.slice().sort((a, b) => de(a) - de(b));
  }

  /** «Traer al frente» (destino > 0) o «Enviar atrás»: el elemento, encima o debajo de todos los demás. */
  function mover(pila, tipo, id, destino) {
    const es = (e) => e.tipo === tipo && e.id === id;
    const propio = pila.filter(es);
    const otros = pila.filter((e) => !es(e));
    return destino > 0 ? otros.concat(propio) : propio.concat(otros);
  }

  /** Los detalles que cambiaron de id (`ids`: Map antes → después), en el mismo lugar. */
  function renombrar(pila, ids) {
    return (pila || []).map((e) => ({ tipo: e.tipo, id: e.tipo === DETALLE && ids.has(e.id) ? ids.get(e.id) : e.id }));
  }

  /** ¿Alguna tabla queda debajo de algún detalle? (entonces el plano necesita la versión 14). */
  function tablaDebajo(pila) {
    const primera = pila.findIndex((e) => e.tipo === TABLA);
    return primera >= 0 && pila.slice(primera).some((e) => e.tipo === DETALLE);
  }

  /** «orden» leído del plano: {orden, errores}. Debe nombrar cada detalle y cada tabla una vez (como leer_orden). */
  function leer(valor, detalles, tablas) {
    if (!Array.isArray(valor)) {
      return { orden: [], errores: ["orden: se esperaba la lista de detalles y tablas, de abajo hacia arriba."] };
    }
    const hay = { [DETALLE]: new Set(detalles), [TABLA]: new Set(tablas) };
    const errores = [];
    const orden = [];
    const puestos = new Set();
    const nombre = (e) => e.tipo + " '" + e.id + "'";
    valor.forEach((e, i) => {
      const donde = "orden[" + i + "]: ";
      if (!e || typeof e !== "object" || (e.tipo !== DETALLE && e.tipo !== TABLA) || typeof e.id !== "string" ||
          Object.keys(e).length !== 2) {
        errores.push(donde + "se esperaba {\"tipo\": \"detalle\" o \"tabla\", \"id\"}.");
      } else if (!hay[e.tipo].has(e.id)) {
        errores.push(donde + "la hoja no tiene " + nombre(e) + ".");
      } else if (puestos.has(claveDe(e))) {
        errores.push(donde + nombre(e) + " va dos veces en la pila.");
      } else {
        puestos.add(claveDe(e));
        orden.push({ tipo: e.tipo, id: e.id });
      }
    });
    if (!errores.length) {
      for (const e of completar([], detalles, tablas)) {
        if (!puestos.has(claveDe(e))) errores.push("orden: falta " + nombre(e) + " (la pila nombra todos los detalles y tablas de la hoja).");
      }
    }
    return { orden: errores.length ? [] : orden, errores };
  }

  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const idDe = (x) => (esObjeto(x) ? x.id : undefined);

  /** Los ids de detalles de una hoja del plano.json: los exportados y las zonas que ninguno de ellos nombra (sin exportar). */
  function idsDeHoja(hoja) {
    const detalles = Array.isArray(hoja.detalles) ? hoja.detalles.filter(esObjeto) : [];
    const exportadas = new Set(detalles.map((d) => (esObjeto(d.origen) ? d.origen.zona : undefined)));
    const zonas = (Array.isArray(hoja.zonas) ? hoja.zonas : []).filter((z) => esObjeto(z) && !exportadas.has(z.nombre));
    return { detalles: detalles.map((d) => d.id).concat(zonas.map((z) => z.nombre)),
      tablas: (Array.isArray(hoja.tablas) ? hoja.tablas : []).map(idDe) };
  }

  /**
   * «orden» para guardar una hoja: `pila` (la del editor), sus `colocaciones` y la `hoja` ya escrita (detalles, zonas y
   * tablas). Usa los nombres del archivo (una zona sin exportar va por su nombre) y le da su lugar a lo que el editor
   * no muestra: un detalle sin su paquete en este equipo, justo encima del que lo precede en «detalles».
   */
  function paraGuardar(pila, colocaciones, hoja) {
    const escritos = idsDeHoja(hoja);
    const hay = new Set(escritos.detalles);
    const ids = new Map();
    for (const c of colocaciones) if (!hay.has(c.id) && c.bloque && c.bloque.nombre) ids.set(c.id, c.bloque.nombre);
    const detalles = colocaciones.map((c) => (ids.has(c.id) ? ids.get(c.id) : c.id));
    escritos.detalles.forEach((id, i) => {
      if (!detalles.includes(id)) detalles.splice(i ? detalles.indexOf(escritos.detalles[i - 1]) + 1 : 0, 0, id);
    });
    return completar(renombrar(pila, ids), detalles, escritos.tablas);
  }

  return { DETALLE, TABLA, completar, elementos, ordenar, mover, renombrar, tablaDebajo, leer, idsDeHoja, paraGuardar };
});
