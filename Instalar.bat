@echo off
rem Instala el Componedor de planos (ERCO) en ESTA carpeta, sin internet y sin permisos de administrador.
rem Doble clic desde el Explorador. Se puede correr otra vez: no borra nada del usuario.
rem 1. Python 3.12: el que ya tenga este usuario o, si no, el instalador oficial de la carpeta instalador\,
rem    solo para este usuario. 2. Revisa la carpeta (OneDrive, ruta larga). 3. Crea .venv\. 4. Instala las
rem    librerías desde wheels\ (sin internet). 5. Borra los .exe que pip deja en .venv\Scripts (todo se lanza
rem    con python -m). 6. Crea las carpetas de datos que falten. 7. Corre revisar-instalacion.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=%~dp0src"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_INPUT=1"
set "INSTALADOR=%~dp0instalador\python-3.12.10-amd64.exe"
set "PY312=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
echo Instalar el Componedor de planos en:
echo   %CD%
echo.

rem --- 1. Python 3.12 -------------------------------------------------------------------------------
echo [1/7] Python 3.12...
set "PY="
if exist "%PY312%" set "PY=%PY312%"
if not defined PY if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"
if defined PY goto :hay_python
if not exist "%INSTALADOR%" (
  echo No está Python 3.12 en este equipo y falta el instalador:
  echo   instalador\python-3.12.10-amd64.exe
  echo Descomprima otra vez el ZIP completo.
  goto :fallo
)
echo Se instala Python 3.12.10 solo para este usuario (sin administrador). Tarda unos minutos.
start "" /wait "%INSTALADOR%" /quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0 Include_doc=0 AssociateFiles=0 Shortcuts=0 /log "%TEMP%\componedor_instalar_python.log"
set "CODIGO=%ERRORLEVEL%"
if "%CODIGO%"=="3010" set "CODIGO=0"
if not "%CODIGO%"=="0" (
  echo.
  echo No se pudo instalar Python: el instalador terminó con el código %CODIGO%.
  if "%CODIGO%"=="1602" echo Se canceló la instalación.
  if "%CODIGO%"=="1625" echo Una política de este equipo no deja instalar programas.
  if "%CODIGO%"=="1260" echo Una política de este equipo ^(AppLocker o similar^) bloqueó el instalador.
  echo Es posible que el antivirus o una política de ERCO lo bloqueen. No se intentó de otra forma:
  echo consulte con quien mantiene el Componedor o con TI. El registro de la instalación quedó en:
  echo   %TEMP%\componedor_instalar_python.log
  goto :fallo
)
if not exist "%PY312%" (
  echo El instalador de Python terminó, pero no se encuentra:
  echo   %PY312%
  echo Revise el registro: %TEMP%\componedor_instalar_python.log
  goto :fallo
)
set "PY=%PY312%"
:hay_python
"%PY%" -c "import sys, venv, tkinter; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1
if errorlevel 1 (
  echo El Python encontrado no sirve ^(no es 3.12, o le falta venv o tkinter^):
  echo   %PY%
  goto :fallo
)
echo   %PY%

rem --- 2. ¿Sirve esta carpeta? ----------------------------------------------------------------------
echo [2/7] Revisar la carpeta...
rem Con el Python de base (todavía no hay .venv): solo la biblioteca estándar; el paquete, de src\ (PYTHONPATH).
"%PY%" -m componedor.lugar_instalacion "%CD%\."
if errorlevel 1 goto :fallo

rem --- 3. El .venv ----------------------------------------------------------------------------------
echo [3/7] Entorno .venv...
if exist ".venv\Scripts\python.exe" goto :revisar_venv
if exist ".venv" (
  echo Hay una carpeta .venv incompleta ^(sin .venv\Scripts\python.exe^). Muévala a _para_borrar\ y corra
  echo otra vez Instalar.bat.
  goto :fallo
)
"%PY%" -m venv .venv
if errorlevel 1 (
  echo No se pudo crear el entorno .venv.
  goto :fallo
)
:revisar_venv
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1
if errorlevel 1 (
  echo El entorno .venv no funciona ^(¿se quitó Python 3.12, o se copió la carpeta de otro equipo?^).
  echo Muévalo a _para_borrar\ y corra otra vez Instalar.bat.
  goto :fallo
)

rem --- 4. Librerías, sin internet -------------------------------------------------------------------
echo [4/7] Librerías desde wheels\ ^(sin internet^)...
if not exist "wheels\requisitos.txt" (
  echo Falta wheels\requisitos.txt: descomprima otra vez el ZIP completo.
  goto :fallo
)
".venv\Scripts\python.exe" -m pip install --no-index --find-links "%~dp0wheels" -r "%~dp0wheels\requisitos.txt"
if errorlevel 1 (
  echo.
  echo No se pudieron instalar las librerías: vea el mensaje de arriba.
  goto :fallo
)

rem --- 5. Sin .exe de pip ---------------------------------------------------------------------------
echo [5/7] Quitar los .exe que pip deja en .venv\Scripts ^(se usa python -m^)...
for %%F in (".venv\Scripts\*.exe") do (
  if /i not "%%~nxF"=="python.exe" if /i not "%%~nxF"=="pythonw.exe" del /q "%%F" 2>nul
)
set "QUEDAN="
for %%F in (".venv\Scripts\*.exe") do (
  if /i not "%%~nxF"=="python.exe" if /i not "%%~nxF"=="pythonw.exe" (
    echo   No se pudo borrar: .venv\Scripts\%%~nxF
    set "QUEDAN=1"
  )
)
if defined QUEDAN (
  echo Windows o el antivirus no dejó borrar esos archivos. No se intentó de otra forma: consulte con quien mantiene el Componedor.
  goto :fallo
)

rem --- 6. Carpetas de datos -------------------------------------------------------------------------
echo [6/7] Carpetas de datos...
for %%D in (planos firmas notas resultados editor simbolos simbolos\biblioteca _para_borrar data data\input data\input\bloques data\input\tablas data\input\ortofotos data\input\localizacion data\input\dxf data\cache_exportador data\cache_editor) do (
  if not exist "%%D\" mkdir "%%D"
)

rem --- 7. Revisión ----------------------------------------------------------------------------------
echo [7/7] Revisar la instalación...
echo.
".venv\Scripts\python.exe" -m componedor.cli revisar-instalacion --config componedor.json
if errorlevel 1 (
  echo.
  echo La instalación terminó, pero falta algo: vea la lista de arriba.
  goto :fallo
)
echo.
echo Listo. Abra el editor con doble clic en «Abrir editor.bat».
echo No mueva ni cambie de nombre esta carpeta: si lo hace, corra otra vez Instalar.bat.
pause
endlocal
exit /b 0

:fallo
echo.
echo La instalación no terminó. Corrija lo de arriba y corra otra vez Instalar.bat ^(no se pierde nada^).
pause
endlocal
exit /b 1
