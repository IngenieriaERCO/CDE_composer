# Desarrollo: copia con Git

Para quien cambia el código del Componedor. Para solo usarlo, instale el ZIP: [instalar_zip.md](instalar_zip.md).

Esta guía no va en el ZIP. Las órdenes son de PowerShell.

## 1. Lo que hace falta

| Programa | Para qué | Comprobar |
|---|---|---|
| Python 3.12 de 64 bits | todo | `py -3.12 --version` |
| Git, con acceso a los dos repositorios de `IngenieriaERCO` | bajar el código y el Exportador | `git --version` |
| Node.js LTS (opcional) | las pruebas del editor en JavaScript; sin él se omiten | `node --version` |

## 2. Clonar e instalar

En una carpeta que no esté en OneDrive:

```powershell
git clone https://github.com/IngenieriaERCO/CDE_composer.git
cd CDE_composer
git checkout dev
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Se trabaja siempre en `dev`; nunca se hace `git push` a `main`.

## 3. El Exportador Vectorial

**No se instala aparte.** La última orden lo baja de GitHub en el commit fijado en `pyproject.toml` y lo deja en el
mismo `.venv`. El Componedor lo lanza con su mismo Python, y la CTB oficial viene dentro de ese paquete.

- **Después de un `git pull` que cambie su versión**, corra otra vez `pip install -e ".[dev]"`: `git pull` no instala
  nada. `revisar-instalacion` avisa si la versión no es la fijada.
- **Cambiar la versión fijada o hacer el wheel**: [vendor/README.md](../vendor/README.md).
- **Usar otro Exportador**, por ejemplo una copia de `CDE_Extractor` en desarrollo: instálelo en el `.venv` de su
  carpeta, con la misma última orden del punto 2, y ponga su comando en `componedor.local.json`, al lado de
  `componedor.json`. Ese archivo es de su equipo y no va a git:

  ```json
  {"exportador": {"comando": "C:/ERCO/CDE_Extractor/.venv/Scripts/cde-exporter.exe"}}
  ```

## 4. Archivos que no están en git

Firmas, notas, símbolos, planos y datos son de ERCO o personales. Cada carpeta trae un `README.md` que dice qué va
ahí. Antes de cada commit, revise con `git status` que no entre nada de ellas.

## 5. Comprobar

```powershell
.\.venv\Scripts\python.exe -m componedor.cli revisar-instalacion --config componedor.json
.\.venv\Scripts\python.exe -m pytest -q
```

La suite completa tarda varios minutos. Unas pocas pruebas salen como «skipped»: piden Node o archivos reales que no
están en git. Para abrir el editor, doble clic en `Abrir editor.bat`.

## 6. Armar el ZIP de una versión

La versión está solo en `version` de `pyproject.toml`. Con todo en commit y en un equipo con internet:

```powershell
.\.venv\Scripts\python.exe tools\armar_zip.py
```

Deja el ZIP en `dist\`, que no va a git, y falla si encuentra datos, nombres de personas o secretos. La guía de
usuario ([instalar_zip.md](instalar_zip.md)) va dentro del ZIP como `LEAME.md`. Un documento nuevo de `docs\` no entra
hasta agregarlo a `DOCS_PERMITIDOS`.
