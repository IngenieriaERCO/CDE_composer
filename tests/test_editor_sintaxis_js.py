"""Que cada <script> del editor.html ensamblado sea JavaScript válido (`node --check`).

Un error de sintaxis (p. ej. una variable declarada dos veces) apaga ese <script> entero en el
navegador y deja el editor sin botones; las pruebas que cargan los módulos sueltos no lo ven si
no cargan ese módulo."""

import re
import shutil
import subprocess

import pytest

from componedor.editor_html import MARCADORES, _recurso

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")


def _scripts_del_editor() -> list[str]:
    """El editor.html con el CSS y los JS puestos (como construir_html, sin datos) y sus <script>
    de código, en orden."""
    html = _recurso("editor.html")
    for marcador, archivo in MARCADORES.items():
        assert marcador in html, marcador
        html = html.replace(marcador, _recurso(archivo))
    bloques = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    assert len(bloques) == sum(1 for m in MARCADORES if m.startswith("/*@@JS_"))
    return bloques


def test_cada_script_del_editor_pasa_node_check(tmp_path):
    malos = []
    for i, codigo in enumerate(_scripts_del_editor()):
        archivo = tmp_path / f"script_{i:02d}.js"
        archivo.write_text(codigo, encoding="utf-8")
        r = subprocess.run([NODE, "--check", str(archivo)], capture_output=True, text=True,
                           encoding="utf-8", check=False)
        if r.returncode != 0:
            malos.append(r.stderr.strip())
    assert not malos, "\n\n".join(malos)
