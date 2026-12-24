/*
 * Editor de planos — «DXF que cambiaron» (F2, etapa 2): al abrir un plano o un proyecto (y al arrancar el
 * editor), pregunta al servidor (POST /api/dxf/revisar) si el DXF de algún detalle cambió desde que se
 * exportó. El servidor compara sin descargar lo que OneDrive tiene solo en la nube (revisar_dxf.py).
 *
 * - En «Advertencias», en su propia lista («DXF que cambiaron», #avisos-dxf-cambiados): los cambiados y
 *   los que no se pudieron revisar, con el nombre del bloque y la hoja.
 * - En «En el plano»: los cambiados de la hoja activa llevan la clase «dxf-cambiado» (y su motivo en el
 *   title). La lista la repinta el editor: un MutationObserver vuelve a marcarla cada vez.
 * - Si el usuario quita un detalle, su aviso se va; si agrega o quita detalles, se vuelve a revisar
 *   (pasado un momento, por si hace varios cambios seguidos).
 *
 * No cambia ni re-exporta nada: el usuario quita el viejo y carga el nuevo. «Componer PDF»
 * (editor_panel_componer.js) llama a revisar() antes de componer y, con cambiados, pide confirmación.
 * Sin servidor (file://) no hace nada.
 *
 * window.EditorPanelRevisarDxf = { alAbrir, revisar (promesa de la lista, o null si no se pudo),
 *   desactualizados (los cambiados que siguen en el plano), lista (todo lo último) }
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const R = window.EditorRevisarDxf;
  const UI = () => window.EditorUI;
  const nada = { alAbrir: () => {}, revisar: async () => [], desactualizados: () => [], lista: () => [] };
  const conexion = S && R ? S.detectar(window.location) : null;
  if (!conexion) {
    window.EditorPanelRevisarDxf = nada;
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen del plano y del disco
    return n;
  }

  const titulo = nodo("h3", { class: "titulo-avisos-dxf" }, "DXF que cambiaron");
  const listaAvisos = nodo("ul", { id: "avisos-dxf-cambiados", class: "advertencias avisos-dxf" });
  const instruccion = nodo("p", { id: "ayuda-dxf-cambiados", class: "medida" }, R.INSTRUCCION);
  titulo.hidden = instruccion.hidden = listaAvisos.hidden = true;
  const advertencias = document.getElementById("advertencias");
  if (advertencias && advertencias.parentNode) {
    advertencias.parentNode.insertBefore(listaAvisos, advertencias.nextSibling);
    advertencias.parentNode.insertBefore(titulo, listaAvisos);
    advertencias.parentNode.insertBefore(instruccion, listaAvisos);
  }

  const x = { lista: [], vuelta: 0, huella: null, espera: null };

  const hojas = () => (UI() && UI().hojasParaExportar ? UI().hojasParaExportar() : null);
  const vigentes = () => R.vigentes(x.lista, hojas());

  function pintarAvisos() {
    const lista = vigentes();
    // Primero los cambiados (son los que piden hacer algo), luego los que no se pudieron revisar.
    const orden = R.cambiados(lista).concat(R.noVerificados(lista));
    listaAvisos.replaceChildren(...orden.map((item) =>
      nodo("li", { class: item.estado === R.CAMBIADO ? "aviso dxf-cambiado" : "info no-verificado",
        title: R.textoAviso(item) }, R.textoCorto(item))));
    titulo.hidden = listaAvisos.hidden = !orden.length;
    instruccion.hidden = !R.cambiados(lista).length; // los no revisados no piden quitar nada
  }

  function marcar() {
    const ul = document.getElementById("lista-plano");
    if (!ul || !UI()) return;
    const marcas = R.marcasPorHoja(vigentes())[UI().hojaActiva ? UI().hojaActiva() : 0] || {};
    const ids = Object.keys(marcas);
    for (const li of Array.from(ul.children)) {
      const id = ids.find((i) => R.esLineaDe(li.textContent, i));
      const antes = li.getAttribute("data-dxf-cambiado");
      const clases = (li.className || "").split(/\s+/).filter((c) => c && c !== "dxf-cambiado");
      if (id) clases.push("dxf-cambiado");
      li.className = clases.join(" ");
      if (id) {
        li.title = marcas[id];
        li.setAttribute("data-dxf-cambiado", "1");
      } else if (antes) {
        li.title = "";
        li.removeAttribute("data-dxf-cambiado");
      }
    }
  }

  function pintar() {
    pintarAvisos();
    marcar();
  }

  /** Pregunta al servidor. La lista (también la guarda), o null si no se pudo preguntar. */
  async function revisar() {
    const ui = UI();
    if (!ui || !ui.textoPlano) return null;
    const vuelta = ++x.vuelta;
    x.huella = R.huellaDetalles(hojas());
    let r;
    try {
      r = await cliente.revisarDxf(ui.textoPlano());
    } catch (err) {
      return null; // el servidor no respondió: no se avisa nada nuevo (componer dirá lo suyo)
    }
    if (vuelta !== x.vuelta) return x.lista; // ya hay otra pregunta más nueva
    x.lista = Array.isArray(r && r.dxf) ? r.dxf : [];
    pintar();
    return x.lista;
  }

  // El editor repinta «En el plano» a cada cambio: se vuelve a marcar. Si cambiaron los detalles del plano
  // (se quitó o se agregó uno), los avisos se ajustan ya y se pregunta otra vez un momento después.
  const ul = document.getElementById("lista-plano");
  if (ul && typeof MutationObserver === "function") {
    new MutationObserver(() => {
      pintar();
      const huella = R.huellaDetalles(hojas());
      if (x.huella !== null && huella !== x.huella) {
        clearTimeout(x.espera);
        x.espera = setTimeout(revisar, 800);
      }
    }).observe(ul, { childList: true });
  }

  window.EditorPanelRevisarDxf = {
    alAbrir: () => { revisar(); },
    revisar,
    desactualizados: () => R.cambiados(vigentes()),
    lista: () => vigentes(),
  };
  revisar(); // el plano con que arrancó el editor
})();
