"""El proceso que maneja Excel: convierte un rango de un .xlsx a PDF (lo lanza tablas_con_excel.py).

    python -P -m componedor.excel_com        (el pedido, JSON, por stdin; una línea JSON por mensaje en stdout)

Pedido: {"libro": <copia temporal .xlsx>, "hoja": "Hoja1", "rango": "A1:M34", "salida": <PDF que se escribe>}.
Mensajes: {"excel_pid": n} apenas arranca Excel, y al final {"listo": true} o {"error": <código>, "mensaje": …}.

Va en un proceso aparte para que un Excel colgado no cuelgue al Componedor. Habla con Excel por COM (comtypes), sin
PowerShell ni macros:

- Siempre un Excel NUEVO e invisible, nunca el que el usuario tiene abierto. Si Windows diera uno en uso, no se toca.
- El libro es una copia temporal, abierta solo para leer, sin actualizar vínculos y sin guardar al cerrar. Las macros
  y los eventos quedan desactivados en ese Excel (AutomationSecurity = 3).
- No se cambia ninguna opción de Excel que quede guardada para el usuario (como AskToUpdateLinks).
- El rango va al área de impresión, en una sola página (la mayor que admita la impresora), sin encabezados, títulos
  repetidos, cuadrícula ni comentarios.
"""

import json
import sys

SIN_EXCEL, NO_ABRE, SIN_IMPRESORA, OCUPADO, FALLO = "sin_excel", "no_abre", "sin_impresora", "ocupado", "fallo"
MARGEN_PT = 18.0  # para que el borde de afuera de la tabla no quede cortado por la hoja
A3, A4 = 8, 9  # XlPaperSize
_SIN_REGISTRAR = {-2147221005, -2147221164, -2147221021}  # clase COM desconocida o sin registrar: no hay Excel
_OCUPADO = {-2147418111, -2147417846}  # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER


class Fallo(Exception):
    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


def crear_excel():  # las pruebas lo cambian por uno falso
    import comtypes
    import comtypes.client

    try:
        return comtypes.client.CreateObject("Excel.Application", clsctx=comtypes.CLSCTX_LOCAL_SERVER, dynamic=True)
    except OSError as e:
        codigo = getattr(e, "winerror", None)
        if codigo in _SIN_REGISTRAR:
            raise Fallo(SIN_EXCEL, "Excel no está instalado en este equipo") from None
        raise Fallo(FALLO, f"Excel no arrancó ({_corto(e)})") from None


def pid_de(excel) -> int:
    import ctypes
    from ctypes import wintypes

    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(excel.Hwnd), ctypes.byref(pid))
    return pid.value


def _corto(e: Exception) -> str:
    """El texto de un error de COM (HRESULT, texto, detalles) sin rutas ni saltos de línea."""
    detalles = getattr(e, "details", None)
    texto = (detalles[0] if isinstance(detalles, tuple) and detalles and detalles[0] else None) \
        or getattr(e, "text", None) or getattr(e, "strerror", None) or type(e).__name__
    texto = " ".join(str(texto).split())
    return "sin más detalle" if ":\\" in texto or not texto else texto[:200]


def _clase(e: Exception, codigo: str, mensaje: str) -> Fallo:
    if getattr(e, "hresult", None) in _OCUPADO:
        return Fallo(OCUPADO, "Excel estaba ocupado")
    return Fallo(codigo, f"{mensaje} ({_corto(e)})")


