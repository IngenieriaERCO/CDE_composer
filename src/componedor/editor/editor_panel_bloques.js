/*
 * Editor de planos — botón «Agregar bloque» y su cuadro: elegir el DXF (cuadro nativo, en la
 * carpeta de bloques), verlo completo, elegir la escala y «Poner en la hoja». La lógica está en
 * editor_bloque_archivo.js.
 *
 * window.EditorPanelBloques (lo usan editor_panel_dxf.js y editor_ui.js):
 *   es(dxf)          → ¿ese DXF (la entrada del plano) es de la carpeta de bloques?
 *   catalogo(dxf)    → null si no es de la carpeta; {error} si no se pudo abrir; {abriendo: true}
 *                      si todavía no se sabe; si no, su catálogo (unidades, margen…).
 *   abrir(dxf)       → promesa: lo abre en el servidor si hace falta (por su SHA-256).
 *   abrirTodos(colocaciones) → promesa: los DXF de bloques de esa lista.
 *   limites(dxf)     → {caja, tinta} (rect CAD) para «Ajustar recuadro», o null.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const A = window.EditorBloqueArchivo;
  const B = window.EditorBloques;
  const D = window.EditorDxf;
  const DATOS = JSON.parse(document.getElementById("datos-editor").textContent);
  const boton = document.getElementById("btn-agregar-bloque");
  const conexion = S.detectar(window.location);
  const CARPETA = DATOS.carpeta_bloques || null;
  const es = (dxf) => !!dxf && A.esBloqueDeArchivo(dxf.archivo, CARPETA, DATOS.dxf_junto_al_editor);
  boton.hidden = !CARPETA;

  if (!conexion) {
    boton.title = "Para agregar un bloque, abra el editor con «Abrir editor.bat».";
    window.EditorPanelBloques = { es, catalogo: () => null, abrir: async () => {}, abrirTodos: async () => {}, limites: () => null };
    return;
  }

  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  const UI = () => window.EditorUI;
  const panelDxf = () => window.EditorPanelDxf;
  const estilo = () => (panelDxf() && panelDxf().estiloPedido && panelDxf().estiloPedido()) || undefined;
  const abiertos = new Map(); // sha256 → {catalogo} | {error, definitivo} | {promesa}

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los textos vienen del DXF
    return n;
  }

  // ---------------------------------------------------------------------------------------
  // Los DXF de bloques abiertos en el servidor.
  // ---------------------------------------------------------------------------------------

  function catalogo(dxf) {
    if (!es(dxf)) return null;
    const a = abiertos.get(dxf.sha256);
    if (!a) return { abriendo: true };
    if (a.catalogo) return a.catalogo;
    return a.error ? { error: a.error } : { abriendo: true };
  }

  function abrir(dxf, reintentar) {
    const a = abiertos.get(dxf.sha256);
    if (a && a.promesa) return a.promesa;
    if (a && (a.catalogo || !reintentar)) return Promise.resolve();
    const promesa = (async () => {
      try {
        const r = await cliente.abrirBloque(dxf.sha256, estilo());
        const fin = await S.seguirTarea(cliente, r.tarea.id, () => {}, 200);
        abiertos.set(dxf.sha256, fin.estado === "terminada" ? registro(fin.resultado) : { error: D.textoError(fin) });
      } catch (err) {
        // Guardado solo con su nombre (bajado de SharePoint) y no está en este equipo: decirlo claro.
        const noEsta = err.estadoHttp === 404 && A.soloNombre(dxf.archivo);
        abiertos.set(dxf.sha256, { error: noEsta ? A.noEsta(dxf.archivo) : err.message });
      }
      if (UI()) UI().refrescar();
    })();
    abiertos.set(dxf.sha256, { promesa });
    return promesa;
  }

  /** Lo que se recuerda de un DXF abierto: su catálogo y, para «Ajustar recuadro», el bloque
   *  completo (caja) y hasta dónde llega la tinta. */
  const registro = (r) => ({ catalogo: r.catalogo, caja: r.caja_completa || null, tinta: r.tinta || null });

  /** {caja, tinta} (rect CAD) del DXF de un bloque, o null si todavía no se sabe. */
  function limites(dxf) {
    const a = es(dxf) ? abiertos.get(dxf.sha256) : null;
    return a && a.catalogo && a.caja ? { caja: a.caja, tinta: a.tinta } : null;
  }

  async function abrirTodos(colocaciones) {
    const dxfs = new Map();
    for (const c of colocaciones) {
      const dxf = c.bloque ? c.bloque.dxf : c.zona ? c.zona.dxf : null;
      if (es(dxf)) dxfs.set(dxf.sha256, dxf);
    }
    for (const dxf of dxfs.values()) await abrir(dxf, true);
  }

  // ---------------------------------------------------------------------------------------
  // El cuadro.
  // ---------------------------------------------------------------------------------------

  let dialogo = null;
  let abierto = null; // {resultado, analisis, dxf, tarea, reloj}

  function cerrar() {
    if (!abierto) return;
    clearInterval(abierto.reloj);
    if (abierto.tarea) cliente.cancelar(abierto.tarea).catch(() => {});
    abierto = null;
    dialogo.remove();
    dialogo = null;
  }

  function mostrar(titulo) {
    dialogo = nodo("dialog", { class: "dialogo-bloque", id: "dialogo-bloque" });
    dialogo.appendChild(nodo("h3", {}, titulo));
    dialogo.appendChild(nodo("div", { class: "cuerpo" }));
    dialogo.addEventListener("close", cerrar);
    document.body.appendChild(dialogo);
    dialogo.showModal();
  }

  function pintarAvance(foto) {
    const barra = nodo("progress", { max: "100" });
    if (typeof foto.avance.percent === "number") barra.value = foto.avance.percent;
    const cancelar = nodo("button", { type: "button" }, "Cancelar");
    cancelar.addEventListener("click", () => dialogo && dialogo.close());
    dialogo.querySelector(".cuerpo").replaceChildren(barra,
      nodo("div", { class: "medida" }, foto.avance.message || "Abriendo el dibujo…"), cancelar);
  }

  function pintarBloque() {
    const { resultado, analisis } = abierto;
    const area = UI().zona();
    const cuerpo = dialogo.querySelector(".cuerpo");
    const vista = nodo("div", { class: "vista-bloque", id: "vista-bloque" }, "Dibujando la vista previa…");
    const mensaje = nodo("div", { class: "mensaje-escala " + analisis.estado, id: "mensaje-escala" }, analisis.mensaje);
    const avisos = nodo("ul", { class: "avisos-dxf" });
    for (const a of resultado.avisos.concat(resultado.catalogo.avisos)) avisos.appendChild(nodo("li", {}, a));
    const fila = nodo("div", { class: "fila-escala" });
    const entrada = nodo("input", { type: "text", id: "escala-agregar", placeholder: "1:N", autocomplete: "off" });
    entrada.value = analisis.elegida ? A.escalaTexto(analisis.elegida) : "";
    fila.append(nodo("label", { for: "escala-agregar" }, "Escala en la hoja"), entrada);
    const opciones = nodo("div", { class: "opciones-escala" });
    const ofrecer = (n, texto, elegible) => {
      const b = nodo("button", { type: "button", "data-n": String(n) }, texto);
      b.disabled = !elegible;
      if (!elegible) b.title = "El Componedor usa escalas enteras.";
      b.addEventListener("click", () => {
        entrada.value = A.escalaTexto(n);
        revisar();
      });
      opciones.appendChild(b);
    };
    for (const o of analisis.opciones) ofrecer(o.n, o.etiqueta + " (del dibujo)", o.elegible);
    if (!analisis.opciones.some((o) => o.n === 1)) ofrecer(1, "1:1 (tamaño real)", true);
    if (analisis.propuesta && !analisis.opciones.some((o) => o.n === analisis.propuesta)) {
      ofrecer(analisis.propuesta, A.escalaTexto(analisis.propuesta) + " (cabe)", true);
    }
    const info = nodo("div", { class: "medida", id: "info-escala" });
    const otra = nodo("div", { class: "medida aviso-escala" });
    const poner = nodo("button", { type: "button", id: "btn-poner-bloque", class: "principal" }, "Poner en la hoja");
    const cancelar = nodo("button", { type: "button" }, "Cancelar");
    cancelar.addEventListener("click", () => dialogo.close());
    const leer = () => (entrada.value.trim() ? B.leerEscalaEscrita(entrada.value) : { error: "Elija o escriba la escala." });
    function revisar() {
      const e = leer();
      poner.disabled = !!e.error;
      const t = e.error ? null : A.textoTamano(resultado.tamano_m, e.n, B.margenHoja(), area);
      info.textContent = t ? t.texto : e.error;
      info.className = "medida" + (t && !t.cabe ? " no-cabe" : "");
      otra.textContent = e.error ? "" : A.avisoOtraEscala(analisis, e.n);
      for (const b of opciones.children) b.classList.toggle("elegida", !e.error && Number(b.dataset.n) === e.n);
    }
    entrada.addEventListener("input", revisar);
    entrada.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !poner.disabled) poner.click(); });
    poner.addEventListener("click", () => {
      const e = leer();
      if (e.error) return;
      const id = UI().agregarZona({ nombre: A.nombreLibre(resultado.nombre, UI().nombresEnUso()), rect: resultado.zona,
        capas: null, excluir: null, modo: "excluir", desmarcadas: [], escala: e.n,
        escala_dibujo: A.escalaDibujo(analisis, e.n), catalogo: resultado.catalogo });
      dialogo.close();
      UI().mensaje("«" + id + "» está en la hoja a " + A.escalaTexto(e.n) + ", completo y sin exportar.", "ok");
    });
    const botones = nodo("div", { class: "botones" });
    botones.append(poner, cancelar);
    const n3 = (v) => v.toFixed(3).replace(".", ",");
    cuerpo.replaceChildren(vista, mensaje, ...(avisos.children.length ? [avisos] : []),
      nodo("div", { class: "medida" }, "Tamaño real del dibujo: " + n3(resultado.dibujo_m[0]) + " × " +
        n3(resultado.dibujo_m[1]) + " m"),
      fila, opciones, info, otra, botones);
    revisar();
    const pintarVista = () => {
      if (!abierto || !panelDxf()) return;
      const p = panelDxf().previa({ dxf: abierto.dxf, zona: { rect: resultado.zona, capas: null, excluir: null } });
      if (p.estado === "pidiendo") return;
      clearInterval(abierto.reloj);
      vista.replaceChildren(p.estado === "lista" ? nodo("img", { src: p.url, alt: "El bloque completo" })
        : document.createTextNode(p.mensaje || "Sin vista previa."));
    };
    abierto.reloj = setInterval(pintarVista, 200);
    pintarVista();
  }

  async function agregar() {
    boton.disabled = true;
    boton.textContent = "Eligiendo el bloque…";
    let r = null;
    try {
      r = await cliente.elegirBloque(estilo());
    } catch (err) {
      UI().mensaje(err.message, "error");
    }
    boton.textContent = "Agregar bloque";
    boton.disabled = false;
    await seguir(r);
  }

  /** El cuadro de un bloque que el servidor está abriendo: {elegido, tarea}. */
  async function seguir(r) {
    if (!r || !r.tarea) return;
    mostrar(r.elegido);
    const este = abierto = { tarea: r.tarea.id, reloj: null };
    pintarAvance(r.tarea);
    let fin;
    try {
      fin = await S.seguirTarea(cliente, r.tarea.id, (foto) => {
        if (abierto === este) pintarAvance(foto);
      }, 200);
    } catch (err) {
      fin = { estado: "fallida", error: { mensaje: err.message } };
    }
    if (abierto !== este) return; // lo cerraron mientras tanto
    este.tarea = null;
    if (fin.estado !== "terminada") {
      dialogo.close();
      UI().mensaje(D.textoError(fin), "error");
      return;
    }
    este.resultado = fin.resultado;
    este.dxf = B.entradaDxf(fin.resultado.catalogo);
    este.analisis = A.analizarEscala(fin.resultado.textos, fin.resultado.tamano_m, B.margenHoja(), UI().zona());
    abiertos.set(este.dxf.sha256, registro(fin.resultado));
    pintarBloque();
  }

  boton.addEventListener("click", agregar);
  window.EditorPanelBloques = { es, catalogo, abrir, abrirTodos, limites, seguir };
  if (CARPETA) {
    cliente.estado().then((e) => {
      const listo = !!(e.bloques && e.bloques.disponible);
      boton.disabled = !listo;
      boton.title = listo ? "Elegir un DXF de «" + e.bloques.carpeta + "» y ponerlo completo en la hoja"
        : e.exportador.mensaje || "No disponible.";
      if (UI()) UI().refrescar(); // las vistas previas de un plano ya abierto
    }, (err) => { boton.title = err.message; });
  }
})();
