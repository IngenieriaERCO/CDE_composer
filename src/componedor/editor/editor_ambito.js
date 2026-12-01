/*
 * Editor de planos — qué campos del rótulo son «del proyecto» y cuáles «de cada hoja» (Fase 14).
 * Lógica pura: navegador (window.EditorAmbito) y Node (module.exports).
 *
 * La clasificación está en el formato (formatos/A1_ERCO.json, rotulo.de_cada_hoja y
 * rotulo.titulo_partido). Los calculados (ESCALA, REV.) no se copian nunca. Un formato sin
 * clasificación: son de cada hoja el título, los automáticos y las convenciones.
 *
 * Título partido: un solo campo en el plano.json; el renglón 1 es el título del plano (de la
 * hoja) y los demás, el proyecto. Si un título ocupa dos renglones no se puede partir: se conoce
 * porque el proyecto de las otras hojas aparece en él más abajo; se deja como está y se avisa.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorAmbito = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const TITULO = "titulo";
  const clonar = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const vacio = (v) => v === undefined || v === null || (typeof v === "string" && !v.trim()) ||
    (Array.isArray(v) && v.every(vacio)) || (esObjeto(v) && Object.values(v).every(vacio));
  /** Para comparar: sin distinguir vacíos, orden de claves ni espacios en los extremos. */
  function forma(v) {
    if (vacio(v)) return "";
    if (typeof v === "string") return v.split("\n").map((x) => x.trim()).join("\n").trim();
    if (Array.isArray(v)) return v.map(forma);
    if (esObjeto(v)) {
      const s = {};
      for (const k of Object.keys(v).sort()) if (!vacio(v[k])) s[k] = forma(v[k]);
      return s;
    }
    return v;
  }
  const igual = (a, b) => JSON.stringify(forma(a)) === JSON.stringify(forma(b));

  /** {proyecto: [campos], hoja: [campos], titulo: el campo partido o null} de la definición. */
  function ambito(definicion) {
    const campos = (definicion && definicion.campos) || {};
    const titulo = definicion && campos[definicion.titulo_partido] ? definicion.titulo_partido : null;
    const deHoja = definicion && Array.isArray(definicion.de_cada_hoja) ? definicion.de_cada_hoja : null;
    const proyecto = [];
    const hoja = [];
    for (const [nombre, c] of Object.entries(campos)) {
      if (!c || c.calculado || nombre === titulo) continue;
      const esHoja = c.automatico || (deHoja ? deHoja.includes(nombre) : nombre === TITULO || c.tipo === "convenciones");
      (esHoja ? hoja : proyecto).push(nombre);
    }
    return { proyecto, hoja, titulo };
  }

  // ---------------------------------------------------------------------------------------
  // El título partido.
  // ---------------------------------------------------------------------------------------

  const renglones = (v) => (vacio(v) ? [] : Array.isArray(v) ? v.map(String) : String(v).split("\n"));
  const sinFinal = (lista) => {
    const l = lista.slice();
    while (l.length && !l[l.length - 1].trim()) l.pop();
    return l;
  };

  /** {titulo, proyecto: "renglón 2\nrenglón 3"}. */
  function partirTitulo(v) {
    const l = sinFinal(renglones(v));
    return { titulo: l[0] || "", proyecto: l.slice(1).join("\n") };
  }

  /** El valor del campo (lista si antes era lista); undefined si no queda nada. */
  function unirTitulo(titulo, proyecto, anterior) {
    const l = sinFinal([String(titulo).replace(/\s*\n\s*/g, " ")].concat(String(proyecto).split("\n")));
    if (!l.length) return undefined;
    return Array.isArray(anterior) ? l : l.join("\n");
  }

  /** ¿El título ocupa más de un renglón? `proyectos`: el proyecto ("r2\nr3") de las otras hojas. */
  function tituloDoble(v, proyectos) {
    const q = sinFinal(renglones(v)).slice(1).map((x) => x.trim().toLowerCase());
    return (proyectos || []).some((p) => {
      const k = sinFinal(String(p).split("\n")).map((x) => x.trim().toLowerCase());
      if (!k.length) return false;
      for (let i = 1; i + k.length <= q.length; i++) if (k.every((x, j) => x === q[i + j])) return true;
      // El segundo renglón de este título empujó afuera el final del proyecto.
      return q.length > 1 && k.length > 1 && q[1] === k[0] && q[0] !== k[0];
    });
  }

  /** El proyecto del título de una hoja, sin el segundo renglón del título si lo tiene doble. */
  function proyectoDe(v, otros) {
    const p = partirTitulo(v).proyecto;
    return tituloDoble(v, otros) ? p.split("\n").slice(1).join("\n") : p;
  }

  // ---------------------------------------------------------------------------------------
  // Nueva hoja y Duplicar.
  // ---------------------------------------------------------------------------------------

  /**
   * El rótulo de una hoja nueva: lo del proyecto copiado; de cada hoja, los textos vacíos (los
   * automáticos salen solos) y las convenciones y tablas copiadas «por revisar». {rotulo, revisar}.
   * `otros`: el proyecto del título de las otras hojas (para conocer un título de dos renglones).
   */
  function rotuloNueva(rotulo, definicion, otros) {
    const a = ambito(definicion);
    const campos = (definicion && definicion.campos) || {};
    const nuevo = clonar(rotulo) || {};
    const revisar = [];
    for (const c of a.hoja) {
      if (campos[c].tipo === "texto" || campos[c].tipo === "imagen") delete nuevo[c];
      else if (!vacio(nuevo[c])) revisar.push(c);
    }
    if (a.titulo && nuevo[a.titulo] !== undefined) {
      const t = unirTitulo("", proyectoDe(nuevo[a.titulo], otros), nuevo[a.titulo]);
      if (t === undefined) delete nuevo[a.titulo];
      else nuevo[a.titulo] = t;
    }
    return { rotulo: nuevo, revisar };
  }

  /** El rótulo de una hoja duplicada: todo igual menos los automáticos (salen solos). */
  function rotuloDuplicado(rotulo, definicion) {
    const nuevo = clonar(rotulo) || {};
    for (const [nombre, c] of Object.entries((definicion && definicion.campos) || {})) {
      if (c && c.automatico) delete nuevo[nombre];
    }
    return nuevo;
  }

  // ---------------------------------------------------------------------------------------
  // «Copiar el rótulo a todas las hojas».
  // ---------------------------------------------------------------------------------------

  const firmasImagen = (rotulo) => Object.values((rotulo && rotulo.firmas) || {})
    .filter((f) => esObjeto(f) && esObjeto(f.firma) && typeof f.firma.imagen === "string").length;

  /**
   * Qué haría copiar el rótulo de `fuente` a `destinos` ([{nombre, rotulo}]):
   * {campos: [{campo, vacia (la fuente no tiene nada), cambian: [hojas], pierden: [hojas con algo
   * distinto]}], dobles: [hojas cuyo título se deja como está], firmas: cuántas firmas en imagen,
   * fuenteDoble: el título de la fuente ocupa dos renglones (no se copia)}. Solo los que cambian.
   */
  function diferencias(fuente, destinos, definicion) {
    const a = ambito(definicion);
    const f = fuente || {};
    const campos = [];
    const anotar = (campo, valorFuente, valorDe, saltar) => {
      const cambian = destinos.filter((d) => !(saltar && saltar(d)) && !igual(valorDe(d.rotulo || {}), valorFuente));
      if (cambian.length) {
        campos.push({ campo, vacia: vacio(valorFuente), cambian: cambian.map((d) => d.nombre),
          pierden: cambian.filter((d) => !vacio(valorDe(d.rotulo || {}))).map((d) => d.nombre) });
      }
    };
    let dobles = [];
    let fuenteDoble = false;
    if (a.titulo) {
      const t = (r) => (r || {})[a.titulo];
      fuenteDoble = tituloDoble(t(f), destinos.map((d) => partirTitulo(t(d.rotulo)).proyecto));
      const proyecto = partirTitulo(t(f)).proyecto;
      dobles = destinos.filter((d) => tituloDoble(t(d.rotulo), [proyecto])).map((d) => d.nombre);
      if (!fuenteDoble) anotar(a.titulo, proyecto, (r) => partirTitulo(t(r)).proyecto, (d) => dobles.includes(d.nombre));
    }
    for (const c of a.proyecto) anotar(c, f[c], (r) => r[c]);
    return { campos, dobles, fuenteDoble, firmas: firmasImagen(f) };
  }

  /** Lo que cambia en UNA hoja: [[campo, valor nuevo (undefined: se quita)]]. Nada de cada hoja. */
  function cambiosPara(fuente, destino, definicion, dif) {
    const a = ambito(definicion);
    const f = fuente || {};
    const r = destino.rotulo || {};
    const salida = a.proyecto.filter((c) => !igual(r[c], f[c])).map((c) => [c, vacio(f[c]) ? undefined : clonar(f[c])]);
    if (a.titulo && !dif.fuenteDoble && !dif.dobles.includes(destino.nombre)) {
      const p = partirTitulo(f[a.titulo]).proyecto;
      const t = partirTitulo(r[a.titulo]);
      if (!igual(t.proyecto, p)) salida.push([a.titulo, unirTitulo(t.titulo, p, r[a.titulo])]);
    }
    return salida;
  }

  return { vacio, ambito, partirTitulo, unirTitulo, tituloDoble, proyectoDe, rotuloNueva, rotuloDuplicado, firmasImagen,
    diferencias, cambiosPara };
});
