/*
 * Editor de planos — el nombre y la matrícula de las firmas (Fase 14). Lógica pura: navegador
 * (window.EditorPersonas) y Node (module.exports).
 *
 * Las personas son las carpetas de firmas/ ([{nombre, firma}], las da el servidor; nunca van en
 * editor.html). El plano guarda nombre y matrícula como texto. El nombre puede traer un segundo
 * renglón (REVISÓ: texto libre, p. ej. un cargo): la persona se reconoce por el primero.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorPersonas = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** Sin caracteres invisibles ni espacios de más. */
  const limpiar = (t) => String(t === undefined || t === null ? "" : t).normalize("NFC").replace(/\p{Cf}/gu, "")
    .replace(/\s+/gu, " ").trim();
  /** Para comparar nombres: sin mayúsculas ni tildes. */
  const normalizar = (t) => limpiar(t).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

  /** {nombre, resto}: el primer renglón del valor (texto o lista) y los demás. */
  function partir(valor) {
    const renglones = Array.isArray(valor) ? valor.map(String)
      : String(valor === undefined || valor === null ? "" : valor).split("\n");
    return { nombre: renglones[0] || "", resto: renglones.slice(1).join("\n") };
  }

  /** El valor para guardar (lista si antes era lista); undefined si queda vacío. */
  function unir(nombre, resto, anterior) {
    if (!String(nombre).trim() && !String(resto).trim()) return undefined;
    const texto = String(resto).trim() ? nombre + "\n" + resto : nombre;
    return Array.isArray(anterior) ? texto.split("\n") : texto;
  }

  function buscar(lista, nombre) {
    const n = normalizar(nombre);
    return (n && (lista || []).find((p) => normalizar(p.nombre) === n)) || null;
  }

  /** Las personas cuyo nombre contiene todas las palabras escritas. */
  function filtrar(lista, texto) {
    const palabras = normalizar(texto).split(" ").filter(Boolean);
    return (lista || []).filter((p) => palabras.every((x) => normalizar(p.nombre).includes(x)));
  }

  /**
   * El nombre de una fila cambió y todavía no se sabe si hay matricula.txt. antes: {nombre, resto};
   * ahora: {nombre, resto, matricula}; aMano: la matrícula la escribió el usuario en esta sesión.
   * Devuelve {resto, matricula, quitada}. Si cambió la persona, la matrícula de la anterior se
   * vacía (`quitada`), menos si se escribió a mano o la fila no tenía nombre; y se borra el segundo
   * renglón (cargo) de la anterior.
   */
  function alCambiarNombre(antes, ahora, aMano) {
    const r = { resto: ahora.resto, matricula: ahora.matricula, quitada: "" };
    if (!limpiar(antes.nombre) || normalizar(antes.nombre) === normalizar(ahora.nombre)) return r;
    if (ahora.resto === antes.resto) r.resto = "";
    if (!aMano && limpiar(ahora.matricula)) {
      r.quitada = limpiar(ahora.matricula);
      r.matricula = "";
    }
    return r;
  }

  /**
   * ¿Se pone la matrícula leída del archivo? Siempre, menos si es la misma persona y el usuario la
   * escribió a mano: se respeta.
   */
  function ponerLeida(antes, nombre, matricula, aMano) {
    return !(aMano && limpiar(matricula) && normalizar(antes.nombre) === normalizar(nombre));
  }

  return { limpiar, normalizar, partir, unir, buscar, filtrar, alCambiarNombre, ponerLeida };
});
