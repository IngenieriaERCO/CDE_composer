/*
 * Editor de planos — rosas de 8 puntas de la hoja (proyecto versión 10, R3): la lógica, sin pantalla.
 * Funciona en el navegador (window.EditorRosas) y en Node (module.exports), para probarla desde pytest.
 *
 * En el plano.json (como rosa_detalle.py):
 *   "rosas": [{"centro_mm": [x, y], "giro_grados": 0},                          (suelta)
 *             {"centro_mm": [x, y], "detalle": "via_2", "ajuste_grados": 1.3}]   (de un detalle)
 * y "diametro_mm" opcional (sin él, el de la geometría: toda la rosa, con letras, en ~39 × 39 mm).
 *
 * Modelo del editor: {uid, centro: [x, y], diametro: número o null, giro, detalle: id o null, ajuste}.
 * `uid` es solo del editor (para seleccionarla); no se guarda. Una rosa de un detalle gira con la
 * ventana de su detalle: su giro = el de la ventana + su ajuste. `geo` es la geometría del formato
 * (formatos/rosa_8_puntas.json): centro (0, 0), Y arriba, radio de la estrella = 1.
 *
 * Reglas (las de componer): la rosa entera, con las letras, dentro del área de dibujo; la de un
 * detalle, de un detalle de la hoja.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorRosas = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const CLAVES = ["ajuste_grados", "centro_mm", "detalle", "diametro_mm", "giro_grados"];
  const DIAMETRO_MAXIMO_MM = 300;
  const DIAMETRO_MINIMO_MM = 5; // en el editor: más chica no se lee (componer acepta cualquiera > 0)
  const GIRO_MAXIMO = 360;
  // Igual que ventana_detalle.SIGNO_GIRO y EditorVentana.SIGNO_GIRO: positivo = antihorario.
  const SIGNO_GIRO = 1;
  const PREFIJO_UID = "⊕rosa"; // «⊕rosa1»: no choca con el id de un detalle o una tabla
  const esNumero = (v) => typeof v === "number" && isFinite(v);
  const esObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const r2 = (v) => Math.round(v * 100) / 100 + 0;
  const r4 = (v) => Math.round(v * 10000) / 10000 + 0;
  let siguiente = 1;

  function nuevoUid() {
    return PREFIJO_UID + siguiente++;
  }

  const esUid = (id) => typeof id === "string" && id.startsWith(PREFIJO_UID);

  /** "rosas" de una hoja → {rosas: [modelo], errores}. undefined = ninguna. */
  function leer(valor) {
    const errores = [];
    if (valor === undefined) return { rosas: [], errores };
    if (!Array.isArray(valor)) {
      errores.push("rosas: se esperaba una lista de rosas [{\"centro_mm\": [x, y], ...}].");
      return { rosas: [], errores };
    }
    const rosas = [];
    valor.forEach((r, i) => {
      const donde = "rosas[" + i + "]";
      if (!esObjeto(r)) return errores.push(donde + ": se esperaba un objeto {\"centro_mm\": [x, y], ...}.");
      const n = errores.length;
      for (const clave of Object.keys(r).sort()) {
        if (!CLAVES.includes(clave)) errores.push(donde + "." + clave + ": campo no reconocido (campos válidos: " + CLAVES.join(", ") + ").");
      }
      const c = r.centro_mm;
      if (!(Array.isArray(c) && c.length === 2 && c.every(esNumero))) {
        errores.push(donde + ".centro_mm: se esperaba [x, y] en mm de la hoja.");
      }
      const d = r.diametro_mm;
      if (d !== undefined && !(esNumero(d) && d > 0 && d <= DIAMETRO_MAXIMO_MM)) {
        errores.push(donde + ".diametro_mm: se esperaba un número mayor que 0 y de hasta " + DIAMETRO_MAXIMO_MM + " mm.");
      }
      const det = r.detalle;
      if (det !== undefined && !(typeof det === "string" && det.trim())) {
        errores.push(donde + ".detalle: se esperaba el id de un detalle de la hoja.");
      }
      if (det !== undefined && r.giro_grados !== undefined) {
        errores.push(donde + ": una rosa de un detalle no lleva «giro_grados» (sigue el giro de su ventana): use «ajuste_grados».");
      }
      if (det === undefined && r.ajuste_grados !== undefined) {
        errores.push(donde + ": «ajuste_grados» es de una rosa de un detalle (con «detalle»); una suelta lleva «giro_grados».");
      }
      for (const clave of ["giro_grados", "ajuste_grados"]) {
        const v = r[clave] === undefined ? 0 : r[clave];
        if (!(esNumero(v) && v >= -GIRO_MAXIMO && v <= GIRO_MAXIMO)) {
          errores.push(donde + "." + clave + ": se esperaba un número de " + -GIRO_MAXIMO + " a " + GIRO_MAXIMO + ".");
        }
      }
      if (errores.length > n) return;
      rosas.push({ uid: nuevoUid(), centro: c.slice(), diametro: d === undefined ? null : d,
        giro: det === undefined && r.giro_grados !== undefined ? r.giro_grados : 0,
        detalle: det === undefined ? null : det, ajuste: det !== undefined && r.ajuste_grados !== undefined ? r.ajuste_grados : 0 });
    });
    return { rosas, errores };
  }

  /** Modelo → objeto del plano.json (centro a 0,01 mm; giros a 0,0001°; lo que vale 0, sin clave). */
  function paraGuardar(r) {
    const s = { centro_mm: [r2(r.centro[0]), r2(r.centro[1])] };
    if (r.diametro !== null && r.diametro !== undefined) s.diametro_mm = r2(r.diametro);
    if (r.detalle) {
      s.detalle = r.detalle;
      if (r4(r.ajuste) !== 0) s.ajuste_grados = r4(r.ajuste);
    } else if (r4(r.giro) !== 0) {
      s.giro_grados = r4(r.giro);
    }
    return s;
  }

  const clonar = (r) => Object.assign({}, r, { uid: nuevoUid(), centro: r.centro.slice() });

  /** Giro con que se dibuja (grados): el suyo (suelta) o el de la ventana de su detalle + su ajuste.
   *  `giros`: {id del detalle: giro de su ventana}. */
  function giroDe(r, giros) {
    if (!r.detalle) return r.giro;
    const g = giros && esNumero(giros[r.detalle]) ? giros[r.detalle] : 0;
    return g + r.ajuste;
  }

  const diametroDe = (r, geo) => (r.diametro !== null && r.diametro !== undefined ? r.diametro : geo.diametro_por_defecto_mm);

  /** (x, y) de la geometría → mm de papel (Y arriba). */
  function transformacion(r, geo, giros) {
    const k = diametroDe(r, geo) / 2;
    const a = SIGNO_GIRO * giroDe(r, giros) * Math.PI / 180;
    const c = Math.cos(a) * k;
    const s = Math.sin(a) * k;
    return (x, y) => [r.centro[0] + c * x - s * y, r.centro[1] + s * x + c * y];
  }

  /** Puntos de un arco (antihorario de `desde` a `hasta`), como rosa_dxf.puntos_arco. */
  function puntosArco(arco, pasosPorVuelta) {
    const pasos = pasosPorVuelta || 72;
    const barrido = ((arco.hasta - arco.desde) % 360 + 360) % 360 || 360;
    const n = Math.max(2, Math.ceil(pasos * barrido / 360));
    const salida = [];
    for (let i = 0; i <= n; i++) {
      const t = (arco.desde + barrido * i / n) * Math.PI / 180;
      salida.push([arco.centro[0] + arco.radio * Math.cos(t), arco.centro[1] + arco.radio * Math.sin(t)]);
    }
    return salida;
  }

  /** Todos los puntos de la geometría (líneas, arcos muestreados, rellenos y letras), en sus unidades. */
  function puntosGeometria(geo) {
    if (geo._puntos) return geo._puntos;
    const p = [];
    for (const linea of geo.lineas) for (const q of linea) p.push(q);
    for (const a of geo.arcos) for (const q of puntosArco(a)) p.push(q);
    for (const r of geo.rellenos) for (const q of r) p.push(q);
    for (const letra of geo.letras) {
      for (const op of letra.trazos) for (let k = 1; k + 1 < op.length; k += 2) p.push([op[k], op[k + 1]]);
    }
    Object.defineProperty(geo, "_puntos", { value: p, enumerable: false });
    return p;
  }

  /** Lo que ocupa la rosa en la hoja: [x0, y0, x1, y1] mm de papel (como rosa_detalle.caja_en_papel). */
  function caja(r, geo, giros) {
    const t = transformacion(r, geo, giros);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of puntosGeometria(geo)) {
      const [px, py] = t(x, y);
      if (px < x0) x0 = px;
      if (px > x1) x1 = px;
      if (py < y0) y0 = py;
      if (py > y1) y1 = py;
    }
    return [x0, y0, x1, y1];
  }

  const n4 = (v) => String(Math.round(v * 10000) / 10000 + 0);

  /** La geometría como dos rutas SVG («d») en sus unidades con Y hacia ABAJO (la de la pantalla):
   *  {trazo: líneas y arcos, relleno: triángulos y letras}. La pantalla la pone con
   *  translate(centro) rotate(−giro) scale(radio). */
  function rutasSvg(geo) {
    if (geo._rutas) return geo._rutas;
    const p = (x, y) => n4(x) + " " + n4(-y);
    const trazo = [];
    for (const linea of geo.lineas) {
      trazo.push("M" + p(linea[0][0], linea[0][1]) + linea.slice(1).map((q) => "L" + p(q[0], q[1])).join(""));
    }
    for (const a of geo.arcos) {
      const barrido = ((a.hasta - a.desde) % 360 + 360) % 360 || 360;
      const punto = (g) => [a.centro[0] + a.radio * Math.cos(g * Math.PI / 180), a.centro[1] + a.radio * Math.sin(g * Math.PI / 180)];
      // Antihorario con Y arriba = horario en la pantalla (sweep 0). Una vuelta entera: dos mitades.
      const tramos = barrido >= 359.999 ? [[a.desde, a.desde + 180], [a.desde + 180, a.desde + 360]] : [[a.desde, a.desde + barrido]];
      const [x0, y0] = punto(tramos[0][0]);
      let d = "M" + p(x0, y0);
      for (const [g0, g1] of tramos) {
        const [x, y] = punto(g1);
        d += "A" + n4(a.radio) + " " + n4(a.radio) + " 0 " + (g1 - g0 > 180 ? 1 : 0) + " 0 " + p(x, y);
      }
      trazo.push(d);
    }
    const relleno = geo.rellenos.map((r) => "M" + p(r[0][0], r[0][1]) + r.slice(1).map((q) => "L" + p(q[0], q[1])).join("") + "Z");
    for (const letra of geo.letras) {
      let d = "";
      for (const op of letra.trazos) {
        if (op[0] === "m") d += "M" + p(op[1], op[2]);
        else if (op[0] === "l") d += "L" + p(op[1], op[2]);
        else if (op[0] === "c") d += "C" + p(op[1], op[2]) + " " + p(op[3], op[4]) + " " + p(op[5], op[6]);
        else if (op[0] === "h") d += "Z";
      }
      relleno.push(d);
    }
    const rutas = { trazo: trazo.join(""), relleno: relleno.join("") };
    Object.defineProperty(geo, "_rutas", { value: rutas, enumerable: false });
    return rutas;
  }

  /** El atributo `transform` del SVG (px de pantalla, Y abajo) para una rosa: `aPantalla(x, y)` lleva
   *  mm de papel a px; `escala` = px por mm. */
  function transformSvg(r, geo, giros, aPantalla, escala) {
    const [px, py] = aPantalla(r.centro[0], r.centro[1]);
    const k = diametroDe(r, geo) / 2 * escala;
    return "translate(" + n4(px) + " " + n4(py) + ") rotate(" + n4(-SIGNO_GIRO * giroDe(r, giros)) + ") scale(" + n4(k) + ")";
  }

  const dentro = (c, zona) => c[0] >= zona[0] - 1e-6 && c[1] >= zona[1] - 1e-6 && c[2] <= zona[2] + 1e-6 && c[3] <= zona[3] + 1e-6;

  /** El centro más cercano a `centro` con la rosa entera dentro de `zona` (si cabe). Redondeado a 0,01 mm
   *  HACIA DENTRO: así no queda unas milésimas fuera (componer no tiene tolerancia en eso). */
  function centroLimitado(r, geo, giros, centro, zona) {
    const prueba = Object.assign({}, r, { centro: centro.slice() });
    const c = caja(prueba, geo, giros);
    const hacia = (v, d) => (d > 0 ? Math.ceil(v * 100 - 1e-7) / 100 : d < 0 ? Math.floor(v * 100 + 1e-7) / 100 : r2(v)) + 0;
    let dx = 0, dy = 0;
    if (c[2] - c[0] <= zona[2] - zona[0]) dx = c[0] < zona[0] ? zona[0] - c[0] : c[2] > zona[2] ? zona[2] - c[2] : 0;
    if (c[3] - c[1] <= zona[3] - zona[1]) dy = c[1] < zona[1] ? zona[1] - c[1] : c[3] > zona[3] ? zona[3] - c[3] : 0;
    return [hacia(centro[0] + dx, dx), hacia(centro[1] + dy, dy)];
  }

  /**
   * Al mover el recuadro del detalle `id` (no su dibujo): sus rosas se corren lo mismo, `d` = [dx, dy] en mm,
   * y quedan enteras dentro del área. Cambia `rosas` por dentro; devuelve cuántas movió.
   */
  function llevarConDetalle(rosas, id, d, geo, giros, zona) {
    if (!id || (!d[0] && !d[1])) return 0;
    let n = 0;
    for (const r of rosas) {
      if (r.detalle !== id) continue;
      const centro = [r.centro[0] + d[0], r.centro[1] + d[1]];
      r.centro = geo ? centroLimitado(r, geo, giros, centro, zona) : [r2(centro[0]), r2(centro[1])];
      n += 1;
    }
    return n;
  }

  /** Nombre para la pantalla: «Rosa 2» o «Rosa 2 (de «via»)». */
  function nombre(r, i) {
    return "Rosa " + (i + 1) + (r.detalle ? " (de «" + r.detalle + "»)" : "");
  }

  /** La línea de ayuda de la sección «Rosas de 8 puntas»: `n` rosas en la hoja, `sueltas` de ellas sin detalle. */
  const resumen = (n, sueltas) => (n ? n + " en esta hoja: " + [sueltas ? sueltas + (sueltas === 1 ? " suelta" : " sueltas") : "",
    n - sueltas ? n - sueltas + (n - sueltas === 1 ? " de un detalle" : " de detalles") : ""].filter(Boolean).join(", ") + "."
    : "La de un detalle se pone en «Selección».");

  /** Avisos de las rosas de la hoja: [{nivel, texto, corto?, ids}] (como los de las tablas). `idsDetalles`:
   *  los detalles de la hoja. Fuera del área o de un detalle que no está: componer no compone. */
  function advertencias(rosas, geo, giros, zona, idsDetalles) {
    const lista = [];
    if (!geo) {
      if (rosas.length) lista.push({ nivel: "muy_fuerte", texto: "Hay rosas de 8 puntas en la hoja, pero el formato no trae su geometría (clave «rosa_detalle»): componer no compone el plano.", ids: rosas.map((r) => r.uid) });
      return lista;
    }
    const ids = new Set(idsDetalles || []);
    rosas.forEach((r, i) => {
      if (r.detalle && !ids.has(r.detalle)) {
        lista.push({ nivel: "muy_fuerte", texto: nombre(r, i) + ": «" + r.detalle + "» no es un detalle de esta hoja (componer no la acepta). Elija otro detalle o hágala suelta.",
          corto: "Rosa " + (i + 1) + ": «" + r.detalle + "» no está en esta hoja. Elija otro detalle o hágala suelta (no deja componer).", ids: [r.uid] });
      }
      if (!dentro(caja(r, geo, giros), zona)) {
        lista.push({ nivel: "muy_fuerte", texto: nombre(r, i) + ": se sale del área de dibujo (componer no la acepta). Use «Que entre en el área».",
          corto: "Rosa " + (i + 1) + " se sale del área. Use «Que entre en el área» (no deja componer).", ids: [r.uid] });
      }
    });
    return lista;
  }

  return { CLAVES, DIAMETRO_MAXIMO_MM, DIAMETRO_MINIMO_MM, GIRO_MAXIMO, SIGNO_GIRO, PREFIJO_UID, nuevoUid, esUid, leer,
    paraGuardar, clonar, giroDe, diametroDe, transformacion, puntosArco, caja, rutasSvg, transformSvg, centroLimitado,
    llevarConDetalle, nombre, resumen, advertencias };
});
