/*
 * Deshacer y rehacer en el editor (Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z): lógica sin pantalla, la misma en
 * el navegador (window.EditorDeshacer) y en las pruebas de Node.
 *
 * Cada paso es el plano entero como texto (lo mismo que se guarda en el plano.json): así entra todo
 * lo que cambia el plano (mover, escala, giro, recuadro, rótulo, tablas, hojas, borrar…) y nada de lo
 * que no es del plano (zoom, selección, paneles abiertos). El plano de la vía pesa ~20 KB: 100 pasos
 * son unos 2 MB.
 *
 * Lo que ya se escribió en disco no se deshace. Si un paquete se reemplazó (al volver a exportar, el
 * viejo pasa a _para_borrar y el nuevo queda con el mismo nombre), los pasos de antes apuntarían a un
 * paquete que ya no es el de ese plano: el historial se corta (cortar) y se dice por qué.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorDeshacer = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const LIMITE = 100; // pasos que se pueden deshacer
  const PAUSA_MS = 300; // lo que se cambia seguido (escribir, varias flechas) cuenta como un paso

  /** Un historial vacío; `limite`: pasos que guarda para deshacer (los más viejos se olvidan). */
  function crear(opciones) {
    const limite = (opciones && opciones.limite) || LIMITE;
    let actual = null;
    let atras = [];
    let adelante = [];
    let corte = null; // por qué no se puede deshacer más atrás (o null)

    return {
      /** Empieza de nuevo (al abrir un plano): `texto` es el estado de partida. */
      reiniciar(texto) {
        actual = texto;
        atras = [];
        adelante = [];
        corte = null;
      },
      /** El plano quedó como `texto`: si cambió, es un paso nuevo (y lo deshecho ya no se rehace). */
      anotar(texto) {
        if (actual === null) {
          actual = texto;
          return false;
        }
        if (texto === actual) return false;
        atras.push(actual);
        if (atras.length > limite) atras.splice(0, atras.length - limite);
        actual = texto;
        adelante = [];
        return true;
      },
      /** El texto al que se vuelve (o null si no hay): ese pasa a ser el actual. */
      deshacer() {
        if (!atras.length) return null;
        adelante.push(actual);
        actual = atras.pop();
        return actual;
      },
      rehacer() {
        if (!adelante.length) return null;
        atras.push(actual);
        actual = adelante.pop();
        return actual;
      },
      /** Después de reponer un paso: el texto que quedó de verdad (sin crear un paso). */
      fijarActual(texto) {
        actual = texto;
      },
      /** Ya no se puede deshacer lo de antes (ni rehacer): `motivo` se dice al pedirlo. */
      cortar(motivo) {
        atras = [];
        adelante = [];
        corte = motivo || null;
      },
      actual: () => actual,
      pasosAtras: () => atras.length,
      pasosAdelante: () => adelante.length,
      motivoCorte: () => corte,
    };
  }

  /** La hoja (índice) donde cambió algo entre dos textos de proyecto; null si son iguales o no se
   *  pueden leer. Si cambió el número de hojas, la primera que difiere (o la última que queda). */
  function hojaCambiada(antes, despues) {
    let a;
    let d;
    try {
      a = JSON.parse(antes).hojas;
      d = JSON.parse(despues).hojas;
    } catch (e) {
      return null;
    }
    if (!Array.isArray(a) || !Array.isArray(d)) return null;
    const n = Math.max(a.length, d.length);
    for (let i = 0; i < n; i++) {
      if (JSON.stringify(a[i]) !== JSON.stringify(d[i])) return Math.min(i, d.length - 1);
    }
    return null;
  }

  /** ¿La tecla es deshacer (-1), rehacer (+1) o ninguna (0)? Ctrl (o Cmd) + Z / Y / Shift+Z. */
  function teclaDeshacer(ev) {
    if (!(ev.ctrlKey || ev.metaKey) || ev.altKey) return 0;
    const k = String(ev.key || "").toLowerCase();
    if (k === "z") return ev.shiftKey ? 1 : -1;
    if (k === "y" && !ev.shiftKey) return 1;
    return 0;
  }

  return { LIMITE, PAUSA_MS, crear, hojaCambiada, teclaDeshacer };
});
