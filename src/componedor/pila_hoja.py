"""La pila de una hoja: en qué orden se dibujan sus detalles y sus tablas (plano.json versión 14).

Cada hoja de un proyecto versión 14 puede traer su pila, de ABAJO hacia ARRIBA (el último queda encima):

    "orden": [{"tipo": "tabla", "id": "003_PRES03"}, {"tipo": "detalle", "id": "PLANTA"}]

- `tipo`: "detalle" (un detalle de la hoja; también una zona o un bloque sin exportar, por su nombre) o "tabla".
  Va con el `id` porque un detalle y una tabla pueden llamarse igual.
- Nombra TODOS los detalles y tablas de la hoja, una vez cada uno.
- Sin "orden", como en las versiones anteriores: los detalles en su orden y las tablas encima.

El editor escribe la 14 solo si en alguna hoja una tabla queda debajo de un detalle (editor_pila.js, misma regla).
La ortofoto y la cuadrícula van siempre debajo de la pila; las rosas, los títulos y los textos, encima.
"""

DETALLE = "detalle"
TABLA = "tabla"
TIPOS = (DETALLE, TABLA)


def leer_orden(valor, detalles: list[str], tablas: list[str], problemas: list[str]) -> tuple[tuple[str, str], ...]:
    """((tipo, id), …) de abajo hacia arriba. `detalles` y `tablas`: los ids de la hoja (con sus bloques y zonas
    sin exportar). Lo que no vale va a `problemas` y devuelve ()."""
    if not isinstance(valor, list):
        problemas.append("orden: se esperaba la lista de detalles y tablas, de abajo hacia arriba")
        return ()
    ids = {DETALLE: set(detalles), TABLA: set(tablas)}
    malos, orden = [], []
    for i, e in enumerate(valor):
        if not (isinstance(e, dict) and set(e) == {"tipo", "id"} and e["tipo"] in TIPOS and isinstance(e["id"], str)):
            malos.append(f"orden[{i}]: se esperaba {{\"tipo\": \"detalle\" o \"tabla\", \"id\"}}")
            continue
        clave = (e["tipo"], e["id"])
        if e["id"] not in ids[e["tipo"]]:
            malos.append(f"orden[{i}]: la hoja no tiene {_nombre(clave)}")
        elif clave in orden:
            malos.append(f"orden[{i}]: {_nombre(clave)} va dos veces en la pila")
        else:
            orden.append(clave)
    if not malos:
        todos = [(DETALLE, x) for x in detalles] + [(TABLA, x) for x in tablas]
        malos = [f"orden: falta {_nombre(c)} (la pila nombra todos los detalles y tablas de la hoja)"
                 for c in todos if c not in orden]
    problemas += malos
    return () if malos else tuple(orden)


def _nombre(clave: tuple[str, str]) -> str:
    return f"{clave[0]} '{clave[1]}'"


def apilar(orden, detalles: list[str], tablas: list[str]) -> list[tuple[str, int]]:
    """[(tipo, posición en su lista)] de abajo hacia arriba, para dibujar. Sin `orden`: los detalles y luego las
    tablas. Lo que `orden` nombra y no está se ignora; lo que está y no nombra va encima."""
    elementos = [(DETALLE, i, x) for i, x in enumerate(detalles)] + [(TABLA, i, x) for i, x in enumerate(tablas)]
    lugar = {clave: n for n, clave in enumerate(orden)}
    elementos.sort(key=lambda e: lugar.get((e[0], e[2]), len(lugar)))  # estable: los demás, como venían
    return [(tipo, i) for tipo, i, _ in elementos]
