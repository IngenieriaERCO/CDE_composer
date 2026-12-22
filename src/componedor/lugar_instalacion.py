"""Antes de instalar (`Instalar.bat`, F6): ¿sirve esta carpeta para el Componedor? Solo lee.

- No debe estar sincronizada con OneDrive (ni con una biblioteca de SharePoint «Sincronizada»): el `.venv` tiene
  miles de archivos que OneDrive subiría, y mientras los sube puede bloquearlos.
- La ruta no debe ser tan larga que, con el archivo más hondo del `.venv`, pase de los 260 caracteres que acepta
  Windows (`MAX_PATH`): pip fallaría a mitad de la instalación.

Se corre con el Python de base, antes de crear el `.venv` (solo usa la biblioteca estándar):
`python -m componedor.lugar_instalacion <carpeta>`. Código 0: sirve. Código 1: no sirve, y dice por qué.
"""

import sys
from pathlib import Path

from componedor import carpeta_sincronizada

MAX_RUTA = 259  # MAX_PATH (260) menos el carácter final
# Largo (con la barra) del archivo más hondo dentro del .venv instalado: 108 caracteres, medido el 2026-12-21 en una
# instalación desde el ZIP 0.0.1; más 22 de margen para versiones nuevas de las librerías.
MAS_HONDO = 130


def largo_maximo() -> int:
    """El largo máximo de la ruta de la carpeta del Componedor."""
    return MAX_RUTA - MAS_HONDO


def problemas(carpeta: Path | str) -> list[str]:
    """Por qué esta carpeta no sirve para instalar el Componedor (lista vacía: sirve)."""
    carpeta = Path(carpeta).resolve()
    motivos = []
    if carpeta_sincronizada.sincronizada(carpeta):
        motivos.append("La carpeta está sincronizada con OneDrive o con SharePoint. El Componedor instala miles de "
                       "archivos que OneDrive intentaría subir y podría bloquear. Descomprima el ZIP en una carpeta "
                       "que no se sincronice, por ejemplo C:\\Users\\<su usuario>\\Componedor, y corra allí "
                       "Instalar.bat.")
    largo = len(str(carpeta))
    if largo > largo_maximo():
        motivos.append(f"La ruta de la carpeta es muy larga ({largo} caracteres; el máximo es {largo_maximo()}): "
                       f"Windows no acepta rutas de más de 260 caracteres y la instalación fallaría. Use una "
                       f"carpeta más corta, por ejemplo C:\\Users\\<su usuario>\\Componedor.")
    return motivos


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Uso: python -m componedor.lugar_instalacion <carpeta>", file=sys.stderr)
        return 2
    motivos = problemas(argv[0])
    for m in motivos:
        print(f"NO SE PUEDE INSTALAR AQUÍ: {m}")
    return 1 if motivos else 0


if __name__ == "__main__":
    sys.exit(main())
