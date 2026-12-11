/*
 * Editor de planos — las personas de firmas/ en pantalla (Fase 14). La lista y las matrículas las da
 * el servidor local en el momento: nada de eso va en editor.html. Sin servidor no hay lista.
 *
 * window.EditorPanelPersonas (lo usa editor_panel_rotulo.js):
 *   lista()                  → [{nombre, firma (¿tiene imagen?)}], o null si no hay lista.
 *   avisos()                 → textos (sin servidor, carpeta sin configurar, carpetas omitidas).
 *   recargar()               → promesa: la vuelve a pedir (lo hace al abrir el desplegable).
 *   matricula(nombre)        → promesa {matricula, problema} de firmas/<nombre>/matricula.txt.
 *   desplegar(entrada, caja, {escribio, elegir, terminar}) → el desplegable de un cuadro «Nombre».
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const E = window.EditorPersonas;
  const conexion = S.detectar(window.location);
  const cliente = conexion ? S.crearCliente(conexion, window.fetch.bind(window)) : null;
  let personas = null;
  let avisos = conexion ? [] : ["Para elegir personas de firmas\\, abra el editor con «Abrir editor.bat»."];

  async function recargar() {
    if (!cliente) return false;
    const antes = JSON.stringify([personas, avisos]);
    try {
      const r = await cliente.personas();
      personas = r.personas;
      avisos = r.avisos;
    } catch (err) {
      personas = null;
      avisos = ["No se pudo leer la lista de firmas\\: " + err.message];
    }
    return JSON.stringify([personas, avisos]) !== antes;
  }

  const matricula = (nombre) => cliente.matriculaDe(nombre);

  /**
   * La lista debajo de un cuadro «Nombre»: se abre al hacer clic o entrar, se filtra al escribir.
   * elegir(persona): clic o Enter en una; terminar(): salió del cuadro (o Enter, o Ctrl+S).
   */
  function desplegar(entrada, caja, alUsar) {
    const ul = document.createElement("ul");
    ul.className = "lista-personas";
    ul.setAttribute("role", "listbox");
    ul.hidden = true;
    caja.appendChild(ul);
    entrada.setAttribute("autocomplete", "off");
    let visibles = [];
    let marcada = -1;
    let filtro = ""; // al abrir se ven todas; se filtra cuando se escribe

    function pintar() {
      visibles = E.filtrar(personas, filtro);
      ul.replaceChildren(...visibles.map((p, i) => {
        const li = document.createElement("li");
        li.setAttribute("role", "option");
        li.textContent = p.nombre; // nunca HTML
        li.className = i === marcada ? "marcada" : "";
        // Sin soltar el cuadro: si no, «blur» llegaría antes que el clic.
        li.addEventListener("click", () => escoger(p));
        return li;
      }));
      ul.hidden = !visibles.length || document.activeElement !== entrada;
    }
    function cerrar() {
      ul.hidden = true;
      marcada = -1;
    }
    function escoger(p) {
      cerrar();
      alUsar.elegir(p);
    }
    function abrir() {
      if (!ul.hidden || entrada.disabled) return;
      filtro = "";
      marcada = -1;
      pintar();
      ul.scrollIntoView({ block: "nearest" });
      recargar().then((cambio) => {
        if (cambio && document.activeElement === entrada) pintar();
      });
    }
    ul.addEventListener("mousedown", (ev) => ev.preventDefault());
    // El cuadro está dentro de un <label>: el clic en la lista no debe volver a abrirla.
    ul.addEventListener("click", (ev) => ev.preventDefault());
    entrada.addEventListener("focus", abrir);
    entrada.addEventListener("click", abrir);
    entrada.addEventListener("input", () => {
      filtro = entrada.value;
      marcada = -1;
      alUsar.escribio();
      pintar();
    });
    entrada.addEventListener("blur", () => {
      cerrar();
      alUsar.terminar();
    });
    entrada.addEventListener("keydown", (ev) => {
      if (ev.ctrlKey) {
        if (ev.key.toLowerCase() === "s") alUsar.terminar(); // antes de que el editor guarde
      } else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (ul.hidden) abrir();
        if (!visibles.length) return;
        const paso = ev.key === "ArrowDown" ? 1 : -1;
        marcada = marcada < 0 && paso < 0 ? visibles.length - 1 : (marcada + paso + visibles.length) % visibles.length;
        pintar();
        ul.children[marcada].scrollIntoView({ block: "nearest" });
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (!ul.hidden && marcada >= 0) escoger(visibles[marcada]);
        else {
          cerrar();
          alUsar.terminar();
        }
      } else if (ev.key === "Escape" && !ul.hidden) {
        ev.stopPropagation();
        cerrar();
      }
    });
  }

  window.EditorPanelPersonas = { lista: () => personas, avisos: () => avisos, recargar, matricula, desplegar };
  recargar().then(() => {
    if (window.EditorUI) window.EditorUI.repintarRotulo();
  });
})();
