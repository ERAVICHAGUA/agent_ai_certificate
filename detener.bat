@echo off
cd /d "%~dp0"
if not exist logs mkdir logs
type nul > logs\DETENER
echo Automatizacion detenida. Usa reanudar.bat para volver a permitirla.
pause
