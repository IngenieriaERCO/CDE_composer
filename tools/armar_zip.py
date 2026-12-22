"""Arma el ZIP del Componedor para instalar sin Git, sin internet y sin administrador (F6).

Uso, en la carpeta del Componedor, en un equipo CON internet (pip y python.org):

    .venv\\Scripts\\python.exe tools\\armar_zip.py

Deja `dist/Componedor_<versión>.zip` y `dist/Componedor_<versión>.contenido.txt` (la lista de archivos). `dist/` no va
a git y este script reemplaza lo que él mismo dejó allí; `dist/cache/` guarda el instalador de Python ya verificado.

Qué lleva el ZIP (una carpeta `Componedor_<versión>/`):
- los archivos del repositorio que están en git o por agregar (`git ls-files`; lo ignorado nunca entra), salvo las
  pruebas, las herramientas, `vendor/` y los de desarrollo (`CLAUDE.md`, `.gitignore`, `.gitattributes`); de
  `docs/`, solo los de `DOCS_PERMITIDOS` (el estado y el historial del proyecto no van);
- `LEAME.md`: la guía de instalación (`docs/instalar_zip.md`);
- `instalador/python-3.12.10-amd64.exe`: el instalador oficial de python.org (SHA-256 comprobado);
- `wheels/`: el Exportador (wheel hecho del commit fijado en el extra `dev` de pyproject.toml) y todas las
  librerías para Windows de 64 bits y Python 3.12, con las versiones del `.venv` que corre este script, más
  `requisitos.txt`, lo que instala `Instalar.bat`.

La versión es la de `pyproject.toml` (un solo lugar). Al final se revisa el ZIP ya escrito y, si hay algo que no debe
ir (datos, DXF, el usuario de Windows, un nombre de `firmas/`, un secreto…), FALLA y no queda ZIP.
Si una descarga falla (sin red, Netskope), se detiene y lo dice: nunca se apaga la verificación de certificados.
"""

import hashlib
import io
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

RAIZ = Path(__file__).resolve().parents[1]
DIST = RAIZ / "dist"

PYTHON_NOMBRE = "python-3.12.10-amd64.exe"
PYTHON_URL = "https://www.python.org/ftp/python/3.12.10/" + PYTHON_NOMBRE
# Comprobado el 2026-12-21: tamaño y MD5 iguales a los de la API de python.org, y firma Authenticode válida de la
# Python Software Foundation. La 3.12.10 es la última 3.12 con instalador para Windows.
PYTHON_SHA256 = "67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb"
PYTHON_BYTES = 26_964_224