def _preparar_pagina(excel, hoja, rango: str) -> None:
    p = hoja.PageSetup
    p.PrintArea = rango
    p.PrintTitleRows = p.PrintTitleColumns = ""
    for lado in ("Left", "Right", "Top", "Bottom", "Header", "Footer"):
        setattr(p, f"{lado}Margin", MARGEN_PT)
    for lado in ("Left", "Center", "Right"):
        setattr(p, f"{lado}Header", "")
        setattr(p, f"{lado}Footer", "")
    zona = hoja.Range(rango)
    p.Orientation = 2 if zona.Width > zona.Height else 1
    p.CenterHorizontally = p.CenterVertically = False
    p.PrintGridlines = p.PrintHeadings = p.BlackAndWhite = p.Draft = False
    p.PrintComments = -4142  # xlPrintNoComments
    p.Zoom = False
    p.FitToPagesWide = p.FitToPagesTall = 1
    for papel in (A3, A4):  # la impresora puede no tener el grande: queda el que se pueda
        try:
            p.PaperSize = papel
            return
        except Exception as e:  # noqa: BLE001 - COMError, sin importar comtypes aquí
            if getattr(e, "hresult", None) in _OCUPADO:
                raise


def convertir(excel, libro: str, hoja: str, rango: str, salida: str) -> None:
    """Con un Excel recién creado: abre, prepara la página y exporta. Cierra SOLO lo que abrió."""
    if excel.Visible or excel.Workbooks.Count:
        raise Fallo(OCUPADO, "Windows entregó un Excel que ya estaba en uso")
    wb = None
    try:
        excel.DisplayAlerts = False
        excel.EnableEvents = False
        excel.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        try:
            wb = excel.Workbooks.Open(libro, 0, True)  # sin actualizar vínculos, solo lectura
            ws = wb.Worksheets(hoja)
        except Exception as e:  # noqa: BLE001
            raise _clase(e, NO_ABRE, "Excel no pudo abrir el libro") from None
        try:
            _preparar_pagina(excel, ws, rango)
        except Exception as e:  # noqa: BLE001
            if not _hay_impresora(excel):
                raise Fallo(SIN_IMPRESORA, "Excel necesita una impresora instalada para convertir (basta «Microsoft "
                                           "Print to PDF»)") from None
            raise _clase(e, FALLO, "Excel no dejó preparar la página; ¿la hoja está protegida?") from None
        try:
            ws.ExportAsFixedFormat(0, salida, 0, False, False)  # PDF, calidad normal, sin las propiedades del libro
        except Exception as e:  # noqa: BLE001
            raise _clase(e, FALLO, "Excel no pudo escribir el PDF") from None
    finally:
        _cerrar(excel, wb)


def _hay_impresora(excel) -> bool:
    try:
        return bool(excel.ActivePrinter)
    except Exception:  # noqa: BLE001
        return False


def _cerrar(excel, wb) -> None:
    """Cierra el libro sin guardar y sale de Excel. Si en ese instante el usuario abrió un libro suyo y Windows lo
    mandó a este Excel, se le deja abierto y a la vista: nunca se cierra algo ajeno."""
    try:
        if wb is not None:
            wb.Close(False)
        if excel.Workbooks.Count:
            excel.DisplayAlerts = excel.EnableEvents = True
            excel.AutomationSecurity = 2  # msoAutomationSecurityByUI: lo que el usuario tenga configurado
            excel.Visible = excel.UserControl = True
            avisar({"ajeno": True})
        else:
            excel.Quit()
    except Exception:  # noqa: BLE001 - quien lo lanzó cierra ese Excel por su número de proceso
        pass


def avisar(mensaje: dict) -> None:
    print(json.dumps(mensaje), flush=True)


def main() -> int:
    pedido = json.loads(sys.stdin.buffer.read())
    try:
        excel = crear_excel()
        avisar({"excel_pid": pid_de(excel)})
        convertir(excel, pedido["libro"], pedido["hoja"], pedido["rango"], pedido["salida"])
    except Fallo as e:
        avisar({"error": e.codigo, "mensaje": str(e)})
        return 1
    except Exception as e:  # noqa: BLE001
        f = _clase(e, FALLO, "Excel falló")
        avisar({"error": f.codigo, "mensaje": str(f)})
        return 1
    avisar({"listo": True})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
