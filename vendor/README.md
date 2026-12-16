# vendor/ — el Exportador Vectorial que usa el Componedor

Aquí va el **wheel** del Exportador Vectorial (un archivo `.whl`). No va a git: lleva la tabla de
impresión de ERCO (`CTB_ERCO_V2.ctb`) y se genera o se recibe aparte (el ZIP de cada versión lo trae).
En git va solo este README.

Nombres (los tres son el mismo programa):

| Qué | Nombre |
|---|---|
| Paquete de Python (pip, `pyproject.toml`) | `cde-exportador-vectorial` |
| Módulo y comando | `cde_exporter` / `cde-exporter` |
| Repositorio en GitHub | `IngenieriaERCO/CDE_extractor` (carpeta local «Exportador Vectorial») |

La versión que necesita el Componedor está fijada en `pyproject.toml`
(`"cde-exportador-vectorial==X.Y.Z"`). `revisar-instalacion` (lo corre «Abrir editor.bat») dice cuál
está instalada y si coincide.

## Instalar (en el .venv del Componedor)

Desde la carpeta del Componedor, en PowerShell:

```
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\vendor\cde_exportador_vectorial-X.Y.Z-py3-none-any.whl
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

El primer paso instala el wheel SOLO desde esta carpeta (`--no-index`: no se busca en internet un
paquete con ese nombre). El segundo instala el Componedor y lo que el Exportador necesita (ezdxf,
Pillow, fonttools, pydantic-settings), que sí se bajan de PyPI, en las versiones fijadas.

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

Sale `vendor\cde_exportador_vectorial-<versión>-py3-none-any.whl`. Si cambia la versión, cambie
también el número en `pyproject.toml` y vuelva a instalar (los dos pasos de arriba).
