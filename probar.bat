@echo off
cd /d "%~dp0"
if not exist .venv (echo Ejecuta primero iniciar.bat & pause & exit /b)
if not exist logs mkdir logs
echo Ejecutando pruebas...
.venv\Scripts\python -m pytest > logs\pruebas.txt 2>&1
type logs\pruebas.txt
pause
