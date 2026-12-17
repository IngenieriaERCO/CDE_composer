/*
 * Editor de planos — los botones «Abrir» y «Guardar» de la barra y el explorador de SharePoint.
 *
 * «Abrir» pregunta qué (plano, bloque, tabla u ortofoto) y de dónde. «Este equipo» pulsa el botón
 * de siempre de esa función (quedan ocultos en la barra: su lógica y sus avisos no cambian).
 * «SharePoint» abre el explorador: sitios y carpetas, búsqueda o un enlace pegado; el servidor
 * descarga lo elegido y se entrega a la misma función. «Guardar»: en este equipo o en una carpeta
 * de SharePoint. La lógica está en editor_sharepoint.js; todos los textos van con textContent.
 *
 * F5, R1b: el explorador abre donde se quedó la última vez para ese tipo: la carpeta del último bloque (o
 * de la última tabla) que se abrió; la primera vez, el último sitio visitado. Lo recuerda el servidor
 * (carpetas.json de este equipo) con las migas que se mandan al traer el archivo.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const P = window.EditorSharePoint;
  const conexion = S.detectar(window.location);
  const cliente = conexion ? S.crearCliente(conexion, window.fetch.bind(window)) : null;
  const UI = () => window.EditorUI;
  const SIN_SERVIDOR = "Para usar SharePoint, abra el editor con «Abrir editor.bat».";
  const VACIA = "No se ve nada aquí. Si su permiso está solo en subcarpetas, pegue el enlace de la " +
    "carpeta o use «Buscar».";

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen de SharePoint
    return n;
  }

  function boton(texto, alPulsar, atributos) {
    const b = nodo("button", Object.assign({ type: "button" }, atributos || {}), texto);
    b.addEventListener("click", alPulsar);
    return b;
  }

  function dialogoNuevo(clase, titulo, alCerrar) {
    const d = nodo("dialog", { class: clase, id: clase });
    const cabeza = nodo("div", { class: "cabeza-dialogo" });
    cabeza.append(nodo("h3", {}, titulo), boton("Cerrar", () => d.close()));
    d.appendChild(cabeza);
    d.addEventListener("close", () => {
      d.remove();
      if (alCerrar) alCerrar();
    });
    document.body.appendChild(d);
    d.showModal();
    return d;
  }

  // ---------------------------------------------------------------------------------------
  // Los dos menús.
  // ---------------------------------------------------------------------------------------

  function menuAbrir() {
    const d = dialogoNuevo("dialogo-menu", "Abrir");
    for (const [tipo, t] of Object.entries(P.TIPOS)) {
      const original = document.getElementById(t.boton);
      const listo = !original.hidden && !original.disabled;
      const local = boton("Este equipo", () => { d.close(); original.click(); },
        { "data-tipo": tipo, "data-origen": "local" });
      local.disabled = !listo;
      local.title = listo ? "" : original.title || "No disponible en este momento.";
      const nube = boton("SharePoint", () => { d.close(); explorar(tipo, "abrir"); },
        { "data-tipo": tipo, "data-origen": "sharepoint" });
      nube.disabled = !cliente || (tipo !== "plano" && !listo);
      nube.title = !cliente ? SIN_SERVIDOR : nube.disabled ? local.title : "";
      const fila = nodo("div", { class: "fila-menu" });
      const texto = nodo("div", { class: "texto-menu" });
      texto.append(nodo("strong", {}, t.titulo), nodo("span", { class: "dato" }, t.detalle));
      fila.append(texto, local, nube);
      d.appendChild(fila);
    }
  }

  function menuGuardar() {
    const local = () => document.getElementById("btn-guardar").click();
    if (!cliente) return local(); // sin servidor no hay SharePoint: se guarda como siempre
    const d = dialogoNuevo("dialogo-menu", "Guardar plano");
    const fila = nodo("div", { class: "fila-menu" });
    const texto = nodo("div", { class: "texto-menu" });
    texto.append(nodo("strong", {}, "¿Dónde?"), nodo("span", { class: "dato" }, "Ctrl+S guarda en este equipo."));
    fila.append(texto, boton("Este equipo", () => { local(); d.close(); }, { "data-origen": "local" }),
      boton("SharePoint", () => { d.close(); explorar("plano", "guardar"); }, { "data-origen": "sharepoint" }));
    d.appendChild(fila);
  }

  // ---------------------------------------------------------------------------------------
  // El explorador de SharePoint.
  // ---------------------------------------------------------------------------------------

  const INICIO = { clase: "sitios", texto: "Sitios" };
  let pila = [INICIO]; // dónde se quedó (mientras la página esté abierta; bloques y tablas: carpetas.json)
  let x = null; // {dialogo, cuerpo, cuenta, tipo, modo, pestana, turno, descarga, inicio}

  /** modo: "abrir" o "guardar" (tipo "plano"). */
  function explorar(tipo, modo) {
    const titulo = modo === "guardar" ? "Guardar el plano en SharePoint"
      : "Abrir desde SharePoint: " + P.TIPOS[tipo].titulo.toLowerCase();
    const dialogo = dialogoNuevo("dialogo-sharepoint", titulo, () => {
      if (x && x.descarga) cliente.cancelarDescarga(x.descarga).catch(() => {});
      x = null;
    });
    const cuenta = nodo("div", { class: "cuenta-sharepoint dato" });
    const cuerpo = nodo("div", { class: "cuerpo-sharepoint" });
    dialogo.append(cuenta, cuerpo);
    x = { dialogo, cuerpo, cuenta, tipo, modo, pestana: "explorar", turno: 0, descarga: null, inicio: false };
    revisarSesion();
  }

  /** Dónde empezar: bloques y tablas, la carpeta del último que se abrió; si no hay, el último sitio
   *  visitado (en esta página o el que recuerda el servidor), o «Sitios». Plano y ortofoto: donde se quedó
   *  en esta página; la primera vez, el último sitio. */
  async function prepararInicio(este) {
    if (este.inicio) return;
    este.inicio = true;
    const propio = este.tipo === "bloque" || este.tipo === "tabla";
    if (!propio && pila.length > 1) return;
    let camino = [];
    try {
      camino = P.pilaDesde((await cliente.sharepoint("inicio", { tipo: este.tipo })).camino);
    } catch (err) {
      // sin carpetas.json no pasa nada
    }
    if (x !== este) return;
    const sitioDeAqui = pila.filter((n) => n.clase === "sitio").pop();
    const deCarpeta = camino.length && camino[camino.length - 1].clase === "carpeta";
    if (propio && !deCarpeta && sitioDeAqui) camino = [sitioDeAqui];
    if (camino.length || propio) pila = [INICIO].concat(camino);
  }

  const aviso = (texto, clase) => nodo("div", { class: clase || "dato" }, texto);

  async function revisarSesion() {
    const este = x;
    este.cuerpo.replaceChildren(aviso("Revisando la sesión…"));
    let e;
    try {
      e = await cliente.sharepoint("estado");
    } catch (err) {
      e = { disponible: false, motivo: err.message };
    }
    if (x !== este) return;
    if (!e.disponible) return este.cuerpo.replaceChildren(aviso(e.motivo, "error-sharepoint"));
    if (!e.cuenta) return pintarEntrada(e.motivo);
    const salir = boton("Cerrar sesión", async () => {
      try {
        await cliente.sharepoint("salir", {});
      } catch (err) {
        return UI().mensaje(err.message, "error");
      }
      pila = [INICIO];
      if (x === este) revisarSesion();
    });
    este.cuenta.replaceChildren(nodo("span", {}, "Sesión: " + e.cuenta + " "), salir);
    await prepararInicio(este);
    if (x === este) pintar();
  }

  function pintarEntrada(motivo) {
    const este = x;
    este.cuenta.replaceChildren();
    const texto = aviso("Inicie sesión con su cuenta de Microsoft. Verá lo que su cuenta puede ver.");
    const entrar = boton("Iniciar sesión", async () => {
      entrar.disabled = true;
      texto.textContent = "Termine de iniciar sesión en la ventana del navegador que se abrió…";
      try {
        await cliente.sharepoint("entrar", {});
      } catch (err) {
        if (x === este) pintarEntrada(err.message);
        return;
      }
      if (x === este) revisarSesion();
    }, { class: "principal" });
    este.cuerpo.replaceChildren(texto, ...(motivo ? [aviso(motivo, "error-sharepoint")] : []), entrar);
  }

  /** Las pestañas y el contenido de la que está activa. */
  function pintar() {
    const pestanas = nodo("div", { class: "pestanas-sharepoint", role: "tablist" });
    const lista = x.modo === "guardar"
      ? [["explorar", "Explorar"], ["enlace", "Pegar enlace"]]
      : [["explorar", "Explorar"], ["buscar", "Buscar"], ["enlace", "Pegar enlace"]];
    for (const [id, texto] of lista) {
      pestanas.appendChild(boton(texto, () => { x.pestana = id; pintar(); },
        { role: "tab", "data-pestana": id, "aria-selected": String(x.pestana === id) }));
    }
    const zona = nodo("div", { class: "zona-sharepoint" });
    x.cuerpo.replaceChildren(pestanas, zona);
    x.turno += 1;
    if (x.pestana === "buscar") pintarBuscar(zona);
    else if (x.pestana === "enlace") pintarEnlace(zona);
    else pintarExplorar(zona);
  }

  /** Pide algo y pinta la respuesta, salvo que ya se haya cambiado de sitio. */
  async function pedirEn(caja, peticion, alLlegar) {
    const este = x;
    const turno = ++este.turno;
    caja.replaceChildren(aviso("Consultando SharePoint…"));
    try {
      const r = await peticion();
      if (x === este && este.turno === turno) alLlegar(r);
    } catch (err) {
      if (x !== este || este.turno !== turno) return;
      if (err.estadoHttp === 401) return pintarEntrada(err.message);
      caja.replaceChildren(aviso(err.message, "error-sharepoint"));
    }
  }

  function fila(icono, nombre, dato, alPulsar) {
    const li = nodo("li", {});
    const b = boton("", alPulsar);
    b.append(nodo("span", { class: "icono" }, icono), nodo("span", { class: "nombre" }, nombre),
      nodo("span", { class: "dato" }, dato || ""));
    li.appendChild(b);
    return li;
  }

  function filaEntrada(entrada, conUbicacion) {
    if (entrada.es_carpeta) {
      return fila("📁", entrada.nombre, "", () => {
        pila = pila.concat({ clase: "carpeta", drive: entrada.drive, item: entrada.id, texto: entrada.nombre });
        pintar();
      });
    }
    const dato = [conUbicacion ? entrada.donde : "", P.tamanoTexto(entrada.tamano)].filter(Boolean).join(" · ");
    return fila("📄", entrada.nombre, dato, () => traer(entrada));
  }

  function pintarExplorar(zona) {
    const nivel = pila[pila.length - 1];
    const migas = nodo("nav", { class: "migas" });
    pila.forEach((n, i) => {
      migas.appendChild(boton(n.texto, () => { pila = pila.slice(0, i + 1); pintar(); }));
    });
    const caja = nodo("div", { class: "lista-sharepoint" });
    zona.append(migas);
    if (nivel.clase === "sitios") {
      const filtro = nodo("input", { type: "search", placeholder: "Nombre del sitio", autocomplete: "off" });
      filtro.value = nivel.filtro || "";
      filtro.addEventListener("keydown", (ev) => { if (ev.key === "Enter") cargar(); });
      const barra = nodo("div", { class: "barra-sharepoint" });
      barra.append(filtro, boton("Buscar sitio", () => cargar()));
      zona.append(barra);
      const cargar = () => {
        nivel.filtro = filtro.value.trim();
        pedirEn(caja, () => cliente.sharepoint("sitios", { texto: nivel.filtro }), (r) => {
          const ul = nodo("ul", {});
          for (const s of r.sitios) {
            ul.appendChild(fila("🏢", s.nombre, s.ruta, () => {
              pila = pila.concat({ clase: "sitio", id: s.id, texto: s.nombre });
              pintar();
            }));
          }
          caja.replaceChildren(r.sitios.length ? ul : aviso("No se encontraron sitios."));
        });
      };
      zona.append(caja);
      cargar();
    } else if (nivel.clase === "sitio") {
      zona.append(caja);
      pedirEn(caja, () => cliente.sharepoint("bibliotecas", { sitio: nivel.id }), (r) => {
        const ul = nodo("ul", {});
        for (const b of r.bibliotecas) {
          ul.appendChild(fila("📚", b.nombre, "", () => {
            pila = pila.concat({ clase: "carpeta", drive: b.id, item: null, texto: b.nombre });
            pintar();
          }));
        }
        caja.replaceChildren(r.bibliotecas.length ? ul : aviso("El sitio no tiene bibliotecas visibles."));
      });
    } else {
      zona.append(caja);
      if (x.modo === "guardar") zona.append(barraGuardar(nivel));
      const soloCarpetas = x.modo === "guardar";
      pedirEn(caja, () => cliente.sharepoint("carpeta", { drive: nivel.drive, item: nivel.item }), (r) => {
        const vistas = P.visibles(r.entradas, x.tipo || "plano", soloCarpetas);
        const ul = nodo("ul", {});
        for (const e of vistas) ul.appendChild(filaEntrada(e));
        const vacio = !r.entradas.length ? VACIA : soloCarpetas ? "No hay subcarpetas."
          : "Aquí no hay carpetas ni " + P.TIPOS[x.tipo].extensiones.join(" / ") + ".";
        caja.replaceChildren(vistas.length ? ul : aviso(vacio));
      });
      return;
    }
    if (x.modo === "guardar") zona.append(aviso("Entre en una carpeta de una biblioteca para guardar."));
  }

  function pintarBuscar(zona) {
    const entrada = nodo("input", { type: "search", placeholder: "Parte del nombre o del proyecto", autocomplete: "off" });
    entrada.value = x.busqueda || "";
    const caja = nodo("div", { class: "lista-sharepoint" });
    const buscar = () => {
      x.busqueda = entrada.value.trim();
      pedirEn(caja, () => cliente.sharepoint("buscar", { texto: x.busqueda, tipo: x.tipo }), (r) => {
        const ul = nodo("ul", {});
        for (const e of r.entradas) ul.appendChild(filaEntrada(e, true));
        caja.replaceChildren(r.entradas.length ? ul : aviso("Sin resultados."));
      });
    };
    entrada.addEventListener("keydown", (ev) => { if (ev.key === "Enter") buscar(); });
    const barra = nodo("div", { class: "barra-sharepoint" });
    barra.append(entrada, boton("Buscar", buscar));
    zona.append(barra, aviso("Busca " + P.TIPOS[x.tipo].extensiones.join(" / ") + " en todo lo que su cuenta puede ver."), caja);
    entrada.focus();
  }

  function pintarEnlace(zona) {
    const entrada = nodo("input", { type: "url", placeholder: "Enlace de una carpeta o de un archivo de SharePoint", autocomplete: "off" });
    const caja = nodo("div", { class: "lista-sharepoint" });
    const ir = () => {
      const url = entrada.value.trim();
      if (!url) return;
      pedirEn(caja, () => cliente.sharepoint("enlace", { url }), (r) => {
        const e = r.entrada;
        if (e.es_carpeta) {
          pila = [INICIO, { clase: "carpeta", drive: e.drive, item: e.id, texto: e.nombre }];
          x.pestana = "explorar";
          return pintar();
        }
        if (x.modo === "guardar") {
          return caja.replaceChildren(aviso("Ese enlace es de un archivo: pegue el de una carpeta.", "error-sharepoint"));
        }
        if (!P.sirve(e.nombre, x.tipo)) {
          return caja.replaceChildren(aviso("«" + e.nombre + "» no es " + P.TIPOS[x.tipo].detalle + ".", "error-sharepoint"));
        }
        traer(e);
      });
    };
    entrada.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ir(); });
    const barra = nodo("div", { class: "barra-sharepoint" });
    barra.append(entrada, boton("Ir", ir));
    zona.append(barra, caja);
    entrada.focus();
  }

  // ---------------------------------------------------------------------------------------
  // Traer un archivo y entregarlo a su función.
  // ---------------------------------------------------------------------------------------

  const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));

  async function traer(entrada) {
    const este = x;
    const { tipo } = este;
    este.turno += 1;
    const barra = nodo("progress", { max: "100" });
    const texto = aviso("Descargando «" + entrada.nombre + "»…");
    este.cuerpo.replaceChildren(texto, barra, boton("Cancelar", () => este.dialogo.close()));
    let fin;
    try {
      const panelDxf = window.EditorPanelDxf;
      const estilo = tipo === "bloque" && panelDxf && panelDxf.estiloPedido ? panelDxf.estiloPedido() : undefined;
      // Desde «Explorar», las migas llevan a la carpeta del archivo: el servidor las recuerda para la próxima vez.
      const camino = este.pestana === "explorar" ? P.caminoDe(pila) : null;
      const r = await cliente.sharepoint("traer", { drive: entrada.drive, item: entrada.id, tipo, estilo, camino });
      este.descarga = r.descarga;
      do {
        await espera(400);
        if (x !== este) return; // cerraron el cuadro: ya se canceló
        fin = await cliente.descargaSharePoint(r.descarga);
        const p = P.porcentaje(fin.bytes, fin.total);
        if (p !== null) barra.value = p;
        texto.textContent = "Descargando «" + fin.nombre + "»: " + P.tamanoTexto(fin.bytes) + " de " + P.tamanoTexto(fin.total);
      } while (fin.estado === "en_curso");
    } catch (err) {
      fin = { estado: "fallida", error: err.message };
    }
    if (x !== este) return;
    este.descarga = null;
    if (fin.estado !== "terminada") {
      este.cuerpo.replaceChildren(aviso(fin.error || "Se canceló la descarga.", "error-sharepoint"), boton("Volver", () => pintar()));
      return;
    }
    entregar(tipo, fin.resultado, este.dialogo);
  }

  function entregar(tipo, r, dialogo) {
    if (tipo === "plano" && UI().hayCambios() && !window.confirm("Hay cambios sin guardar. ¿Abrir otro plano de todos modos?")) {
      return dialogo.close();
    }
    dialogo.close();
    if (tipo === "plano") {
      if (UI().abrirTexto(r.texto, r.nombre) && UI().viejo() && window.EditorPanelHojas) window.EditorPanelHojas.ofrecerIndice();
    } else if (tipo === "bloque") {
      window.EditorPanelBloques.seguir(r);
    } else if (tipo === "tabla") {
      window.EditorPanelTablas.abrirArchivo(r.archivo);
    } else {
      window.EditorPanelOrtofoto.usar(r);
    }
  }

  // ---------------------------------------------------------------------------------------
  // Guardar en SharePoint.
  // ---------------------------------------------------------------------------------------

  function barraGuardar(nivel) {
    const barra = nodo("div", { class: "barra-sharepoint guardar-sharepoint" });
    const nombre = nodo("input", { type: "text", "aria-label": "Nombre del archivo", autocomplete: "off" });
    nombre.value = UI().nombreParaGuardar();
    const guardar = boton("Guardar aquí", async () => {
      const archivo = P.nombreDeGuardado(nombre.value);
      if (!archivo) return UI().mensaje("Escriba el nombre del archivo.", "error");
      const texto = UI().textoPlano();
      // Referencias locales (F5): aviso «Guardar igual» / «Cancelar» (aquí no se deja copia del original).
      const locales = (() => { try { return P.referenciasLocales(JSON.parse(texto)); } catch (e) { return []; } })();
      if (locales.length && window.EditorDialogo && !(await window.EditorDialogo.preguntar({ id: "dialogo-locales",
        titulo: "Referencias locales", texto: P.AVISO_LOCALES, lista: locales.map(P.textoLocal),
        botones: [{ texto: "Guardar igual", valor: true, principal: true, id: "btn-guardar-igual" },
          { texto: "Cancelar", valor: false, id: "btn-cancelar-locales" }] }))) return;
      const cuerpo = { drive: nivel.drive, carpeta: nivel.item || "root", nombre: archivo, texto, reemplazar: false };
      const dialogo = x.dialogo;
      guardar.disabled = true;
      try {
        try {
          await cliente.sharepoint("guardar", cuerpo);
        } catch (err) {
          if (err.estadoHttp !== 409 || !window.confirm("Ya existe «" + archivo + "» en esa carpeta. ¿Reemplazarlo? " +
            "SharePoint conserva la versión anterior en su historial.")) throw err;
          await cliente.sharepoint("guardar", Object.assign(cuerpo, { reemplazar: true }));
        }
      } catch (err) {
        guardar.disabled = false;
        return UI().mensaje("No se guardó en SharePoint: " + err.message, "error");
      }
      UI().guardadoFuera(archivo, texto);
      dialogo.close();
      UI().mensaje("Plano guardado en SharePoint: «" + archivo + "» en «" + nivel.texto + "».", "ok");
    }, { class: "principal" });
    barra.append(nodo("label", {}, "Nombre"), nombre, guardar);
    return barra;
  }

  document.getElementById("btn-menu-abrir").addEventListener("click", menuAbrir);
  document.getElementById("btn-menu-guardar").addEventListener("click", menuGuardar);
})();
