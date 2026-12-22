# vendor/ — el Exportador Vectorial que usa el Componedor

Aquí se puede dejar a mano el **wheel** del Exportador Vectorial (un archivo `.whl`). El ZIP de cada versión ya no lo
toma de aquí: lo hace `tools\armar_zip.py`. **En una copia de Git no hace falta**: `pip install -e ".[dev]"` lo baja de GitHub. El wheel
no va a git: se genera o se recibe aparte. En git va solo este README.

Nombres (los tres son el mismo programa):

| Qué | Nombre |
|---|---|
| Paquete de Python (pip, `pyproject.toml`) | `cde-exportador-vectorial` |
| Módulo y comando | `cde_exporter` / `cde-exporter` |
| Repositorio en GitHub | `IngenieriaERCO/CDE_extractor` (carpeta local «Exportador Vectorial») |

La versión está fijada en `pyproject.toml`, en dos líneas que van siempre juntas:

- extra `dev`: la dirección de GitHub con el **commit completo** (el de la etiqueta, hoy `v0.2.0`);
- extra `zip`: `"cde-exportador-vectorial==X.Y.Z"`, la versión que se pide. `revisar-instalacion` (lo corre
  «Abrir editor.bat») dice cuál está instalada y si coincide.

## Instalar (en el .venv del Componedor)

Desde la carpeta del Componedor, en PowerShell.

**Con Git (desarrollo)**, una orden:

```
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

**Desde el ZIP (sin Git)**: `Instalar.bat` lo instala, con todo lo demás, desde la carpeta `wheels\` del ZIP y sin
internet. Ese ZIP lo arma `tools\armar_zip.py`, que hace el wheel del Exportador del commit fijado en el extra `dev`
(como en «Generar el wheel», abajo) y baja los de las demás librerías; vea [docs/instalar_zip.md](../docs/instalar_zip.md).

El Componedor lanza el Exportador con su mismo Python: `python -P -m cde_exporter.cli worker …`
(`-P`, Python 3.11 o más: la carpeta de trabajo no entra al buscador de módulos). No hace falta
`cde-exporter` en el PATH. Para usar otro Exportador (p. ej. una copia en desarrollo), ponga su
comando en `componedor.local.json`: `{"exportador": {"comando": "C:/.../cde-exporter.exe"}}`.

## Generar el wheel (sin publicarlo en internet)

Del commit (o etiqueta, p. ej. `v0.2.0`) del Exportador que se quiere, sin escribir en su carpeta:

```
git -C "<carpeta del Exportador>" archive --format=tar <etiqueta o commit> -o exportador.tar
mkdir fuente; tar -xf exportador.tar -C fuente
.\.venv\Scripts\python.exe -m pip wheel .\fuente --no-deps -w .\vendor
```

Sale `vendor\cde_exportador_vectorial-<versión>-py3-none-any.whl`.

## Cambiar de versión

1. En el Exportador: subir su número de versión y poner la etiqueta. Un cambio sin número nuevo no sirve: pip
   y `revisar-instalacion` comparan el número y no lo notarían.
2. El commit de la etiqueta: `git -C "<carpeta del Exportador>" rev-list -n 1 vX.Y.Z`.
3. En `pyproject.toml`, las dos líneas: el commit en `dev` y el número en `zip`.
4. Instalar otra vez. Los detalles ya exportados se siguen usando: no se vuelven a exportar solos.
