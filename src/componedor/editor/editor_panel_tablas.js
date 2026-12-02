/*
 * Editor de planos — botón «Agregar tabla» y su cuadro (T3): la lista de los Excel de la carpeta
 * de tablas (sin los «000_»), con filtro; la vista previa (la dibuja el servidor igual que
 * componer), la hoja y el rango; «Poner en la hoja». La lógica está en editor_tablas.js.
 *
 * window.EditorPanelTablas (lo usa editor_ui.js):
 *   cargarInfo(t)  → promesa: pide la ficha de una tabla del plano (al abrir un plano o al
 *                    cambiar su hoja/rango) y la deja en t.info (con t.info.cambio si su Excel ya
 *                    no es el que se puso).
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
    window.EditorPanelTablas = { disponible: false, cargarInfo: async () => {} };
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  let dialogo = null;
  let lista = [];
  let elegida = null; // {archivo, ficha, rangoEscrito}
  const urls = new Map(); // url del servidor → objectURL del PNG (con el token)

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen del disco
    return n;
  }

  /** El PNG de la vista previa como objectURL (se baja con el token). */
  async function imagen(url) {
    if (!urls.has(url)) urls.set(url, URL.createObjectURL(await cliente.png(url)));
    return urls.get(url);
  }

  async function cargarInfo(t) {
    try {
      const r = await cliente.abrirTabla(t.archivo, t.hoja, t.rango);
      const ficha = r.tabla;
      ficha.cambio = !!(t.sha256 && t.sha256 !== ficha.sha256);
      ficha.src = await imagen(ficha.url);
      t.info = ficha;
      if (!t.sha256) t.sha256 = ficha.sha256;
    } catch (err) {
      t.info = { error: err.message };
    }
    if (UI()) UI().refrescar();
  }

  // ---------------------------------------------------------------------------------------
  // El cuadro
  // ---------------------------------------------------------------------------------------

  function armar() {
    dialogo = nodo("dialog", { class: "dialogo-tabla", id: "dialogo-tabla" });
    const cabeza = nodo("div", { class: "cabeza-tabla" });
    cabeza.append(nodo("h3", {}, "Agregar tabla (Excel)"));
    const cerrar = nodo("button", { type: "button" }, "Cerrar");
    cerrar.addEventListener("click", () => dialogo.close());
    cabeza.append(cerrar);
    const cuerpo = nodo("div", { class: "cuerpo-tabla" });
    const izq = nodo("div", { class: "lista-tablas" });
    const filtro = nodo("input", { type: "search", id: "filtro-tablas", placeholder: "Filtrar por nombre" });
    const ul = nodo("ul", { id: "lista-tablas" });
    filtro.addEventListener("input", () => pintarLista(ul, filtro.value));
    izq.append(filtro, ul);
    const der = nodo("div", { class: "detalle-tabla", id: "detalle-tabla" });
    der.append(nodo("div", { class: "vacio" }, "Elija una tabla de la lista."));
    cuerpo.append(izq, der);
    dialogo.append(cabeza, cuerpo);
    document.body.appendChild(dialogo);
    dialogo.addEventListener("close", () => { elegida = null; });
    return { ul, filtro };
  }

  function pintarLista(ul, texto) {
    const t = String(texto || "").toLowerCase();
    const visibles = lista.filter((x) => x.nombre.toLowerCase().includes(t));
    ul.replaceChildren(...visibles.map((x) => {
      const li = nodo("li", { class: elegida && elegida.archivo === x.archivo_plano ? "sel" : "" });
      const b = nodo("button", { type: "button", title: x.relativa }, x.nombre);
      b.addEventListener("click", () => elegir(x.archivo_plano, null, null));
      li.appendChild(b);
      return li;
    }));
    if (!visibles.length) ul.appendChild(nodo("li", { class: "vacio" }, lista.length ? "Ninguna con ese nombre." : "La carpeta no tiene tablas."));
  }

  async function elegir(archivo, hoja, rango) {
    const der = document.getElementById("detalle-tabla");
    der.replaceChildren(nodo("div", { class: "dato" }, "Leyendo la tabla…"));
    try {
      const ficha = (await cliente.abrirTabla(archivo, hoja, rango)).tabla;
      ficha.src = await imagen(ficha.url);
      elegida = { archivo, ficha, rangoEscrito: rango || null };
      pintarDetalle();
    } catch (err) {
      elegida = null;
      der.replaceChildren(nodo("div", { class: "error-tabla" }, err.message));
    }
    pintarLista(document.getElementById("lista-tablas"), document.getElementById("filtro-tablas").value);
  }

  function pintarDetalle() {
    const der = document.getElementById("detalle-tabla");
    const f = elegida.ficha;
    const partes = [nodo("div", { class: "nombre" }, f.nombre)];
    const fila = nodo("div", { class: "fila" });
    const hoja = nodo("select", { id: "hoja-tabla", title: "La hoja del Excel" });
    for (const h of f.hojas) hoja.appendChild(nodo("option", { value: h }, h));
    hoja.value = f.hoja;
    hoja.addEventListener("change", () => elegir(elegida.archivo, hoja.value, null));
    const rango = nodo("input", { type: "text", id: "rango-tabla", value: f.rango, size: "10",
      title: "El rango de celdas (p. ej. A1:H13). Vacío: el que tiene datos." });
    const aplicar = nodo("button", { type: "button" }, "Usar este rango");
    aplicar.addEventListener("click", () => elegir(elegida.archivo, hoja.value, rango.value.trim() || null));
    fila.append(nodo("label", {}, "Hoja "), hoja, nodo("label", {}, " Rango "), rango, aplicar);
    partes.push(fila);
    const n = f.natural_mm;
    partes.push(nodo("div", { class: "dato" }, "Tamaño del Excel (al 100 %): " + n[0].toFixed(1).replace(".", ",") + " × " +
      n[1].toFixed(1).replace(".", ",") + " mm" + (f.letra_mm ? " · letra " + f.letra_mm.toFixed(1).replace(".", ",") + " mm" : "") +
      ". En la hoja se agranda o achica con el tirador de la esquina."));
    for (const a of f.avisos) partes.push(nodo("div", { class: "aviso-tabla" }, a));
    const vista = nodo("div", { class: "vista-tabla" });
    vista.appendChild(nodo("img", { src: f.src, alt: "Vista previa de " + f.nombre, id: "vista-tabla" }));
    partes.push(vista);
    const poner = nodo("button", { type: "button", class: "principal", id: "btn-poner-tabla" }, "Poner en la hoja");
    poner.addEventListener("click", () => {
      const primera = f.hojas[0];
      UI().agregarTabla({ archivo: f.archivo_plano, hoja: f.hoja !== primera ? f.hoja : null,
        rango: elegida.rangoEscrito, info: Object.assign({}, f, { cambio: false }) });
      dialogo.close();
    });
    partes.push(poner);
    der.replaceChildren(...partes);
  }

  async function abrir() {
    const { ul, filtro } = dialogo ? { ul: document.getElementById("lista-tablas"),
      filtro: document.getElementById("filtro-tablas") } : armar();
    dialogo.showModal();
    try {
      const r = await cliente.tablas();
      lista = r.tablas;
      if (r.problema) document.getElementById("detalle-tabla").replaceChildren(nodo("div", { class: "error-tabla" }, r.problema));
    } catch (err) {
      lista = [];
      document.getElementById("detalle-tabla").replaceChildren(nodo("div", { class: "error-tabla" }, err.message));
    }
    pintarLista(ul, filtro.value);
    filtro.focus();
  }

  boton.addEventListener("click", abrir);
  window.EditorPanelTablas = { disponible: true, cargarInfo, abrir };
  // El botón, solo si componedor.json dice dónde están las tablas.
  cliente.estado().then((e) => {
    const si = !!(e.tablas && e.tablas.disponible);
    boton.hidden = !si;
    boton.disabled = !si;
  }).catch(() => { boton.hidden = true; });
  void T;
})();
