/*
 * Ventana de un detalle (proyecto versión 10, subfase R2): lógica sin pantalla, la misma en el
 * navegador (window.EditorVentana) y en las pruebas de Node. Igual que ventana_detalle.py:
 *
 *   "ventana": {"centro_mm": [x, y], "tamano_mm": [ancho, alto], "centro_cad": [X, Y], "giro_grados": g}
 *
 * Como una ventana gráfica de AutoCAD: el RECUADRO queda quieto en la hoja y el dibujo se mueve (pan)
 * y gira dentro de él. Modelo del editor: {centro, tamano, centro_cad, giro} (mm de papel, Y arriba;
 * unidades CAD; grados). La página del paquete y su matriz cad_a_pagina [a, b, c, d, e, f] vienen
 * del catálogo del editor (x_pag = a·X + c·Y + e, y_pag = b·X + d·Y + f; página en mm, Y abajo).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorVentana = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Igual que ventana_detalle.SIGNO_GIRO (una prueba lo compara): +1 = un giro positivo gira el
  // dibujo en sentido ANTIHORARIO en el papel. Sin confirmar: se verifica en R5.
  const SIGNO_GIRO = 1;
  const TAMANO_MAXIMO_MM = 2000;
  const GIRO_MAXIMO = 360;
  const SIN_GIRO = 1e-9;
  const CLAVES = ["centro_cad", "centro_mm", "giro_grados", "tamano_mm"];
  const EPS_MM = 1e-6;
  const TOLERANCIA_MM = 0.01; // lo que la ventana puede pasarse de la página sin avisar
  // Lo que se agranda por lado (mm de papel) la envolvente que se exporta de un bloque pendiente con
  // ventana: cubre el redondeo de la ventana del Exportador. Igual que ventana_detalle (una prueba lo compara).
  const HOLGURA_ENVOLVENTE_MM = 0.5;

  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const esNumero = (v) => typeof v === "number" && isFinite(v);
  const redondear = (v, decimales) => {
    const k = Math.pow(10, decimales);
    const r = Math.round(v * k) / k;
    return r === 0 ? 0 : r; // sin «-0»
  };

  // ---------------------------------------------------------------------------------------
  // Leer y guardar.
  // ---------------------------------------------------------------------------------------

  function par(valor, clave, donde, errores, que) {
    const p = valor[clave];
    if (!(Array.isArray(p) && p.length === 2 && p.every(esNumero))) {
      errores.push(donde + ".ventana." + clave + ": se esperaba " + que + " (2 números); tiene " + JSON.stringify(p === undefined ? null : p) + ".");
      return null;
    }
    return [p[0], p[1]];
  }

  /** "ventana" de un detalle → {centro, tamano, centro_cad, giro} o null (los problemas, a `errores`). */
  function leer(valor, donde, errores) {
    if (!esObjeto(valor)) {
      errores.push(donde + ".ventana: se esperaba {\"centro_mm\", \"tamano_mm\", \"centro_cad\", \"giro_grados\"}.");
      return null;
    }
    const n = errores.length;
    for (const clave of Object.keys(valor).sort()) {
      if (!CLAVES.includes(clave)) errores.push(donde + ".ventana." + clave + ": campo no reconocido (campos válidos: " + CLAVES.join(", ") + ").");
    }
    const centro = par(valor, "centro_mm", donde, errores, "[x, y] en mm de la hoja");
    const centroCad = par(valor, "centro_cad", donde, errores, "[X, Y] en unidades del dibujo");
    const tamano = par(valor, "tamano_mm", donde, errores, "[ancho, alto] en mm");
    if (tamano && !tamano.every((v) => v > 0 && v <= TAMANO_MAXIMO_MM)) {
      errores.push(donde + ".ventana.tamano_mm: el ancho y el alto deben ser mayores que 0 y de hasta " + TAMANO_MAXIMO_MM + " mm.");
    }
    const giro = valor.giro_grados === undefined ? 0 : valor.giro_grados;
    if (!(esNumero(giro) && giro >= -GIRO_MAXIMO && giro <= GIRO_MAXIMO)) {
      errores.push(donde + ".ventana.giro_grados: se esperaba un número de " + -GIRO_MAXIMO + " a " + GIRO_MAXIMO + ".");
    }
    if (errores.length > n) return null;
    return { centro, tamano, centro_cad: centroCad, giro };
  }

  const girada = (v) => Math.abs(v.giro) > SIN_GIRO;

  /** El recuadro en la hoja [x0, y0, x1, y1] (mm de papel): no gira. */
  function rect(v) {
    const [cx, cy] = v.centro;
    const [w, h] = v.tamano;
    return [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2];
  }

  /** Redondea hacia dentro de [minimo, maximo] a 0,01 mm (componer no tolera salirse). */
  function redondearDentro(valor, minimo, maximo) {
    let r = redondear(valor, 2);
    if (r < minimo - EPS_MM) r = Math.ceil(minimo * 100 - 1e-6) / 100;
    if (r > maximo + EPS_MM) r = Math.floor(maximo * 100 + 1e-6) / 100;
    return r;
  }

  /** La ventana como va en el plano.json: tamaño a 0,01 mm, el recuadro redondeado hacia dentro
   *  de `zona`, el pan a 0,0001 unidades y el giro a 0,0001° (sin giro, sin la clave). */
  function paraGuardar(v, zona) {
    const tamano = v.tamano.map((t) => redondear(t, 2));
    const r = rect(v);
    let esquina = [redondear(r[0], 2), redondear(r[1], 2)];
    if (zona) {
      esquina = [redondearDentro(r[0], zona[0], zona[2] - tamano[0]), redondearDentro(r[1], zona[1], zona[3] - tamano[1])];
    }
    const salida = {
      centro_mm: [redondear(esquina[0] + tamano[0] / 2, 3), redondear(esquina[1] + tamano[1] / 2, 3)],
      tamano_mm: tamano,
      centro_cad: v.centro_cad.map((c) => redondear(c, 4)),
    };
    const giro = redondear(v.giro, 4);
    if (Math.abs(giro) > SIN_GIRO) salida.giro_grados = giro;
    return salida;
  }

  const clonar = (v) => ({ centro: v.centro.slice(), tamano: v.tamano.slice(), centro_cad: v.centro_cad.slice(), giro: v.giro });
  const igual = (a, b) => !!a && !!b && JSON.stringify(clonar(a)) === JSON.stringify(clonar(b));

  // ---------------------------------------------------------------------------------------
  // Geometría: CAD → página del paquete → papel (con pan y giro).
  // ---------------------------------------------------------------------------------------

  /** ¿El detalle del catálogo trae lo que hace falta para una ventana (su matriz CAD)? */
  function puedeVentana(detalle) {
    const m = detalle && detalle.cad_a_pagina;
    return Array.isArray(m) && m.length === 6 && m.every(esNumero) && Math.abs(m[0] * m[3] - m[1] * m[2]) > 1e-12 &&
      Array.isArray(detalle.tamano_pagina_mm);
  }

  const cadAPagina = (m, x, y) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];

  function paginaACad(m, px, py) {
    const det = m[0] * m[3] - m[1] * m[2];
    const u = px - m[4];
    const w = py - m[5];
    return [(m[3] * u - m[2] * w) / det, (-m[1] * u + m[0] * w) / det];
  }

  /** Ángulo en radianes, antihorario positivo en el papel (Y arriba). */
  const anguloPapel = (v) => SIGNO_GIRO * v.giro * Math.PI / 180;

  /** Gira `p` alrededor de `centro` (mm de papel, Y arriba), antihorario positivo. */
  function girar(p, centro, angulo) {
    const c = Math.cos(angulo);
    const s = Math.sin(angulo);
    const dx = p[0] - centro[0];
    const dy = p[1] - centro[1];
    return [centro[0] + c * dx - s * dy, centro[1] + s * dx + c * dy];
  }

  /** Esquina inferior izquierda de la página SIN girar, con centro_cad en el centro del recuadro
   *  (igual que ventana_detalle.origen_pagina). El giro va después, alrededor de ese centro. */
  function origenPagina(v, detalle) {
    const alto = detalle.tamano_pagina_mm[1];
    const [px, py] = cadAPagina(detalle.cad_a_pagina, v.centro_cad[0], v.centro_cad[1]);
    return [v.centro[0] - px, v.centro[1] - (alto - py)];
  }

  /** Punto de la página del paquete (mm, Y abajo) → papel, con pan y giro. */
  function paginaAPapel(v, detalle, x, y) {
    const o = origenPagina(v, detalle);
    return girar([o[0] + x, o[1] + detalle.tamano_pagina_mm[1] - y], v.centro, anguloPapel(v));
  }

  /** Punto del papel → página del paquete (mm, Y abajo): lo inverso de paginaAPapel. */
  function papelAPagina(v, detalle, x, y) {
    const o = origenPagina(v, detalle);
    const p = girar([x, y], v.centro, -anguloPapel(v));
    return [p[0] - o[0], o[1] + detalle.tamano_pagina_mm[1] - p[1]];
  }

  /** Punto del papel → CAD, a través de la ventana. */
  function papelACad(v, detalle, x, y) {
    const p = papelAPagina(v, detalle, x, y);
    return paginaACad(detalle.cad_a_pagina, p[0], p[1]);
  }

  /** Las 4 esquinas de la página del paquete en el papel (giradas): para dibujar su contorno. */
  function esquinasPagina(v, detalle) {
    const [w, h] = detalle.tamano_pagina_mm;
    return [[0, h], [w, h], [w, 0], [0, 0]].map(([x, y]) => paginaAPapel(v, detalle, x, y));
  }

  /**
   * Qué muestra el recuadro: {toca, completa}. `toca`: la página toca el recuadro (el mismo criterio
   * que componer; si no, no lo acepta: «no muestra nada del dibujo»). `completa`: todo el recuadro cae
   * dentro de la página; si no, una parte pide dibujo que no está en el paquete (sale en blanco).
   */
  function cobertura(v, detalle) {
    const [w, h] = detalle.tamano_pagina_mm;
    const esquinas = esquinasPagina(v, detalle);
    const xs = esquinas.map((p) => p[0]);
    const ys = esquinas.map((p) => p[1]);
    const r = rect(v);
    const toca = Math.min(...xs) < r[2] && Math.max(...xs) > r[0] && Math.min(...ys) < r[3] && Math.max(...ys) > r[1];
    const t = TOLERANCIA_MM;
    const completa = [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]].every(([x, y]) => {
      const p = papelAPagina(v, detalle, x, y);
      return p[0] >= -t && p[0] <= w + t && p[1] >= -t && p[1] <= h + t;
    });
    return { toca, completa };
  }

  // ---------------------------------------------------------------------------------------
  // Bloque pendiente con ventana (proyecto versión 11): todavía sin paquete.
  // ---------------------------------------------------------------------------------------

  /**
   * La región RECTA del Model Space (unidades CAD) que hay que exportar para llenar el recuadro con
   * cualquier giro: la caja de sus 4 esquinas llevadas al CAD, más `holgura` mm de papel por lado.
   * `k`: mm de papel por unidad CAD a la escala del bloque. Igual que ventana_detalle.envolvente_cad.
   */
  function envolventeCad(v, k, holgura) {
    const h = holgura === undefined ? HOLGURA_ENVOLVENTE_MM : holgura;
    const a = anguloPapel(v);
    const r = rect(v);
    const puntos = [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]].map((p) => girar(p, v.centro, -a));
    const xs = puntos.map((p) => p[0]);
    const ys = puntos.map((p) => p[1]);
    const [cx, cy] = v.centro;
    const [X, Y] = v.centro_cad;
    return [X + (Math.min(...xs) - cx - h) / k, Y + (Math.min(...ys) - cy - h) / k,
      X + (Math.max(...xs) - cx + h) / k, Y + (Math.max(...ys) - cy + h) / k];
  }

  /**
   * Un «detalle» para un bloque pendiente, sin paquete: la página que daría exportar `rectCad` a `k`
   * mm por unidad con `margen` mm alrededor (matriz solo de escala, como la del Exportador). Con él
   * sirven todas las funciones de la ventana (origenPagina, paginaAPapel, papelACad, panArrastrado…).
   * Lo que cae en el papel depende solo del pan, el giro y `k`: igual antes y después de exportar.
   */
  function detalleVirtual(rectCad, k, margen) {
    const [x0, y0, x1, y1] = rectCad;
    return { cad_a_pagina: [k, 0, 0, -k, margen - k * x0, margen + k * y1],
      tamano_pagina_mm: [(x1 - x0) * k + 2 * margen, (y1 - y0) * k + 2 * margen] };
  }

  const RECUADRO_MINIMO_MM = 1; // lo más chico que queda un lado del recuadro con los tiradores

  /** Los lados que mueve un tirador ("n", "s", "e", "o", "ne", "no", "se", "so"; como editor_recuadro). */
  const ladosDe = (t) => ({ x: t.includes("e") ? 1 : t.includes("o") ? -1 : 0, y: t.includes("n") ? 1 : t.includes("s") ? -1 : 0 });

  /** La ventana con el recuadro `r` [x0, y0, x1, y1] (mm de papel) y el dibujo QUIETO en la hoja: el pan
   *  pasa a ser el punto del dibujo que cae en el centro nuevo. */
  function conRecuadro(v, detalle, r) {
    const centro = [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2];
    return Object.assign(clonar(v), { centro, tamano: [r[2] - r[0], r[3] - r[1]],
      centro_cad: papelACad(v, detalle, centro[0], centro[1]) });
  }

  /**
   * Un tirador del recuadro arrastrado `d` = [dx, dy] mm de papel (desde la ventana `v` del comienzo):
   * los lados que mueve van en pasos de `opciones.paso` mm, sin salir de `opciones.zona` ni dejar un
   * lado de menos de 1 mm. El recuadro sigue recto en el papel y el dibujo no se mueve ni gira.
   */
  function ajustarLado(v, detalle, t, d, opciones) {
    const paso = opciones && opciones.paso > 0 ? opciones.paso : 0;
    const zona = opciones && opciones.zona;
    const enPasos = (x) => (paso ? Math.round(x / paso) * paso : x);
    const l = ladosDe(t);
    const r = rect(v);
    if (l.x > 0) r[2] = Math.max(r[0] + RECUADRO_MINIMO_MM, Math.min(r[2] + enPasos(d[0]), zona ? zona[2] : Infinity));
    if (l.x < 0) r[0] = Math.min(r[2] - RECUADRO_MINIMO_MM, Math.max(r[0] + enPasos(d[0]), zona ? zona[0] : -Infinity));
    if (l.y > 0) r[3] = Math.max(r[1] + RECUADRO_MINIMO_MM, Math.min(r[3] + enPasos(d[1]), zona ? zona[3] : Infinity));
    if (l.y < 0) r[1] = Math.min(r[3] - RECUADRO_MINIMO_MM, Math.max(r[1] + enPasos(d[1]), zona ? zona[1] : -Infinity));
    return conRecuadro(v, detalle, r);
  }

  /** Doble clic en un tirador: los lados que mueve, hasta el borde de `zona` (el dibujo no se mueve). */
  function ladoAlBorde(v, detalle, t, zona) {
    const l = ladosDe(t);
    const r = rect(v);
    if (l.x > 0) r[2] = zona[2];
    if (l.x < 0) r[0] = zona[0];
    if (l.y > 0) r[3] = zona[3];
    if (l.y < 0) r[1] = zona[1];
    return conRecuadro(v, detalle, r);
  }

  // ---------------------------------------------------------------------------------------
  // Cambios: crear, mover el recuadro, cambiar su tamaño, pan y giro.
  // ---------------------------------------------------------------------------------------

  /** Una ventana sin giro que muestra exactamente `visible` (mm de papel) del detalle con la página
   *  en `pos`: así, al pasar a ventana, en la hoja no cambia nada. */
  function desdeColocacion(detalle, pos, visible) {
    const centro = [(visible[0] + visible[2]) / 2, (visible[1] + visible[3]) / 2];
    const alto = detalle.tamano_pagina_mm[1];
    const cad = paginaACad(detalle.cad_a_pagina, centro[0] - pos[0], pos[1] + alto - centro[1]);
    return { centro, tamano: [visible[2] - visible[0], visible[3] - visible[1]], centro_cad: cad, giro: 0 };
  }

  /** La ventana con el recuadro entero dentro de `zona` (se corre lo mínimo); null si no cabe. */
  function dentroDe(v, zona) {
    const [w, h] = v.tamano;
    if (w > zona[2] - zona[0] + EPS_MM || h > zona[3] - zona[1] + EPS_MM) return null;
    const x = Math.min(Math.max(v.centro[0] - w / 2, zona[0]), zona[2] - w);
    const y = Math.min(Math.max(v.centro[1] - h / 2, zona[1]), zona[3] - h);
    return Object.assign(clonar(v), { centro: [x + w / 2, y + h / 2] });
  }

  /** El recuadro con su esquina inferior izquierda en `esquina` (dentro de la zona). El dibujo va con
   *  él (el pan es un punto CAD): como mover una ventana gráfica en el Layout. */
  function mover(v, esquina, zona) {
    const [w, h] = v.tamano;
    return dentroDe(Object.assign(clonar(v), { centro: [esquina[0] + w / 2, esquina[1] + h / 2] }), zona);
  }

  /** Otro tamaño del recuadro con el mismo centro (y dentro de la zona); null si no cabe. */
  function conTamano(v, tamano, zona) {
    if (!(tamano.every((t) => esNumero(t) && t > 0 && t <= TAMANO_MAXIMO_MM))) return null;
    return dentroDe(Object.assign(clonar(v), { tamano: tamano.slice() }), zona);
  }

  /** Pan arrastrando: el dibujo sigue al ratón `d` = [dx, dy] mm de papel desde donde empezó
   *  (`inicio`: la ventana al empezar). El recuadro no se mueve. */
  function panArrastrado(inicio, detalle, d) {
    const cad = papelACad(inicio, detalle, inicio.centro[0] - d[0], inicio.centro[1] - d[1]);
    return Object.assign(clonar(inicio), { centro_cad: cad });
  }

  /** Lleva un ángulo a (−180, 180]. */
  function normalizarGiro(g) {
    let r = ((g + 180) % 360 + 360) % 360 - 180;
    if (r <= -180) r += 360;
    return r === 0 ? 0 : r;
  }

  /** Giro con la manija: el dibujo sigue al ratón alrededor del centro del recuadro. `giro0`: el de
   *  al empezar; `desde` y `hasta`: puntos del ratón (mm de papel). Con `deCinco`, de 5 en 5 grados;
   *  si no, de 0,1 en 0,1. */
  function giroPorManija(giro0, centro, desde, hasta, deCinco) {
    const a0 = Math.atan2(desde[1] - centro[1], desde[0] - centro[0]);
    const a1 = Math.atan2(hasta[1] - centro[1], hasta[0] - centro[0]);
    const g = normalizarGiro(giro0 + SIGNO_GIRO * (a1 - a0) * 180 / Math.PI);
    const paso = deCinco ? 5 : 0.1;
    return redondear(normalizarGiro(Math.round(g / paso) * paso), 4); // redondear al final: sin 94,10000000000002
  }

  /** Dónde va la manija de giro: fuera del recuadro, arriba del centro, girada con el dibujo. */
  function posicionManija(v, distancia) {
    const r = v.tamano[1] / 2 + distancia;
    const a = anguloPapel(v);
    return [v.centro[0] - r * Math.sin(a), v.centro[1] + r * Math.cos(a)];
  }

  /** Lee un número escrito con coma o punto decimal; null si no es un número. */
  function leerNumero(texto) {
    const t = String(texto).trim().replace(",", ".");
    if (!/^[-+]?(\d+\.?\d*|\.\d+)$/.test(t)) return null;
    const n = Number(t);
    return isFinite(n) ? n : null;
  }

  return { SIGNO_GIRO, TAMANO_MAXIMO_MM, GIRO_MAXIMO, SIN_GIRO, HOLGURA_ENVOLVENTE_MM, envolventeCad, detalleVirtual, ajustarLado, ladoAlBorde, leer, girada, rect, paraGuardar, clonar, igual,
    puedeVentana, cadAPagina, paginaACad, anguloPapel, girar, origenPagina, paginaAPapel, papelAPagina, papelACad,
    esquinasPagina, cobertura, desdeColocacion, dentroDe, mover, conTamano, panArrastrado, normalizarGiro,
    giroPorManija, posicionManija, leerNumero };
});
