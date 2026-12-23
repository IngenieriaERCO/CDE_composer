/*
 * Editor de planos — abrir un plano versión 12 en cualquier equipo (F5, R1b-3 a R1b-5).
 *
 * Al abrir un plano con archivos «sp:» (bloques, tablas e imagen de localización de SharePoint), los manda al servidor
 * (POST /api/sharepoint/preparar): una consulta $batch, y baja a la caché de este equipo lo que falte. Después:
 *
 * - avisa lo que falta (sin conexión), lo que ya no existe y lo que cambió en SharePoint;
 * - un archivo reemplazado (otro id en la misma ruta; decisión C): pregunta «Usar el nuevo» / «No usarlo», y
 *   NUNCA lo usa sin preguntar;
 * - un archivo movido en SharePoint (mismo id, otra ruta): el plano pasa a nombrarlo por su ruta nueva;
 * - si algo cambió en el plano o se bajó, lo vuelve a abrir (las tablas y los bloques se piden otra vez a la
 *   caché) y luego pide «DXF cambió» (editor_panel_revisar_dxf.js).
 *
 * Decisión B (`confirmarVersionActual`, antes de exportar o componer): un DXF de bloques sin exportar que cambió
 * en SharePoint y del que este equipo solo tiene la versión actual NO se exporta en silencio: «Usar la versión
 * actual (el PDF saldrá con el DXF nuevo)» / «Cancelar».
 *
 * Sin servidor (file://) solo pide «DXF cambió».
 *
 * Los avisos de la decisión B se juntan mientras el plano siga abierto (`avisos()`): «Componer PDF» los manda al
 * registro de la composición aunque se haya exportado antes con «Exportar».
 *
 * Las imágenes de localización que cambiaron, se reemplazaron o faltan quedan FIJAS en «Advertencias», en su propia
 * lista (#avisos-imagen-localizacion) y con su hoja: la línea de mensajes se esconde sola a los 6 segundos. El aviso se
 * va al elegir la imagen otra vez (`alElegirImagen`), al quitarla o al borrar su hoja (`alCambiarPlano`).
 *
 * window.EditorPanelPreparar = { alAbrir, resultados, confirmarVersionActual, avisos, alCambiarPlano, alElegirImagen }
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const P = window.EditorSharePoint;
  const UI = () => window.EditorUI;
  const PB = () => window.EditorPanelBloques;
  const RV = () => window.EditorPanelRevisarDxf;
  const D = () => window.EditorDialogo;
  const revisar = () => { if (RV()) RV().alAbrir(); };
  const conexion = S && P ? S.detectar(window.location) : null;
  if (!conexion) {
    window.EditorPanelPreparar = { alAbrir: revisar, resultados: () => [],
      confirmarVersionActual: async () => ({ seguir: true, avisos: [] }), avisos: () => [],
      alCambiarPlano: () => {}, alElegirImagen: () => {} };
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  let turno = 0;
  let ultimos = []; // los resultados de la última preparación (por archivo)
  let avisosB = []; // «se usó la versión actual» (decisión B), para el registro de la composición
  const pausa = (ms) => new Promise((listo) => setTimeout(listo, ms));

  const plano = () => JSON.parse(UI().textoPlano());

  // La lista fija de «Advertencias»: imágenes de localización de todas las hojas.
  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos)) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen del plano y de SharePoint
    return n;
  }
  const tituloImagen = nodo("h3", { class: "titulo-avisos-dxf" }, "Imagen de localización en SharePoint");
  const listaImagen = nodo("ul", { id: "avisos-imagen-localizacion", class: "advertencias avisos-dxf" });
  tituloImagen.hidden = listaImagen.hidden = true;
  const advertencias = document.getElementById("advertencias");
  if (advertencias && advertencias.parentNode) {
    advertencias.parentNode.insertBefore(listaImagen, advertencias.nextSibling);
    advertencias.parentNode.insertBefore(tituloImagen, listaImagen);
  }

  function pintarImagenes() {
    // Sin nada de imágenes no hace falta leer el plano (se llama en cada cambio de la hoja).
    const lista = ultimos.some((a) => a.tipo === "imagen") ? P.avisosImagenPorHoja(plano(), ultimos) : [];
    listaImagen.replaceChildren(...lista.map((a) => nodo("li", { class: "aviso" }, a.texto)));
    tituloImagen.hidden = listaImagen.hidden = !lista.length;
  }

  let pintada = null;
  /** El plano cambió (se eligió o se quitó una imagen, se deshizo, se borró una hoja): un solo repaso por tanda. */
  function alCambiarPlano() {
    if (pintada === null) pintada = setTimeout(() => { pintada = null; pintarImagenes(); }, 60);
  }

  /** Se eligió una imagen de SharePoint: `ref`, lo que guarda el plano. */
  function alElegirImagen(ref) {
    ultimos = P.conImagenElegida(ultimos, ref);
    alCambiarPlano();
  }

  /** Sigue la tarea de «preparar» (con su avance en la línea de mensajes). Su resultado, o null si otro plano
   *  se abrió mientras tanto. */
  async function seguir(ident, mio) {
    for (;;) {
      const t = await cliente.descargaSharePoint(ident);
      if (mio !== turno) return null;
      if (t.estado === "terminada") return t.resultado;
      if (t.estado !== "en_curso") throw new Error(t.error || "La preparación se canceló.");
      UI().mensaje("SharePoint: revisando los archivos del plano… " + (t.hechos || 0) + " de " + t.total +
        (t.nombre ? " («" + t.nombre + "»)" : ""), "");
      await pausa(300);
    }
  }

  /** Abre de la caché la versión actual de un DXF (por biblioteca e id) y da su SHA-256 (o null si falla). */
  async function shaActual(drive, item) {
    const r = await cliente.abrirBloque(null, null, { drive, item });
    const fin = await S.seguirTarea(cliente, r.tarea.id, () => {}, 200);
    if (fin.estado !== "terminada") throw new Error((fin.error && fin.error.mensaje) || "No se pudo abrir el DXF.");
    return fin.resultado.catalogo.dxf.sha256;
  }

  /** Vuelve a abrir el plano con sus referencias nuevas (o solo para que tablas y bloques se pidan otra vez). */
  async function reabrir(objeto, cambio) {
    UI().reabrirSp(JSON.stringify(objeto), cambio);
    if (!PB() || !UI().hojasParaExportar) return;
    const todas = () => [].concat(...UI().hojasParaExportar().map((h) => h.colocaciones));
    await PB().abrirTodos(todas());
    // Un DXF que se pidió ANTES de bajarlo (su pedido seguía en curso) quedó con «no está en este equipo»: otra vez.
    await PB().abrirTodos(todas());
    UI().refrescar();
  }

  async function alAbrir() {
    const mio = ++turno;
    ultimos = [];
    avisosB = [];
    pintarImagenes(); // los avisos del plano de antes
    const ui = UI();
    let objeto;
    try {
      objeto = plano();
    } catch (err) {
      revisar();
      return;
    }
    const refs = P.referenciasSp(objeto);
    if (!refs.length) {
      revisar();
      return;
    }
    let resultado;
    try {
      resultado = await seguir((await cliente.sharepoint("preparar", { archivos: refs })).descarga, mio);
    } catch (err) {
      if (mio === turno) ui.mensaje("No se pudieron revisar los archivos de SharePoint del plano: " + err.message, "aviso");
      revisar();
      return;
    }
    if (!resultado) return;
    ultimos = resultado.archivos || [];
    pintarImagenes();
    if (window.EditorPanelLocalizacion) window.EditorPanelLocalizacion.olvidarSharePoint(); // se pide otra vez a la caché
    const res = P.resumenPreparar(resultado);
    let cambio = false;
    for (const m of res.movidos) {
      if (P.cambiarReferencia(objeto, m, { archivo: m.actual.archivo, quickxor: m.actual.quickxor,
        modificado: m.actual.modificado, bytes: m.actual.bytes }) > 0) {
        cambio = true;
        res.lineas.push("«" + m.archivo.replace(/^sp:/, "") + "» se movió en SharePoint: el plano ahora lo nombra «" +
          m.actual.archivo.replace(/^sp:/, "") + "».");
      }
    }
    for (const a of res.reemplazados) { // decisión C: siempre se pregunta
      const usar = await D().preguntar({
        id: "dialogo-reemplazado",
        titulo: "Archivo reemplazado en SharePoint",
        texto: a.mensaje,
        nota: "El archivo que nombra el plano ya no existe; en su lugar hay otro con el mismo nombre (se borró y se " +
          "subió de nuevo). Si no lo usa, el plano sigue nombrando el de antes.",
        botones: [{ texto: "Usar el nuevo", valor: true, id: "btn-usar-reemplazo" },
          { texto: "No usarlo", valor: false, principal: true, id: "btn-no-usar-reemplazo" }],
      });
      if (mio !== turno) return;
      if (!usar) continue;
      try {
        const nuevo = { tipo: a.tipo, archivo: a.actual.archivo, drive: a.drive, item: a.actual.item };
        for (const k of ["quickxor", "modificado", "bytes"]) if (a.actual[k] !== undefined) nuevo[k] = a.actual[k];
        const fin = await seguir((await cliente.sharepoint("preparar", { archivos: [nuevo] })).descarga, mio);
        if (!fin) return;
        const b = fin.archivos[0];
        if (!b || !b.en_cache) throw new Error((b && b.mensaje) || "no se pudo bajar");
        const actual = Object.assign({}, a.actual);
        if (a.tipo === "bloque") actual.sha256 = await shaActual(a.drive, a.actual.item);
        if (P.cambiarReferencia(objeto, a, actual) > 0) cambio = true;
        ultimos = ultimos.filter((u) => !(u.drive === a.drive && u.item === a.item)).concat(fin.archivos);
        res.lineas.push("«" + a.archivo.replace(/^sp:/, "") + "»: se usa el archivo nuevo de SharePoint.");
      } catch (err) {
        res.lineas.push("«" + a.archivo.replace(/^sp:/, "") + "»: no se pudo usar el archivo nuevo: " + err.message);
      }
    }
    if (mio !== turno) return;
    if (cambio || res.bajados) reabrir(objeto, cambio);
    pintarImagenes();
    if (res.lineas.length) UI().mensaje(res.lineas.join("\n"), "aviso");
    else if (res.bajados) UI().mensaje("SharePoint: " + res.bajados + " archivo(s) del plano bajados a este equipo.", "ok");
    revisar();
  }

  /** Los detalles sin su paquete que se van a exportar con el estilo del editor (el plano no guardaba el suyo): sus
   *  avisos, para el registro de la composición (una vez cada uno). */
  function anotarEstilos() {
    const sin = UI().zonasSinPaquete ? UI().zonasSinPaquete().filter((z) => !z.estilo) : [];
    if (!sin.length) return;
    const DX = window.EditorPanelDxf;
    const elegido = DX && DX.estiloPedido ? DX.estiloPedido() : null;
    for (const z of sin) {
      const a = P.avisoEstiloEditor(z.id, elegido);
      if (!avisosB.some((x) => x.startsWith("«" + z.id + "»: se exportó con el estilo"))) avisosB.push(a);
    }
  }

  /** Decisión B. {seguir: false} si el usuario cancela; si no, {seguir: true, avisos: [para el registro]}. */
  async function confirmarVersionActual() {
    const ui = UI();
    if (!ui) return { seguir: true, avisos: [] };
    anotarEstilos();
    const objeto = plano();
    const sinPaquete = ui.zonasSinPaquete ? ui.zonasSinPaquete().map((z) => z.nombre) : [];
    const lista = P.soloVersionActual(P.dxfPendientes(objeto, sinPaquete), ultimos);
    if (!lista.length) return { seguir: true, avisos: [] };
    const usar = await D().preguntar({
      id: "dialogo-version-actual",
      titulo: "DXF que cambiaron en SharePoint",
      texto: "Estos DXF tienen bloques sin exportar y cambiaron en SharePoint. En este equipo solo está la versión " +
        "actual, no la que tenía el plano:",
      lista: lista.map((l) => l.nombre),
      botones: [{ texto: "Usar la versión actual (el PDF saldrá con el DXF nuevo)", valor: true, id: "btn-usar-version-actual" },
        { texto: "Cancelar", valor: false, principal: true, id: "btn-cancelar-version-actual" }],
    });
    if (!usar) return { seguir: false, avisos: [] };
    const avisos = [];
    for (const l of lista) {
      const sha = await shaActual(l.ref.drive, l.ref.item);
      P.cambiarReferencia(objeto, l.ref, Object.assign({}, l.actual, { sha256: sha }));
      ultimos = ultimos.map((u) => (u.drive === l.ref.drive && u.item === l.ref.item
        ? Object.assign({}, u, { estado: "igual", version_en_cache: "plano" }) : u));
      avisos.push(P.avisoVersionActual(l.nombre));
    }
    avisosB = avisosB.concat(avisos.filter((a) => !avisosB.includes(a)));
    reabrir(objeto, true);
    UI().mensaje(avisos.join("\n"), "aviso");
    return { seguir: true, avisos };
  }

  /** Lo que va a «Advertencias» de la composición: lo de la decisión B y la imagen de localización que cambió. */
  const avisos = () => avisosB.concat(P.avisosImagen(plano(), ultimos));

  window.EditorPanelPreparar = { alAbrir, resultados: () => ultimos.slice(), confirmarVersionActual, avisos,
    alCambiarPlano, alElegirImagen };
})();
