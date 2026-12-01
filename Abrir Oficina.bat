@echo off
title Oficina Lustig^&Sons
cd /d "%~dp0"

set PUERTO=8000
set URL=http://127.0.0.1:%PUERTO%
set LOG=data\servidor.log

echo.
echo   Oficina virtual Lustig^&Sons
echo   ---------------------------
echo.

rem --- 1. Si la oficina ya esta abierta, solo abre el navegador ---
call :responde 1
if %errorlevel%==0 goto abrir

rem --- 2. Primera vez: crear entorno e instalar dependencias ---
if not exist ".venv\Scripts\python.exe" (
    echo   Preparando la oficina por primera vez. Esto toma un par de minutos...
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo   No se encontro Python. Instalalo desde https://www.python.org/downloads/
        echo   y marca la opcion "Add python.exe to PATH". Luego vuelve a abrir este archivo.
        goto error
    )
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
    ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
    if errorlevel 1 (
        echo   No se pudieron instalar las dependencias. Revisa tu conexion a internet.
        goto error
    )
)
if not exist ".env" copy ".env.example" ".env" >nul
if not exist "data" mkdir data

rem --- 3. Si algo quedo pegado en el puerto, liberarlo ---
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort %PUERTO% -State Listen -ErrorAction SilentlyContinue; foreach ($x in $c) { $p = Get-Process -Id $x.OwningProcess -ErrorAction SilentlyContinue; if ($p -and $p.ProcessName -like 'python*') { Stop-Process -Id $p.Id -Force; Write-Host '  Se cerro una oficina anterior que no respondia.' } else { Write-Host ('  El puerto %PUERTO% esta ocupado por ' + $p.ProcessName + '. Cierra ese programa y vuelve a intentar.'); exit 1 } }; exit 0"
if errorlevel 1 goto error

rem --- 4. Iniciar el servidor en una ventana minimizada (con registro de errores) ---
echo   Encendiendo la oficina...
start "Oficina Lustig - servidor (cierra esta ventana para apagar la oficina)" /min cmd /c ".venv\Scripts\python.exe run.py > "%LOG%" 2>&1"

rem --- 5. Esperar a que responda (hasta 90 segundos) ---
call :responde 90
if errorlevel 1 (
    echo.
    echo   La oficina no respondio. Ultimas lineas del registro (%LOG%^):
    echo.
    powershell -NoProfile -Command "if (Test-Path '%LOG%') { Get-Content '%LOG%' -Tail 15 }"
    goto error
)

:abrir
echo   Lista. Abriendo el navegador...
start "" "%URL%"
timeout /t 2 >nul
exit /b 0

:responde
rem Devuelve 0 si la oficina responde dentro de %1 segundos
powershell -NoProfile -Command "for ($i=0; $i -lt %1; $i++) { try { $r = Invoke-WebRequest '%URL%/api/estado' -UseBasicParsing -TimeoutSec 3; if ($r.StatusCode -eq 200) { exit 0 } } catch { }; Start-Sleep -Milliseconds 900 }; exit 1"
exit /b %errorlevel%

:error
echo.
echo   Presiona una tecla para cerrar.
pause >nul
exit /b 1
