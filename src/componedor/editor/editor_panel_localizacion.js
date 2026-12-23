/*
 * Editor de planos — «Cargar imagen de localización» (panel debajo del Rótulo). Solo pantalla: la
 * lógica está en editor_localizacion.js y la conexión en editor_servidor.js; la imagen en la hoja
 * la dibuja editor_ui.js.
 *
 * - La imagen (PNG o JPG de QGIS) la elige el cuadro nativo del servidor; si el plano ya tiene
 *   una, el cuadro se abre en su carpeta. El plano guarda {archivo, bytes, modificado} en el
 *   campo de tipo "imagen" del rótulo; la imagen nunca va dentro del plano.json.
 * - Si lo elegido no coincide con lo del plano (nombre, tamaño o fecha), el plano no cambia: se
 *   avisa y se ofrece «Usar la cargada en el plano».
 * - Con imagen y la escala de localización vacía: aviso amarillo (en el PDF sale «DEFINIR»).
 * - «Desde SharePoint…» (plano versión 13): el mismo explorador de «Abrir». El plano guarda la referencia «sp:» y la
 *   imagen se pide a la caché de este equipo por sus ids, al abrir el plano y en cada hoja la suya (`nube`).
 * - Sin servidor: se ve qué imagen usa el plano y se conserva al guardar, pero no se dibuja.
 *
 * window.EditorPanelLocalizacion (lo usa editor_ui.js):
 *   imagen() → {url, px} si la cargada es la del plano; null si no.
 *   repintar(), alCambiarRotulo(); usarSharePoint(ficha), la recién elegida; olvidarSharePoint(), volver a pedirlas.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const LO = window.EditorLocalizacion;
  const panel = document.getElementById("panel-localizacion");
  if (!panel) return;
  const UI = () => window.EditorUI || null;
  const DATOS = JSON.parse(document.getElementById("datos-editor").textContent);
  const CAMPO = LO.campoImagen(DATOS.rotulo && DATOS.rotulo.definicion);
  const conexion = S.detectar(window.location);
  const cliente = conexion ? S.crearCliente(conexion, window.fetch.bind(window)) : null;
  const vista = { ficha: null, url: null, error: null, ocupado: false };
  window.EditorPruebaLocalizacion = { vista };

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto;
    return n;
  }

  const valorPlano = () => (UI() && CAMPO ? UI().rotuloValor(CAMPO.nombre) : undefined);
  const escala = () => (UI() && CAMPO && CAMPO.campo_escala ? UI().rotuloValor(CAMPO.campo_escala) : undefined);
  const esLaDelPlano = () => {
    const v = valorPlano();
    return !!(v && vista.ficha && !vista.ficha.cambio && LO.diferencias(v, vista.ficha).length === 0);
  };

  // Las de SharePoint, por «biblioteca|id»: {ficha, url, error, cargando}.
  const nube = new Map();
  const claveSp = (v) => v.drive + "|" + v.item;

  /** Lo que se sabe de la imagen «sp:» `v`; la primera vez, la pide al servidor y vuelve a dibujar cuando llega. */
  function deSharePoint(v) {
    const clave = claveSp(v);
    if (nube.has(clave)) return nube.get(clave);
    const e = { ficha: null, url: null, error: null, cargando: true };
    nube.set(clave, e);
    if (!cliente) return Object.assign(e, { cargando: false });
    (async () => {
      try {
        const ficha = (await cliente.localizacionSp(v)).localizacion;
        const url = URL.createObjectURL(await cliente.imagenLocalizacionSp(v));
        Object.assign(e, { ficha, url });
      } catch (err) {
        e.error = err.message;
      }
      e.cargando = false;
      if (nube.get(clave) !== e) { // se olvidó mientras llegaba
        if (e.url) URL.revokeObjectURL(e.url);
        return;
      }
      pintar();
      if (UI()) UI().refrescar();
    })();
    return e;
  }

  function olvidar(clave) {
    const e = nube.get(clave);
    if (e && e.url) URL.revokeObjectURL(e.url);
    nube.delete(clave);
  }

  function olvidarSharePoint() {
    if (!nube.size) return;
    [...nube.keys()].forEach(olvidar);
    pintar();
    if (UI()) UI().refrescar();
  }

  /** La imagen recién traída de SharePoint ({localizacion: ficha}): queda en la hoja activa. */
  function usarSharePoint(r) {
    const valor = LO.valorParaPlano(r.localizacion);
    olvidar(claveSp(valor)); // pudo bajarse una versión nueva del mismo archivo
    vista.error = null;
    if (window.EditorPanelPreparar) window.EditorPanelPreparar.alElegirImagen(valor); // su aviso fijo se va
    fijar(valor);
    UI().refrescar();
  }

  function imagen() {
    const v = valorPlano();
    if (LO.esSp(v)) {
      const e = deSharePoint(v);
      return e.url ? { url: e.url, px: e.ficha.px } : null;
    }
    return esLaDelPlano() && vista.url ? { url: vista.url, px: vista.ficha.px } : null;
  }

  async function bajarImagen() {
    if (vista.url) URL.revokeObjectURL(vista.url);
    vista.url = null;
    if (!vista.ficha || vista.ficha.cambio) return;
    try {
      vista.url = URL.createObjectURL(await cliente.imagenLocalizacion());
    } catch (err) {
      vista.error = err.message;
    }
  }

  function fijar(valor) {
    UI().cambiarRotulo(CAMPO.nombre, valor);
    pintar();
  }

  function pintar() {
    if (!CAMPO) {
      panel.replaceChildren(nodo("p", { class: "ayuda" }, "El formato no tiene recuadro de imagen de localización."));
      return;
    }
    const v = valorPlano();
    const hijos = [];
    if (vista.error) hijos.push(nodo("div", { class: "aviso-ortofoto error" }, vista.error));
    if (!conexion) {
      hijos.push(nodo("p", { class: "ayuda" }, (v ? "El plano usa la imagen «" + v.archivo.replace(/^sp:/, "") + "». " : "Sin imagen. ") +
        "Para cargar una, abra el editor con «Abrir editor.bat»; con doble clic se conserva al guardar, pero no se dibuja."));
      panel.replaceChildren(...hijos);
      return;
    }
    const boton = nodo("button", { type: "button", id: "btn-cargar-localizacion" },
      vista.ocupado ? "Eligiendo imagen…" : "Cargar imagen de localización");
    if (vista.ocupado) boton.disabled = true;
    boton.title = "Un PNG o JPG exportado de QGIS: va entero en el recuadro de Localización, centrado, a ~" + CAMPO.ppp + " ppp";
    boton.addEventListener("click", cargar);
    const nubeBoton = nodo("button", { type: "button", id: "btn-localizacion-sharepoint" }, "Desde SharePoint…");
    nubeBoton.title = "Un PNG o JPG de SharePoint: se ve en cualquier equipo que abra el plano";
    nubeBoton.disabled = vista.ocupado || !window.EditorPanelAbrir;
    nubeBoton.addEventListener("click", () => window.EditorPanelAbrir.explorar("imagen"));
    hijos.push(boton, nubeBoton);
    if (LO.esSp(v)) {
      hijos.push(...fichaSharePoint(v));
    } else if (vista.ficha) {
      const ficha = nodo("div", { class: "ficha-ortofoto" });
      for (const l of LO.lineasFicha(CAMPO, vista.ficha)) ficha.appendChild(nodo("div", {}, l));
      hijos.push(ficha);
      if (vista.ficha.cambio) hijos.push(nodo("div", { class: "aviso-ortofoto error" }, "La imagen cambió en el disco desde que se cargó: vuelva a cargarla."));
    }
    if (LO.esSp(v)) {
      // Ya se dijo todo en su ficha: la elegida de este equipo no cuenta.
    } else if (v && vista.ficha && !esLaDelPlano() && !vista.ficha.cambio) {
      const aviso = nodo("div", { class: "aviso-ortofoto elegir" }, "La imagen elegida no coincide con la del plano («" + v.archivo + "»):");
      const lista = nodo("ul");
      for (const d of LO.diferencias(v, vista.ficha)) lista.appendChild(nodo("li", {}, d));
      aviso.appendChild(lista);
      const usar = nodo("button", { type: "button", id: "btn-usar-localizacion" }, "Usar la cargada en el plano");
      usar.addEventListener("click", () => fijar(LO.valorParaPlano(vista.ficha)));
      aviso.appendChild(usar);
      hijos.push(aviso);
    } else if (v && !vista.ficha) {
      hijos.push(nodo("p", { class: "ayuda" }, "El plano usa la imagen «" + v.archivo + "»: cárguela con el botón para verla."));
    } else if (!v && vista.ficha) {
      const usar = nodo("button", { type: "button", id: "btn-usar-localizacion" }, "Usar en este plano");
      usar.addEventListener("click", () => fijar(LO.valorParaPlano(vista.ficha)));
      hijos.push(nodo("div", { class: "aviso-ortofoto info" }, "Esta imagen no está en el plano."), usar);
    }
    if (v && LO.escalaVacia(escala())) hijos.push(nodo("div", { class: "aviso-ortofoto elegir", id: "aviso-escala-localizacion" }, LO.AVISO_ESCALA));
    if (v) {
      const quitar = nodo("button", { type: "button", id: "btn-quitar-localizacion" }, "Quitar imagen de localización");
      quitar.addEventListener("click", () => {
        if (!window.confirm("¿Quitar la imagen de localización del plano? (El archivo no se toca.)")) return;
        fijar(undefined);
      });
      hijos.push(quitar);
    }
    panel.replaceChildren(...hijos);
  }

  /** La ficha de la imagen «sp:» del plano, o por qué no se ve. */
  function fichaSharePoint(v) {
    const nombre = v.archivo.replace(/^sp:/, "");
    const e = deSharePoint(v);
    if (!e.ficha) {
      return [nodo("div", { class: e.error ? "aviso-ortofoto error" : "ayuda", id: "estado-localizacion-sharepoint" },
        e.error || "Cargando la imagen de SharePoint «" + nombre + "»…")];
    }
    const ficha = nodo("div", { class: "ficha-ortofoto" });
    for (const l of LO.lineasFicha(CAMPO, e.ficha)) ficha.appendChild(nodo("div", {}, l));
    ficha.appendChild(nodo("div", {}, "SharePoint: " + nombre));
    const avisos = LO.esOtraVersion(v, e.ficha)
      ? [nodo("div", { class: "aviso-ortofoto elegir", id: "aviso-version-localizacion" }, LO.avisoOtraVersion(e.ficha.nombre))] : [];
    return [ficha, ...avisos];
  }

  async function cargar() {
    if (vista.ocupado) return;
    vista.ocupado = true;
    pintar();
    try {
      const anterior = valorPlano();
      const r = await cliente.elegirLocalizacion(anterior && !LO.esSp(anterior) ? anterior.archivo : null);
      if (r.elegida) {
        vista.ficha = r.localizacion;
        vista.error = null;
        await bajarImagen();
        // Si el plano ya tenía otra (no coincide), no se cambia: pintar() lo avisa.
        if (!anterior || LO.esSp(anterior) || LO.diferencias(anterior, vista.ficha).length === 0) {
          UI().cambiarRotulo(CAMPO.nombre, LO.valorParaPlano(vista.ficha));
        }
      }
    } catch (err) {
      vista.error = err.message;
    } finally {
      vista.ocupado = false;
      pintar();
      if (UI()) UI().refrescar();
    }
  }

  window.EditorPanelLocalizacion = { imagen, repintar: pintar, alCambiarRotulo: pintar, usarSharePoint, olvidarSharePoint };

  async function inicio() {
    if (cliente) {
      try {
        const r = await cliente.localizacion();
        vista.ficha = r.localizacion;
        await bajarImagen();
      } catch (err) {
        vista.error = err.message;
      }
    }
    pintar();
    if (UI()) UI().refrescar();
  }
  inicio();
})();