# Lo del repositorio que NO va en el ZIP.
FUERA_CARPETAS = ("tests/", "tools/", "vendor/")
FUERA_ARCHIVOS = ("CLAUDE.md", ".gitignore", ".gitattributes", "docs/instalar_zip.md")
LEAME = ("docs/instalar_zip.md", "LEAME.md")
# De docs/ entran SOLO estos (lo que sirve a quien instala y usa el Componedor). Un documento nuevo no entra al ZIP
# hasta que se agregue aquí, después de revisar que esté limpio (datos sintéticos, sin nombres reales).
DOCS_PERMITIDOS = frozenset({
    "docs/contrato_paquete.md", "docs/editor.md", "docs/formato_editor_datos.md", "docs/formato_plano.md",
    "docs/formato_proyecto.md", "docs/instalacion_y_uso.md", "docs/instalar_paso_a_paso.md",
    "docs/servidor_editor.md",
})
# Carpetas de datos: viajan vacías, solo con su README.md.
SOLO_README = ("planos/", "firmas/", "notas/", "data/", "resultados/", "editor/", "simbolos/", "_para_borrar/")
PROHIBIDAS_EN_RUTA = {".git", ".venv", "tests", "__pycache__"}
EXTENSIONES_PROHIBIDAS = {".dxf", ".dwg", ".bak", ".dwl", ".dwl2"}
TEXTO = {".py", ".js", ".css", ".html", ".md", ".json", ".toml", ".txt", ".bat", ".cfg", ".ini", ".yaml", ".yml"}
CLAVES_SHAREPOINT = {"cliente_id", "tenant_id", "permisos"}
SECRETOS = [
    (re.compile(r"(?i)client[_-]?secret\s*[\"']?\s*[:=]"), "un client_secret"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "una clave privada"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\."), "un token (JWT)"),
    (re.compile(r"\bghp_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{20,}"), "un token de GitHub"),
    (re.compile(r"(?i)\b(password|contraseña|secret|secreto)\s*[\"']?\s*[:=]\s*[\"'][^\"']{4,}[\"']"),
     "una contraseña o secreto"),
    (re.compile(r"(?i)\b(access|refresh)_token\s*[\"']?\s*[:=]\s*[\"'][A-Za-z0-9._~+/-]{20,}"), "un token"),
    (re.compile(r"AccountKey=|[?&]sig=[A-Za-z0-9%]{20,}"), "una clave de almacenamiento"),
    (re.compile(r"[?&]share=[A-Za-z0-9_-]{8,}"), "un enlace de SharePoint con «share»"),
]
_USUARIOS_GENERICOS = re.compile(r"(?i)^(<[^>]*>|%[^%]+%|\{[^}]*\}|\$\w+|usuario|su usuario|nombre|x|public|default)$")


class FalloArmado(Exception):
    """El ZIP no se pudo armar o no pasó la revisión: el mensaje dice por qué."""


# --- lo que se lee del repositorio -----------------------------------------------------------------

def leer_proyecto(pyproject: Path = RAIZ / "pyproject.toml") -> dict:
    """{version, dependencias, exportador (requisito «==»), exportador_git (requisito «@ git+…»)}."""
    proyecto = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    extras = proyecto.get("optional-dependencies", {})
    nombre = "cde-exportador-vectorial"
    (fijado,) = [r for r in extras.get("zip", []) if r.replace(" ", "").startswith(nombre + "==")]
    (de_git,) = [r for r in extras.get("dev", []) if r.startswith(nombre) and "git+" in r]
    return {"version": proyecto["version"], "dependencias": list(proyecto["dependencies"]),
            "exportador": fijado.replace(" ", ""), "exportador_git": de_git}


def incluir(ruta: str) -> bool:
    """¿Va este archivo del repositorio (ruta con «/», relativa a la raíz) en el ZIP?"""
    if ruta.startswith(FUERA_CARPETAS) or ruta in FUERA_ARCHIVOS:
        return False
    if ruta.startswith("docs/") and ruta not in DOCS_PERMITIDOS:
        return False
    return not any(p in PROHIBIDAS_EN_RUTA or p.endswith(".egg-info") for p in ruta.split("/"))


def archivos_del_arbol(raiz: Path = RAIZ) -> list[str]:
    """Los archivos de la carpeta que están en git o por agregar (nunca los ignorados), que van en el ZIP."""
    r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                       capture_output=True, check=True)
    rutas = sorted({x for x in r.stdout.decode("utf-8").split("\0") if x})
    return [x for x in rutas if (raiz / x).is_file() and incluir(x)]


def hay_cambios_sin_commit(raiz: Path = RAIZ) -> bool:
    r = subprocess.run(["git", "-C", str(raiz), "status", "--porcelain"], capture_output=True, check=True)
    return bool(r.stdout.strip())


# --- los wheels --------------------------------------------------------------------------------------

def nombre_y_version(wheel: str) -> tuple[str, str]:
    """(distribución normalizada, versión) del nombre de un wheel: `Foo_Bar-1.2-…whl` → (`foo-bar`, `1.2`)."""
    partes = wheel.split("-")
    if not wheel.endswith(".whl") or len(partes) < 5:
        raise ValueError(f"No es el nombre de un wheel: {wheel}")
    return re.sub(r"[-_.]+", "-", partes[0]).lower(), partes[1]


