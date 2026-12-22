@echo off
rem Genera el editor de planos con componedor.json y lo abre en el navegador con un servidor
rem local (solo 127.0.0.1) para «Cargar DXF». Doble clic desde el Explorador.
rem Esta ventana queda abierta mientras se usa el editor: al cerrarla se apaga el servidor.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
rem El paquete se toma de src\ (no se instala con pip); las librerías, del .venv que crea Instalar.bat.
set "PYTHONPATH=%~dp0src"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo No se encontró .venv\Scripts\python.exe: corra primero Instalar.bat ^(doble clic^).
  pause
  exit /b 1
)
rem Primero, qué le falta a este equipo (solo lee). Si falta algo, lo dice y no sigue.
"%PY%" -m componedor.cli revisar-instalacion --config componedor.json
if errorlevel 1 (
  echo.
  echo Falta algo para abrir el editor: vea la lista de arriba.
  pause
  exit /b 1
)
echo.
"%PY%" -m componedor.cli editor --config componedor.json --sobrescribir
if errorlevel 1 (
  echo.
  echo No se pudo generar el editor. Revise el mensaje de arriba.
  pause
  exit /b 1
)
"%PY%" -m componedor.cli servidor --config componedor.json
if errorlevel 1 goto :sin_servidor
endlocal
exit /b 0

:sin_servidor
echo.
echo No se pudo abrir el servidor local: se abre el editor sin servidor, sin «Cargar DXF».
start "" "editor\editor.html"
pause
endlocal
