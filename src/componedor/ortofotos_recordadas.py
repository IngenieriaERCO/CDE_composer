"""Las ortofotos que el usuario ya eligió en el cuadro nativo, para no pedirlas otra vez al reabrir
el editor (Fase 13c).

Una lista local de rutas, `<carpeta de trabajo>/ortofotos.json` (fuera de git), la última elegida
primero. Solo la escribe el servidor, con lo que devolvió el cuadro: el editor no puede agregar
rutas. Si el archivo falta o está dañado, la lista está vacía (se vuelve a elegir la foto).
"""

import json
import os
import threading
from pathlib import Path

ARCHIVO_RECORDADAS = "ortofotos.json"
MAX_RECORDADAS = 50


class OrtofotosRecordadas:
    def __init__(self, archivo: Path | str):
        self.archivo = Path(archivo)
        self._candado = threading.Lock()

    def rutas(self) -> list[Path]:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        lista = datos.get("ortofotos") if isinstance(datos, dict) else None
        if not isinstance(lista, list):
            return []
        return [Path(r) for r in lista if isinstance(r, str) and Path(r).is_absolute()]

    def agregar(self, ruta: Path) -> None:
        """La pone de primera. Si no se puede escribir, no pasa nada: se pedirá otra vez."""
        with self._candado:
            ruta = Path(ruta).resolve()
            lista = [ruta, *(r for r in self.rutas() if r != ruta)][:MAX_RECORDADAS]
            temporal = self.archivo.with_suffix(".tmp")
            try:
                self.archivo.parent.mkdir(parents=True, exist_ok=True)
                temporal.write_text(json.dumps({"ortofotos": [str(r) for r in lista]},
                                               ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(temporal, self.archivo)
            except OSError:
                pass
