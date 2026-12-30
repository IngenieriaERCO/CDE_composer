/*
 * Editor de planos — tablas de Excel en la hoja (T3): la lógica, sin pantalla. Funciona en el
 * navegador (window.EditorTablas) y en Node (module.exports), para probarla desde pytest.
 *
 * Una tabla de la hoja: {id, archivo (relativo al plano), hoja, rango, sha256, centro: [x, y] (mm
 * de papel, Y arriba), ancho (mm), alto (el guardado: solo sirve mientras no llega la ficha),
 * info}. `info` es la ficha que da el servidor (tablas_editor.abrir): {natural_mm: [w, h],
 * letra_mm (a tamaño natural), avisos, url, sha256, hoja, hojas, rango} o {error}. El alto sale
 * de la proporción del Excel: todo crece junto (letra incluida), como en componer.
 *
 * Reglas (las mismas de componer): entera dentro del área de dibujo (si no, componer no la
 * acepta); se pisa con un detalle u otra tabla: aviso; letra de menos de 2 mm: aviso; el Excel
 * cambió desde que se puso: aviso.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorTablas = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const ANCHO_MIN_MM = 10;
  const LETRA_MINIMA_MM = 2.0;
  const CLAVES = ["id", "archivo", "hoja", "rango", "sha256", "centro_mm", "ancho_mm", "alto_mm"];
  // Versión 12 (plano_sharepoint.py): una tabla de SharePoint («sp:…») lleva además su biblioteca, su id,
  // quickXorHash, tamaño y fecha.
  const CLAVES_SP = ["drive", "item", "quickxor", "bytes", "modificado"];
  const EPS = 1e-6;
  const mm1 = (v) => v.toFixed(1).replace(".", ",");
  const r2 = (v) => Math.round(v * 100) / 100;
  const esNumero = (v) => typeof v === "number" && isFinite(v);

  const natural = (t) => (t.info && Array.isArray(t.info.natural_mm) ? t.info.natural_mm : null);

  /** Alto en la hoja (mm): por la proporción del Excel; sin la ficha, el guardado. */
  function alto(t) {
    const n = natural(t);
    if (n) return t.ancho * n[1] / n[0];
    return esNumero(t.alto) && t.alto > 0 ? t.alto : t.ancho / 2;
  }

  /** [x0, y0, x1, y1] en mm de papel. */
  function rect(t) {
    const h = alto(t);
    return [t.centro[0] - t.ancho / 2, t.centro[1] - h / 2, t.centro[0] + t.ancho / 2, t.centro[1] + h / 2];
  }

  /** Veces el tamaño del Excel (1 = al 100 %), o null sin la ficha. */
  function escala(t) {
    const n = natural(t);
    return n ? t.ancho / n[0] : null;
  }

  /** Altura de las mayúsculas más chicas en la hoja (mm), o null. */
  function letra(t) {
    const s = escala(t);
    return s && t.info && esNumero(t.info.letra_mm) ? t.info.letra_mm * s : null;
  }

  /** El ancho que deja la esquina en el puntero (el centro no se mueve), redondeado a 0,5 mm. */
  function anchoPorTirador(t, punto) {
    const n = natural(t) || [t.ancho, alto(t)];
    const w = Math.max(2 * Math.abs(punto[0] - t.centro[0]), 2 * Math.abs(punto[1] - t.centro[1]) * n[0] / n[1]);
    return Math.max(ANCHO_MIN_MM, Math.round(w * 2) / 2);
  }

  /** Ancho inicial: el natural si cabe en el área de dibujo; si no, el que la deja al 90 %. */
  function anchoInicial(naturalMm, zona) {
    const [w, h] = naturalMm;
    const k = Math.min(1, 0.9 * (zona[2] - zona[0]) / w, 0.9 * (zona[3] - zona[1]) / h);
    return Math.max(ANCHO_MIN_MM, Math.floor(w * k * 2) / 2);
  }

  const dentro = (r, z) => r[0] >= z[0] - EPS && r[1] >= z[1] - EPS && r[2] <= z[2] + EPS && r[3] <= z[3] + EPS;

  function interseccion(a, b) {
    const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]);
    const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
    return w > 0.01 && h > 0.01 ? [w, h] : null;
  }

  /** El centro para que la tabla quede entera dentro de la zona (lo más cerca del pedido). */
  function centroLimitado(t, centro, zona) {
    const w = t.ancho / 2;
    const h = alto(t) / 2;
    const limitar = (v, a, b) => (a > b ? (a + b) / 2 : Math.min(Math.max(v, a), b));
    return [limitar(centro[0], zona[0] + w, zona[2] - w), limitar(centro[1], zona[1] + h, zona[3] - h)];
  }

  /**
   * Advertencias de las tablas de la hoja: [{nivel, ids, texto}]. `paginas`: [{id, pagina}] de
   * los detalles y bloques (lo que se ve de cada uno). Con `corto`, la lista muestra ese.
   */
  function advertencias(tablas, paginas, zona) {
    const lista = [];
    for (const t of tablas) {
      if (t.info && t.info.error) {
        lista.push({ nivel: "muy_fuerte", ids: [t.id], texto: "No se pudo leer la tabla '" + t.id + "': " + t.info.error });
        continue;
      }
      const r = rect(t);
      if (!dentro(r, zona)) {
        lista.push({ nivel: "muy_fuerte", ids: [t.id], texto: "La tabla '" + t.id + "' se sale del área de dibujo " +
          "(" + mm1(t.ancho) + " × " + mm1(alto(t)) + " mm): muévala o achíquela; componer no la acepta así.",
          corto: "La tabla '" + t.id + "' se sale del área: muévala o achíquela (no deja componer)." });
      }
      if (t.info && t.info.excel === "fallida") {
        lista.push({ nivel: "muy_fuerte", ids: [t.id], texto: "La tabla '" + t.id + "' tiene imágenes o dibujos, y esos " +
          "solo los puede convertir Excel. " + t.info.motivo + " Se ve sin ellos, y así no deja componer. Para " +
          "intentarlo otra vez: «Volver a leer el Excel».",
          corto: "La tabla '" + t.id + "' tiene dibujos: " + t.info.motivo.replace(/\.$/, "") + " (no deja componer)." });
      }
      const l = letra(t);
      if (l !== null && l < LETRA_MINIMA_MM - 1e-9) {
        lista.push({ nivel: "aviso", ids: [t.id], texto: "La tabla '" + t.id + "' queda con letra de " +
          l.toFixed(2).replace(".", ",") + " mm (menos de 2 mm): agrándela si cuesta leerla.",
          corto: "La tabla '" + t.id + "' tiene letra de " + l.toFixed(2).replace(".", ",") + " mm (menos de 2 mm)." });
      }
      if (t.info && t.info.cambio) {
        lista.push({ nivel: "aviso", ids: [t.id], texto: "La tabla '" + t.id + "' cambió en su Excel desde que se puso: " +
          "se muestra la versión de ahora.",
          corto: "La tabla '" + t.id + "' cambió en Excel: se ve la versión de ahora." });
      }
      for (const a of (t.info && t.info.avisos) || []) {
        lista.push({ nivel: "aviso", ids: [t.id], texto: "Tabla '" + t.id + "': " + a });
      }
      for (const p of paginas) {
        const i = interseccion(r, p.pagina);
        if (i) lista.push({ nivel: "fuerte", ids: [t.id, p.id], texto: "La tabla '" + t.id + "' se pisa con '" + p.id +
          "' (" + mm1(i[0]) + " × " + mm1(i[1]) + " mm)." });
      }
    }
    tablas.forEach((a, i) => {
      for (const b of tablas.slice(i + 1)) {
        const x = interseccion(rect(a), rect(b));
        if (x) lista.push({ nivel: "fuerte", ids: [a.id, b.id], texto: "Las tablas '" + a.id + "' y '" + b.id +
          "' se pisan (" + mm1(x[0]) + " × " + mm1(x[1]) + " mm)." });
      }
    });
    return lista;
  }

  /** Lo que dice la tabla mientras se convierte con Excel, o si no se pudo; "" si no hay nada que decir. */
  function textoExcel(info) {
    if (!info) return "";
    if (info.excel === "pendiente") return "Convirtiendo con Excel…";
    return info.excel === "fallida" ? "Sin sus dibujos: no se pudo convertir." : "";
  }

  /**
   * Cola de conversiones: de a una (Excel hace una a la vez, y así los demás pedidos del editor no esperan por ellas).
   * `convertir(ficha)`: promesa con la ficha nueva; `alTerminar()`: repintar; `sirve(ficha)`: ¿sigue en alguna hoja?
   * La que da es la función para encolar una ficha: solo hace algo si está "pendiente", y la cambia ahí mismo
   * (la comparten las copias de la tabla y lo que se deshace).
   */
  function colaExcel(convertir, alTerminar, sirve) {
    let cola = Promise.resolve();
    const encoladas = new WeakSet();
    return (ficha) => {
      if (!ficha || ficha.excel !== "pendiente" || encoladas.has(ficha)) return cola;
      encoladas.add(ficha);
      cola = cola.then(async () => {
        if (!sirve(ficha)) {
          encoladas.delete(ficha);
          return;
        }
        try {
          const nueva = await convertir(ficha);
          if (nueva.sha256 !== ficha.sha256) throw new Error("El Excel cambió mientras se convertía.");
          for (const k of ["src", "avisos", "letra_mm", "excel"]) ficha[k] = nueva[k];
        } catch (err) {
          ficha.excel = "fallida";
          ficha.motivo = err.message;
        }
        alTerminar();
      });
      return cola;
    };
  }

  /** Las tablas de una hoja del plano.json: {tablas, errores}. opciones.sp: versión 12 (SharePoint). */
  function leer(lista, opciones) {
    const sp = !!(opciones && opciones.sp);
    const tablas = [];
    const errores = [];
    if (lista === undefined || lista === null) return { tablas, errores };
    if (!Array.isArray(lista)) return { tablas, errores: ["tablas: se esperaba una lista."] };
    const ids = new Set();
    lista.forEach((x, i) => {
      const donde = "tablas[" + i + "]";
      if (!x || typeof x !== "object" || Array.isArray(x)) return errores.push(donde + ": se esperaba un objeto.");
      const malas = Object.keys(x).filter((k) => !CLAVES.includes(k) && !(sp && CLAVES_SP.includes(k)));
      if (malas.length) return errores.push(donde + ": campo(s) no reconocido(s): " + malas.join(", ") + ".");
      if (typeof x.id !== "string" || !x.id.trim() || ids.has(x.id)) return errores.push(donde + ".id: falta o está repetido.");
      if (typeof x.archivo !== "string" || !/\.xlsx$/i.test(x.archivo)) return errores.push(donde + ".archivo: se esperaba un .xlsx.");
      if (!sp && x.archivo.startsWith("sp:")) return errores.push(donde + ".archivo: «sp:» (SharePoint) solo existe en la versión 12.");
      if (!Array.isArray(x.centro_mm) || x.centro_mm.length !== 2 || !x.centro_mm.every(esNumero)) {
        return errores.push(donde + ".centro_mm: se esperaba [x, y].");
      }
      if (!esNumero(x.ancho_mm) || x.ancho_mm < 5) return errores.push(donde + ".ancho_mm: se esperaba un número ≥ 5.");
      ids.add(x.id);
      const tabla = { id: x.id, archivo: x.archivo, hoja: x.hoja || null, rango: x.rango || null,
        sha256: x.sha256 || null, centro: x.centro_mm.slice(), ancho: x.ancho_mm,
        alto: esNumero(x.alto_mm) ? x.alto_mm : null, info: null };
      if (sp) for (const k of CLAVES_SP) if (x[k] !== undefined) tabla[k] = x[k];
      tablas.push(tabla);
    });
    return { tablas, errores };
  }

  /** Pone en la tabla `t` lo que el plano guarda de su Excel de SharePoint (F5, R1b): la ficha del servidor
   *  trae `sp` {drive, item, quickxor, bytes, modificado} si es «sp:…»; si no, se quitan. */
  function ponerSp(t, ficha) {
    const sp = ficha && ficha.sp && typeof t.archivo === "string" && t.archivo.startsWith("sp:") ? ficha.sp : {};
    for (const k of CLAVES_SP) {
      if (sp[k] !== undefined && sp[k] !== null) t[k] = sp[k];
      else delete t[k];
    }
    return t;
  }

  /** La entrada de "tablas" del plano.json (sin la ficha, que se vuelve a pedir al abrir). */
  function paraGuardar(t) {
    const o = { id: t.id, archivo: t.archivo };
    if (t.hoja) o.hoja = t.hoja;
    if (t.rango) o.rango = t.rango;
    if (t.sha256) o.sha256 = t.sha256;
    for (const k of CLAVES_SP) if (t[k] !== undefined && t[k] !== null) o[k] = t[k]; // de SharePoint (versión 12)
    o.centro_mm = [r2(t.centro[0]), r2(t.centro[1])];
    o.ancho_mm = r2(t.ancho);
    o.alto_mm = r2(alto(t));
    return o;
  }

  /** Un id corto y libre a partir del nombre del archivo («003_PRES03_CUADRO…» → «003_PRES03»). */
  function idLibre(nombre, usados) {
    const partes = String(nombre || "Tabla").split("_");
    let base = partes.length > 1 ? partes.slice(0, 2).join("_") : partes[0];
    base = base.slice(0, 40) || "Tabla";
    const u = new Set([...(usados || [])].map((x) => String(x).toLowerCase()));
    if (!u.has(base.toLowerCase())) return base;
    for (let n = 2; n < 1000; n++) if (!u.has((base + "_" + n).toLowerCase())) return base + "_" + n;
    return base + "_" + Date.now();
  }

  // ---------------------------------------------------------------------------------------
  // Elegir el rango en el cuadro «Agregar tabla» (como en Excel): letras de columna, arrastre,
  // combinadas. `vista`: la de tablas_editor.vista_hoja ({columnas, filas: [{n, nombre, desde,
  // hasta, oculta}], combinadas: [[c0, f0, c1, f1]]}); un rango es {c0, f0, c1, f1} (Excel, desde 1).
  // ---------------------------------------------------------------------------------------

  function letraColumna(n) {
    let s = "";
    for (let x = n; x > 0; x = Math.floor((x - 1) / 26)) s = String.fromCharCode(65 + ((x - 1) % 26)) + s;
    return s;
  }

  function numeroColumna(letras) {
    let n = 0;
    for (const ch of letras) n = n * 26 + (ch.charCodeAt(0) - 64);
    return n;
  }

  /** «a1:h13», «$A$1:$H$13» o una sola celda «B3» → {c0, f0, c1, f1}; o {error}. */
  function leerRango(texto) {
    const t = String(texto || "").replace(/\$/g, "").replace(/\s+/g, "").toUpperCase();
    const m = /^([A-Z]{1,3})(\d{1,7})(?::([A-Z]{1,3})(\d{1,7}))?$/.exec(t);
    if (!m) return { error: "Escriba el rango como en Excel, por ejemplo A1:H13." };
    const a = [numeroColumna(m[1]), Number(m[2])];
    const b = m[3] ? [numeroColumna(m[3]), Number(m[4])] : a;
    if (a[1] < 1 || b[1] < 1) return { error: "Las filas empiezan en 1." };
    return { c0: Math.min(a[0], b[0]), f0: Math.min(a[1], b[1]), c1: Math.max(a[0], b[0]), f1: Math.max(a[1], b[1]) };
  }

  const textoRango = (r) => letraColumna(r.c0) + r.f0 + ":" + letraColumna(r.c1) + r.f1;

  /** Como Excel: si el recuadro corta una celda combinada, se agranda para incluirla entera. */
  function expandirCombinadas(r, combinadas) {
    const x = Object.assign({}, r);
    for (let cambio = true; cambio;) {
      cambio = false;
      for (const [c0, f0, c1, f1] of combinadas || []) {
        const toca = c0 <= x.c1 && c1 >= x.c0 && f0 <= x.f1 && f1 >= x.f0;
        const dentro = c0 >= x.c0 && c1 <= x.c1 && f0 >= x.f0 && f1 <= x.f1;
        if (toca && !dentro) {
          x.c0 = Math.min(x.c0, c0); x.f0 = Math.min(x.f0, f0); x.c1 = Math.max(x.c1, c1); x.f1 = Math.max(x.f1, f1);
          cambio = true;
        }
      }
    }
    return x;
  }

  /** La columna (o fila) visible bajo `mm` (de la imagen); fuera de la vista, la primera o la última. */
  function enEje(eje, mm) {
    const visibles = eje.filter((e) => !e.oculta);
    if (!visibles.length) return null;
    if (mm < visibles[0].desde) return visibles[0].n;
    for (const e of visibles) if (mm < e.hasta) return e.n;
    return visibles[visibles.length - 1].n;
  }

  /** El rango que va de la celda de un punto a la del otro (mm de la imagen), con sus combinadas. */
  function rangoDeArrastre(vista, a, b) {
    const ca = enEje(vista.columnas, a[0]);
    const fa = enEje(vista.filas, a[1]);
    const cb = enEje(vista.columnas, b[0]);
    const fb = enEje(vista.filas, b[1]);
    return expandirCombinadas({ c0: Math.min(ca, cb), f0: Math.min(fa, fb), c1: Math.max(ca, cb), f1: Math.max(fa, fb) },
      vista.combinadas);
  }

  /** El recuadro del rango en mm de la imagen {x0, y0, x1, y1}; null si queda fuera de la vista. */
  function rectDeRango(vista, r) {
    const tramo = (eje, a, b) => {
      const dentro = eje.filter((e) => e.n >= a && e.n <= b);
      return dentro.length ? [dentro[0].desde, dentro[dentro.length - 1].hasta] : null;
    };
    const x = tramo(vista.columnas, r.c0, r.c1);
    const y = tramo(vista.filas, r.f0, r.f1);
    return x && y ? { x0: x[0], y0: y[0], x1: x[1], y1: y[1] } : null;
  }

  return { letraColumna, numeroColumna, leerRango, textoRango, expandirCombinadas, enEje, rangoDeArrastre, rectDeRango,
    ANCHO_MIN_MM, LETRA_MINIMA_MM, alto, rect, escala, letra, anchoPorTirador, anchoInicial,
    centroLimitado, advertencias, textoExcel, colaExcel, leer, paraGuardar, ponerSp, idLibre, interseccion };
});
