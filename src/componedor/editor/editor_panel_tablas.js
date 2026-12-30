/*
 * Editor de planos — botón «Agregar tabla» y su cuadro (T3): la lista de los Excel de la carpeta
 * de tablas (sin los «000_»), con filtro; la hoja de Excel con sus encabezados (A, B, C… y 1, 2,
 * 3…) para elegir el rango ARRASTRANDO o ESCRIBIÉNDOLO (los dos van juntos); la vista previa del
 * rango elegido (la dibuja el servidor igual que componer); «Poner en la hoja». La lógica está en
 * editor_tablas.js.
 *
 * window.EditorPanelTablas (lo usa editor_ui.js):
 *   cargarInfo(t)  → promesa: pide la ficha de una tabla del plano (al abrir un plano o al
 *                    cambiar su hoja/rango) y la deja en t.info (con t.info.cambio si su Excel ya
 *                    no es el que se puso).
 *   abrir(t?)      → el cuadro; con una tabla de la hoja, para cambiarle el rango («Cambiar rango…»).
 *   disponible     → hay servidor y carpeta de tablas.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const T = window.EditorTablas;
  const boton = document.getElementById("btn-agregar-tabla");
  const conexion = S.detectar(window.location);
  const UI = () => window.EditorUI;

  if (!conexion) {
    boton.hidden = true;
    window.EditorPanelTablas = { disponible: false, cargarInfo: async () => {}, abrir: () => {} };
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  const NS = document.getElementById("hoja").namespaceURI; // el del SVG del editor (sin escribir ninguna URL)
  const ENC_COL = 20; // px: alto de la fila de letras
  const ENC_FILA = 34; // px: ancho de la columna de números
  let dialogo = null;
  let lista = [];
  // {archivo, vista, z (px por mm), rango {c0, f0, c1, f1}, ficha (la del rango), destino (id de la
  // tabla a la que se le cambia el rango, o null), turno}
  let e = null;
  const urls = new Map(); // url del servidor → objectURL del PNG (con el token)

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen del disco
    return n;
  }

  function svg(nombre, atributos, padre) {
    const n = document.createElementNS(NS, nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, String(v));
    if (padre) padre.appendChild(n);
    return n;
  }

  const mm1 = (v) => v.toFixed(1).replace(".", ",");

  /** El PNG como objectURL (se baja con el token). */
  async function imagen(url) {
    if (!urls.has(url)) urls.set(url, URL.createObjectURL(await cliente.png(url)));
    return urls.get(url);
  }

  /** Una tabla con imágenes o dibujos: se ve como siempre y, cuando Excel la convierte (de fondo), como saldrá. */
  const convertir = T.colaExcel(async (f) => {
    const nueva = (await cliente.convertirTabla(f.archivo_plano, f.hoja, f.rango, f.sha256)).tabla;
    nueva.src = await imagen(nueva.url);
    return nueva;
  }, () => { if (UI()) UI().refrescar(); }, (f) => !!UI() && UI().fichaEnUso(f));

  async function cargarInfo(t) {
    try {
      const r = await cliente.abrirTabla(t.archivo, t.hoja, t.rango, t.sha256);
      const ficha = r.tabla;
      ficha.cambio = !!(t.sha256 && t.sha256 !== ficha.sha256);
      ficha.src = await imagen(ficha.url);
      t.info = ficha;
      if (!t.sha256) t.sha256 = ficha.sha256;
    } catch (err) {
      t.info = { error: err.message };
    }
    if (UI()) UI().refrescar();
    convertir(t.info);
  }

  // ---------------------------------------------------------------------------------------
  // El cuadro
  // ---------------------------------------------------------------------------------------

  function armar() {
    dialogo = nodo("dialog", { class: "dialogo-tabla", id: "dialogo-tabla" });
    const cabeza = nodo("div", { class: "cabeza-tabla" });
    cabeza.append(nodo("h3", { id: "titulo-dialogo-tabla" }, "Agregar tabla (Excel)"));
    const cerrar = nodo("button", { type: "button" }, "Cerrar");
    cerrar.addEventListener("click", () => dialogo.close());
    cabeza.append(cerrar);
    const cuerpo = nodo("div", { class: "cuerpo-tabla" });
    const izq = nodo("div", { class: "lista-tablas" });
    const filtro = nodo("input", { type: "search", id: "filtro-tablas", placeholder: "Filtrar por nombre" });
    const ul = nodo("ul", { id: "lista-tablas" });
    filtro.addEventListener("input", () => pintarLista());
    izq.append(filtro, ul);
    const der = nodo("div", { class: "detalle-tabla", id: "detalle-tabla" });
    cuerpo.append(izq, der);
    dialogo.append(cabeza, cuerpo);
    document.body.appendChild(dialogo);
    dialogo.addEventListener("close", () => { e = null; });
  }

  function pintarLista() {
    const ul = document.getElementById("lista-tablas");
    const t = document.getElementById("filtro-tablas").value.toLowerCase();
    const visibles = lista.filter((x) => x.nombre.toLowerCase().includes(t));
    ul.replaceChildren(...visibles.map((x) => {
      const li = nodo("li", { class: e && e.archivo === x.archivo_plano ? "sel" : "" });
      const b = nodo("button", { type: "button", title: x.relativa }, x.nombre);
      b.addEventListener("click", () => elegir(x.archivo_plano, null, null));
      li.appendChild(b);
      return li;
    }));
    if (!visibles.length) ul.appendChild(nodo("li", { class: "vacio" }, lista.length ? "Ninguna con ese nombre." : "La carpeta no tiene tablas."));
  }

  /** Abre un Excel: su hoja (con los encabezados) y el rango (el automático si no se pide otro). */
  async function elegir(archivo, hoja, rangoTexto) {
    const der = document.getElementById("detalle-tabla");
    der.replaceChildren(nodo("div", { class: "dato" }, "Leyendo la tabla…"));
    const destino = e ? e.destino : null;
    try {
      const vista = (await cliente.vistaTabla(archivo, hoja)).vista;
      vista.src = await imagen(vista.url);
      const z = Math.max(1.5, Math.min(5, 760 / vista.ancho_mm));
      const leido = T.leerRango(rangoTexto || vista.rango_auto);
      e = { archivo, vista, z, rango: T.expandirCombinadas(leido.error ? T.leerRango(vista.rango_auto) : leido, vista.combinadas),
        ficha: null, destino, turno: 0 };
      pintarDetalle();
      await cargarFicha();
    } catch (err) {
      if (!(e && e.archivo === archivo)) e = destino ? { destino } : null;
      der.replaceChildren(nodo("div", { class: "error-tabla" }, err.message));
    }
    pintarLista();
  }

  /** La ficha (tamaño, avisos y vista previa) del rango elegido. */
  async function cargarFicha() {
    const turno = ++e.turno;
    const caja = document.getElementById("ficha-tabla");
    const poner = document.getElementById("btn-poner-tabla");
    poner.disabled = true;
    caja.replaceChildren(nodo("div", { class: "dato" }, "Preparando la vista previa de " + T.textoRango(e.rango) + "…"));
    try {
      // El automático se pide como tal (así también avisa lo que quedó afuera, como un relleno suelto).
      const texto = T.textoRango(e.rango);
      const ficha = (await cliente.abrirTabla(e.archivo, e.vista.hoja, texto === e.vista.rango_auto ? null : texto)).tabla;
      ficha.src = await imagen(ficha.url);
      if (!e || turno !== e.turno) return;
      e.ficha = ficha;
      const n = ficha.natural_mm;
      const partes = [nodo("div", { class: "dato" }, "Rango " + ficha.rango + (ficha.rango === e.vista.rango_auto ? " (automático)" : "") +
        " · tamaño del Excel (al 100 %): " + mm1(n[0]) + " × " + mm1(n[1]) + " mm" +
        (ficha.letra_mm ? " · letra " + mm1(ficha.letra_mm) + " mm" : "") + ". En la hoja se agranda o achica con el tirador.")];
      if (ficha.excel === "pendiente") {
        partes.push(nodo("div", { class: "dato", id: "nota-excel" }, "Tiene imágenes o dibujos: aquí se ve sin ellos. Al ponerla " +
          "en la hoja, Excel la convierte (unos segundos) y se ve completa."));
      }
      for (const a of ficha.avisos) partes.push(nodo("div", { class: "aviso-tabla" }, a));
      const mini = nodo("div", { class: "vista-tabla" });
      mini.appendChild(nodo("img", { src: ficha.src, alt: "Vista previa de " + ficha.rango, id: "vista-tabla" }));
      partes.push(mini);
      caja.replaceChildren(...partes);
      poner.disabled = false;
    } catch (err) {
      if (!e || turno !== e.turno) return;
      e.ficha = null;
      caja.replaceChildren(nodo("div", { class: "error-tabla" }, err.message));
    }
  }

  function pintarDetalle() {
    const der = document.getElementById("detalle-tabla");
    const v = e.vista;
    const partes = [nodo("div", { class: "nombre" }, e.archivo.split("/").pop())];
    const fila = nodo("div", { class: "fila" });
    const hoja = nodo("select", { id: "hoja-tabla", title: "La hoja del Excel" });
    for (const h of v.hojas) hoja.appendChild(nodo("option", { value: h }, h));
    hoja.value = v.hoja;
    hoja.addEventListener("change", () => elegir(e.archivo, hoja.value, null));
    const rango = nodo("input", { type: "text", id: "rango-tabla", value: T.textoRango(e.rango), size: "10",
      title: "El rango, como en Excel (A1:H13). También se puede arrastrar sobre la hoja." });
    const nota = nodo("span", { class: "nota-rango", id: "nota-rango" });
    rango.addEventListener("input", () => {
      const r = T.leerRango(rango.value);
      rango.classList.toggle("invalido", !!r.error);
      nota.textContent = r.error || "";
      if (r.error) return;
      const x = T.expandirCombinadas(r, v.combinadas);
      nota.textContent = T.textoRango(x) !== T.textoRango(r) ? "Se amplía a " + T.textoRango(x) + " por las celdas combinadas." : "";
      e.rango = x;
      pintarSeleccion();
    });
    const confirmar = () => {
      const r = T.leerRango(rango.value);
      if (r.error) return;
      rango.value = T.textoRango(e.rango);
      cargarFicha();
    };
    rango.addEventListener("change", confirmar);
    rango.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); confirmar(); } });
    const auto = nodo("button", { type: "button", title: "El rango con datos (o el área de impresión)" }, "Automático");
    auto.addEventListener("click", () => {
      e.rango = T.leerRango(v.rango_auto);
      rango.value = v.rango_auto;
      nota.textContent = "";
      pintarSeleccion();
      cargarFicha();
    });
    fila.append(nodo("label", {}, "Hoja "), hoja, nodo("label", {}, " Rango "), rango, auto, nota);
    partes.push(fila, nodo("div", { class: "medida" }, "Arrastre sobre la hoja para elegir las celdas, o escriba el rango."));
    partes.push(hojaExcel());
    const ficha = nodo("div", { id: "ficha-tabla", class: "ficha-tabla" });
    const poner = nodo("button", { type: "button", class: "principal", id: "btn-poner-tabla", disabled: "" },
      e.destino ? "Usar este rango en «" + e.destino + "»" : "Poner en la hoja");
    poner.addEventListener("click", () => {
      if (!e || !e.ficha) return;
      const f = e.ficha;
      const datos = { archivo: f.archivo_plano, hoja: f.hoja !== v.hojas[0] ? f.hoja : null,
        // Igual al automático: se guarda «automático» (si el Excel crece, la tabla crece con él).
        rango: f.rango === v.rango_auto ? null : f.rango, info: Object.assign({}, f, { cambio: false }) };
      if (e.destino) UI().cambiarRangoTabla(e.destino, datos);
      else UI().agregarTabla(datos);
      convertir(datos.info);
      dialogo.close();
    });
    partes.push(ficha, poner);
    der.replaceChildren(...partes);
    pintarSeleccion();
  }

  /** La hoja de Excel: letras arriba, números a la izquierda, la imagen y el recuadro elegido. */
  function hojaExcel() {
    const v = e.vista;
    const z = e.z;
    const ancho = v.ancho_mm * z;
    const alto = v.alto_mm * z;
    const marco = nodo("div", { class: "hoja-excel", id: "hoja-excel" });
    const lienzo = nodo("div", { class: "lienzo-excel" });
    lienzo.style.width = ENC_FILA + ancho + "px";
    const columnas = nodo("div", { class: "enc-columnas" });
    columnas.style.height = ENC_COL + "px";
    columnas.appendChild(nodo("div", { class: "esquina-excel" }));
    for (const c of v.columnas) {
      const d = nodo("div", { class: "enc" + (c.oculta ? " oculta" : ""), "data-n": c.n, title: c.oculta ? "Columna " + c.nombre + " (oculta)" : "" },
        c.oculta ? "" : c.nombre);
      d.style.left = ENC_FILA + c.desde * z - (c.oculta ? 2 : 0) + "px";
      d.style.width = c.oculta ? "4px" : (c.hasta - c.desde) * z + "px";
      columnas.appendChild(d);
    }
    const cuerpo = nodo("div", { class: "cuerpo-excel" });
    const filas = nodo("div", { class: "enc-filas" });
    filas.style.height = alto + "px";
    for (const f of v.filas) {
      const d = nodo("div", { class: "enc" + (f.oculta ? " oculta" : ""), "data-n": f.n, title: f.oculta ? "Fila " + f.n + " (oculta)" : "" },
        f.oculta ? "" : f.nombre);
      d.style.top = f.desde * z - (f.oculta ? 2 : 0) + "px";
      d.style.height = f.oculta ? "4px" : (f.hasta - f.desde) * z + "px";
      filas.appendChild(d);
    }
    const area = nodo("div", { class: "area-excel" });
    area.style.width = ancho + "px";
    area.style.height = alto + "px";
    const img = nodo("img", { src: v.src, alt: "Hoja «" + v.hoja + "»", draggable: "false", id: "imagen-hoja" });
    img.style.width = ancho + "px";
    img.style.height = alto + "px";
    const capa = svg("svg", { class: "seleccion-excel", width: ancho, height: alto, viewBox: "0 0 " + ancho + " " + alto });
    for (const c of v.columnas.filter((x) => x.oculta)) svg("line", { class: "oculta", x1: c.desde * z, x2: c.desde * z, y1: 0, y2: alto }, capa);
    for (const f of v.filas.filter((x) => x.oculta)) svg("line", { class: "oculta", y1: f.desde * z, y2: f.desde * z, x1: 0, x2: ancho }, capa);
    svg("rect", { id: "recuadro-rango", class: "recuadro" }, capa);
    area.append(img, capa);
    cuerpo.append(filas, area);
    lienzo.append(columnas, cuerpo);
    marco.appendChild(lienzo);
    // Arrastrar: de la celda donde se aprieta a la celda donde está el puntero (como en Excel).
    let inicio = null;
    const punto = (ev) => {
      const r = area.getBoundingClientRect();
      return [(ev.clientX - r.left) / z, (ev.clientY - r.top) / z];
    };
    capa.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      inicio = punto(ev);
      capa.setPointerCapture(ev.pointerId);
      seguir(ev);
    });
    const seguir = (ev) => {
      if (!inicio) return;
      e.rango = T.rangoDeArrastre(v, inicio, punto(ev));
      const entrada = document.getElementById("rango-tabla");
      entrada.value = T.textoRango(e.rango);
      entrada.classList.remove("invalido");
      document.getElementById("nota-rango").textContent = "";
      pintarSeleccion();
    };
    capa.addEventListener("pointermove", seguir);
    const soltar = (ev) => {
      if (!inicio) return;
      seguir(ev);
      inicio = null;
      if (capa.hasPointerCapture(ev.pointerId)) capa.releasePointerCapture(ev.pointerId);
      cargarFicha();
    };
    capa.addEventListener("pointerup", soltar);
    capa.addEventListener("pointercancel", soltar);
    return marco;
  }

  function pintarSeleccion() {
    const rect = document.getElementById("recuadro-rango");
    if (!rect || !e) return;
    const r = T.rectDeRango(e.vista, e.rango);
    rect.setAttribute("visibility", r ? "visible" : "hidden");
    if (r) {
      rect.setAttribute("x", r.x0 * e.z);
      rect.setAttribute("y", r.y0 * e.z);
      rect.setAttribute("width", Math.max(1, (r.x1 - r.x0) * e.z));
      rect.setAttribute("height", Math.max(1, (r.y1 - r.y0) * e.z));
    }
    for (const d of document.querySelectorAll("#hoja-excel .enc-columnas .enc")) {
      const n = Number(d.dataset.n);
      d.classList.toggle("sel", n >= e.rango.c0 && n <= e.rango.c1);
    }
    for (const d of document.querySelectorAll("#hoja-excel .enc-filas .enc")) {
      const n = Number(d.dataset.n);
      d.classList.toggle("sel", n >= e.rango.f0 && n <= e.rango.f1);
    }
  }

  /** El cuadro; con una tabla de la hoja (t), para cambiarle el rango. */
  async function abrir(t) {
    if (!dialogo) armar();
    document.getElementById("titulo-dialogo-tabla").textContent = t ? "Cambiar el rango de «" + t.id + "»" : "Agregar tabla (Excel)";
    e = null;
    document.getElementById("detalle-tabla").replaceChildren(nodo("div", { class: "vacio" }, "Elija una tabla de la lista."));
    dialogo.showModal();
    try {
      const r = await cliente.tablas();
      lista = r.tablas;
      if (r.problema) document.getElementById("detalle-tabla").replaceChildren(nodo("div", { class: "error-tabla" }, r.problema));
    } catch (err) {
      lista = [];
      document.getElementById("detalle-tabla").replaceChildren(nodo("div", { class: "error-tabla" }, err.message));
    }
    pintarLista();
    if (t) {
      e = { destino: t.id };
      await elegir(t.archivo, t.hoja, t.rango || null);
    } else {
      document.getElementById("filtro-tablas").focus();
    }
  }

  boton.addEventListener("click", () => abrir());
  /** El cuadro con ese Excel ya elegido (p. ej. recién traído de SharePoint). */
  async function abrirArchivo(archivo) {
    await abrir();
    await elegir(archivo, null, null);
  }

  window.EditorPanelTablas = { disponible: true, cargarInfo, abrir, estado: () => e, abrirArchivo };
  // El botón, solo si componedor.json dice dónde están las tablas.
  cliente.estado().then((x) => {
    const si = !!(x.tablas && x.tablas.disponible);
    boton.hidden = !si;
    boton.disabled = !si;
  }).catch(() => { boton.hidden = true; });
})();
