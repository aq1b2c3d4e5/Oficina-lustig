@echo off
title Cerrar Oficina Lustig^&Sons
cd /d "%~dp0"
rem Apaga el servidor de la oficina: el proceso que atiende el puerto 8000 y el Python de esta carpeta
powershell -NoProfile -Command "$ids = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess); $ruta = (Resolve-Path '.venv' -ErrorAction SilentlyContinue).Path; if ($ruta) { $ids += @(Get-Process python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like \"$ruta*\" } | Select-Object -ExpandProperty Id) }; $ids = $ids | Where-Object { $_ } | Sort-Object -Unique; if ($ids) { $ids | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }; Write-Host 'Oficina cerrada.' } else { Write-Host 'La oficina no estaba abierta.' }"
timeout /t 2 >nul