def requisitos_txt(wheels: list[str]) -> str:
    """`requisitos.txt` de `wheels/`: uno «nombre==versión» por wheel, en orden."""
    pares = sorted(nombre_y_version(w) for w in wheels)
    repetidos = sorted({n for n, _ in pares if [x for x, _ in pares].count(n) > 1})
    if repetidos:
        raise FalloArmado(f"Hay dos versiones de {', '.join(repetidos)} en wheels/.")
    cabecera = ("# Lo que instala Instalar.bat, SOLO desde esta carpeta (pip install --no-index). Lo escribe\n"
                "# tools/armar_zip.py: no lo cambie a mano.\n")
    return cabecera + "".join(f"{n}=={v}\n" for n, v in pares)


def _pip(argumentos: list[str], que: str) -> None:
    r = subprocess.run([sys.executable, "-m", "pip", *argumentos, "--disable-pip-version-check", "--no-input"],
                       check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise FalloArmado(f"{que}: pip terminó con error (¿sin red o bloqueado por Netskope? No se apagó la "
                          f"verificación de certificados).\n{(r.stdout + r.stderr)[-2500:]}")


def armar_wheels(destino: Path, proyecto: dict) -> list[str]:
    """Hace el wheel del Exportador y baja los de las demás librerías (Windows 64 bits, Python 3.12) a `destino`."""
    destino.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        _pip(["wheel", "--no-deps", "-w", str(t / "exportador"), proyecto["exportador_git"]],
             "El wheel del Exportador")
        hechos = [w.name for w in (t / "exportador").glob("*.whl")]
        esperado = proyecto["exportador"].split("==")[1]
        if len(hechos) != 1 or nombre_y_version(hechos[0])[1] != esperado:
            raise FalloArmado(f"El wheel del Exportador no es la versión {esperado}: {hechos}")
        r = subprocess.run([sys.executable, "-m", "pip", "list", "--format=freeze", "--exclude-editable",
                            "--disable-pip-version-check"], capture_output=True, text=True, check=True)
        (t / "restricciones.txt").write_text(r.stdout, encoding="utf-8")
        (t / "requisitos.txt").write_text("\n".join(proyecto["dependencias"] + [proyecto["exportador"]]) + "\n",
                                          encoding="utf-8")
        _pip(["download", "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12",
              "--implementation", "cp", "--abi", "cp312", "--abi", "abi3", "--abi", "none",
              "--find-links", str(t / "exportador"), "-d", str(destino),
              "-r", str(t / "requisitos.txt"), "-c", str(t / "restricciones.txt")],
             "Las librerías (pip download)")
    wheels = sorted(w.name for w in destino.glob("*.whl"))
    otros = sorted(x.name for x in destino.iterdir() if x.suffix != ".whl")
    if otros:
        raise FalloArmado(f"pip dejó algo que no es un wheel en wheels/: {otros}")
    (destino / "requisitos.txt").write_text(requisitos_txt(wheels), encoding="utf-8", newline="\n")
    return wheels


# --- el instalador de Python -----------------------------------------------------------------------

def _contexto_ssl() -> ssl.SSLContext:
    """Los certificados de Windows (el filtro Netskope re-firma el HTTPS): truststore, con la verificación puesta."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return ssl.create_default_context()


def comprobar_instalador(datos: bytes) -> None:
    if len(datos) != PYTHON_BYTES or hashlib.sha256(datos).hexdigest() != PYTHON_SHA256:
        raise FalloArmado(f"El instalador de Python no es el esperado (tamaño {len(datos)}, SHA-256 "
                          f"{hashlib.sha256(datos).hexdigest()}): no se usa.")


def instalador_python(cache: Path) -> Path:
    """El instalador oficial, de `cache` si ya está y es el bueno; si no, de python.org (comprobado)."""
    ruta = cache / PYTHON_NOMBRE
    if ruta.is_file():
        comprobar_instalador(ruta.read_bytes())
        return ruta
    try:
        pedido = urllib.request.Request(PYTHON_URL, headers={"User-Agent": "componedor-armar-zip"})
        with urllib.request.urlopen(pedido, context=_contexto_ssl(), timeout=120) as r:
            datos = r.read()
    except OSError as e:
        raise FalloArmado(f"No se pudo bajar el instalador de Python de python.org (¿sin red o Netskope?): {e}")
    comprobar_instalador(datos)
    cache.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)
    return ruta


# --- la revisión del ZIP ----------------------------------------------------------------------------

def datos_de_este_equipo(raiz: Path = RAIZ) -> list[tuple[str, str]]:
    """[(texto, qué es)] que no pueden aparecer en el ZIP: el usuario de Windows, la carpeta de OneDrive de la
    empresa y los nombres de las personas de `firmas/` de este equipo. Nunca se imprimen."""
    datos = []
    for usuario in {os.environ.get("USERNAME", ""), Path.home().name}:
        if len(usuario) >= 3:
            datos.append((usuario, "el usuario de Windows de este equipo"))
    for variable in ("OneDriveCommercial", "OneDrive"):
        nombre = Path(os.environ.get(variable, "")).name
        if nombre.startswith("OneDrive - "):
            datos.append((nombre, "la carpeta de OneDrive de la empresa"))
    firmas = raiz / "firmas"
    if firmas.is_dir():
        datos += [(p.name, "un nombre de persona de firmas/") for p in firmas.iterdir() if p.is_dir()
                  and len(p.name) >= 4]
    return datos


def _ruta_de_usuario(texto: str) -> bool:
    """¿Una ruta C:\\Users\\<alguien> que no es un marcador («<su usuario>», %USERNAME%…)?"""
    for m in re.finditer(r"(?i)\b[A-Z]:[\\/]{1,2}Users[\\/]{1,2}([^\\/\s\"'`<>|*?:]+|<[^>]*>)", texto):
        if not _USUARIOS_GENERICOS.match(m.group(1)):
            return True
    return False


def revisar(entradas: dict[str, bytes], prohibidos: list[tuple[str, str]], raiz_zip: str) -> list[str]:
    """Qué hay en el ZIP que no debe estar. `entradas`: {ruta en el ZIP: contenido}. Lista vacía: está bien."""
    problemas = []
    for nombre, datos in sorted(entradas.items()):
        if not nombre.startswith(raiz_zip + "/"):
            problemas.append(f"{nombre}: fuera de la carpeta {raiz_zip}/")
            continue
        ruta = nombre[len(raiz_zip) + 1:]
        p = PurePosixPath(ruta)
        if p.suffix.lower() in EXTENSIONES_PROHIBIDAS:
            problemas.append(f"{ruta}: un archivo de CAD ({p.suffix})")
        if any(parte in PROHIBIDAS_EN_RUTA for parte in p.parts):
            problemas.append(f"{ruta}: .git, .venv, tests o __pycache__ no van")
        if p.name.lower() == "componedor.local.json":
            problemas.append(f"{ruta}: los ajustes de un equipo no van")
        if ruta.startswith(SOLO_README) and p.name != "README.md":
            problemas.append(f"{ruta}: en las carpetas de datos solo va su README.md")
        if ruta.startswith("docs/") and ruta not in DOCS_PERMITIDOS:
            problemas.append(f"{ruta}: no está en la lista de documentos permitidos (DOCS_PERMITIDOS)")
        if p.suffix.lower() == ".exe" and ruta != f"instalador/{PYTHON_NOMBRE}":
            problemas.append(f"{ruta}: el único .exe es el instalador de Python")
        for texto, que in prohibidos:
            if texto.casefold() in ruta.casefold():
                problemas.append(f"{ruta}: el nombre contiene {que}")
        if p.suffix.lower() not in TEXTO:
            continue
        contenido = datos.decode("utf-8", errors="replace")
        plegado = contenido.casefold()
        for texto, que in prohibidos:
            if texto.casefold() in plegado:
                problemas.append(f"{ruta}: contiene {que}")
        if _ruta_de_usuario(contenido):
            problemas.append(f"{ruta}: contiene una ruta C:\\Users\\<alguien> de verdad")
        for patron, que in SECRETOS:
            if patron.search(contenido):
                problemas.append(f"{ruta}: parece contener {que}")
        if ruta == "componedor.json":
            problemas += _revisar_config(contenido)
    return problemas


def _revisar_config(contenido: str) -> list[str]:
    import json
    try:
        sp = json.loads(contenido).get("sharepoint", {})
    except ValueError:
        return ["componedor.json: no es un JSON válido"]
    sobran = sorted(set(sp) - CLAVES_SHAREPOINT) if isinstance(sp, dict) else ["(no es un objeto)"]
    return [f"componedor.json: «sharepoint» lleva {', '.join(sobran)}: solo van cliente_id, tenant_id y permisos"] \
        if sobran else []


# --- el armado ---------------------------------------------------------------------------------------

def escribir_zip(carpeta: Path, zip_final: Path, raiz_zip: str) -> dict[str, bytes]:
    """Escribe el ZIP (primero con otro nombre) y devuelve lo que quedó dentro, leído del ZIP mismo."""
    parcial = zip_final.with_name(zip_final.name + ".parcial")
    with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for archivo in sorted(x for x in carpeta.rglob("*") if x.is_file()):
            z.write(archivo, f"{raiz_zip}/{archivo.relative_to(carpeta).as_posix()}")
    with zipfile.ZipFile(parcial) as z:
        if z.testzip() is not None:
            raise FalloArmado("El ZIP quedó dañado.")
        entradas = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
    return entradas


def armar(raiz: Path = RAIZ, dist: Path = DIST) -> tuple[Path, dict[str, bytes]]:
    proyecto = leer_proyecto(raiz / "pyproject.toml")
    nombre = f"Componedor_{proyecto['version']}"
    carpeta, zip_final = dist / nombre, dist / f"{nombre}.zip"
    for viejo in (carpeta, zip_final, zip_final.with_name(zip_final.name + ".parcial")):  # lo dejó este script
        if viejo.is_dir():
            shutil.rmtree(viejo)
        elif viejo.exists():
            viejo.unlink()
    carpeta.mkdir(parents=True)
    for ruta in archivos_del_arbol(raiz):
        (carpeta / ruta).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raiz / ruta, carpeta / ruta)
    shutil.copyfile(raiz / LEAME[0], carpeta / LEAME[1])
    (carpeta / "instalador").mkdir()
    shutil.copyfile(instalador_python(dist / "cache"), carpeta / "instalador" / PYTHON_NOMBRE)
    armar_wheels(carpeta / "wheels", proyecto)
    entradas = escribir_zip(carpeta, zip_final, nombre)
    problemas = revisar(entradas, datos_de_este_equipo(raiz), nombre)
    parcial = zip_final.with_name(zip_final.name + ".parcial")
    if problemas:
        parcial.unlink()
        raise FalloArmado("El ZIP NO pasó la revisión (no quedó ningún ZIP):\n  " + "\n  ".join(problemas))
    parcial.replace(zip_final)
    shutil.rmtree(carpeta)
    return zip_final, entradas


def main() -> int:
    if hay_cambios_sin_commit():
        print("AVISO: hay cambios sin commit: este ZIP es solo de PRUEBA (lleva la carpeta tal como está).")
    try:
        zip_final, entradas = armar()
    except (FalloArmado, subprocess.CalledProcessError) as e:
        print(f"FALLA: {e}", file=sys.stderr)
        return 1
    lista = zip_final.with_name(zip_final.stem + ".contenido.txt")
    with io.StringIO() as s:
        for nombre, datos in sorted(entradas.items()):
            s.write(f"{len(datos):>12,}  {nombre}\n".replace(",", "."))
        lista.write_text(s.getvalue(), encoding="utf-8", newline="\n")
    print(f"Listo: {zip_final.relative_to(RAIZ)} ({zip_final.stat().st_size / 1e6:.1f} MB, {len(entradas)} archivos). "
          f"Revisado: sin datos, DXF, usuarios ni secretos. Lista: {lista.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
