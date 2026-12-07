"""Copia automática en el editor (editor_autoguardado.js), con Node: si un envío falla, se avisa
en pantalla (una vez por motivo) y, cuando vuelve a funcionar, también."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
AUTOGUARDADO_JS = Path(componedor.__file__).parent / "editor" / "editor_autoguardado.js"

# Un servidor de mentira: `respuestas` dice qué pasa en cada envío (null = bien; texto = error).
GUION = """
const fs = require("fs");
const respuestas = JSON.parse(process.argv[2]);
const mensajes = [];
let texto = "{}";
const window = {
  location: {}, fetch: () => null,
  EditorServidor: {
    detectar: () => ({}),
    crearCliente: () => ({
      guardarAutoguardado: async () => {
        const r = respuestas.shift();
        if (r) throw new Error(r);
        return { autoguardado: "Obra.autoguardado.json" };
      },
      borrarAutoguardado: async () => ({}),
      autoguardados: async () => ({ autoguardados: [] }),
    }),
  },
  EditorUI: {
    archivo: () => "Obra.json", viejo: () => false, hayCambios: () => true,
    textoPlano: () => texto, mensaje: (t, tipo) => mensajes.push([tipo, t]),
  },
};
global.window = window;
global.setInterval = () => 0;
global.setTimeout = () => 0;
eval(fs.readFileSync(process.argv[1], "utf8"));
(async () => {
  const salida = [];
  for (let i = 0; i < 5; i++) {
    texto = JSON.stringify({ cambio: i });  // cada vez hay algo nuevo que copiar
    salida.push(await window.EditorPruebaAutoguardado.ahora());
  }
  console.log(JSON.stringify({ salida, mensajes, error: window.EditorPruebaAutoguardado.vista.error }));
})();
"""


def _correr(respuestas):
    r = subprocess.run([NODE, "-e", GUION, str(AUTOGUARDADO_JS), json.dumps(respuestas)],
                       check=False, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_sin_fallos_no_hay_avisos():
    r = _correr([None] * 5)
    assert r == {"salida": [True] * 5, "mensajes": [], "error": None}


def test_el_fallo_se_avisa_una_vez_y_el_arreglo_tambien():
    grande = "Envío demasiado grande: 75 KB (el límite es 64 KB)."
    r = _correr([grande, grande, "Sin conexión con el servidor.", None, None])
    assert r["salida"] == [False, False, False, True, True]
    fin = " Guarde el proyecto (Guardar) para no perder los cambios."
    assert r["mensajes"] == [
        ["error", "La copia automática NO se guardó: " + grande + fin],
        ["error", "La copia automática NO se guardó: Sin conexión con el servidor." + fin],
        ["ok", "La copia automática volvió a guardarse."],
    ]
    assert r["error"] is None
