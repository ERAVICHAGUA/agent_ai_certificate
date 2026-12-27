@echo off
cd /d "%~dp0"
if not exist .venv (echo Ejecuta primero iniciar.bat & pause & exit /b)
if not exist logs mkdir logs
echo Midiendo la IA local, puede tardar unos minutos...
.venv\Scripts\python -m backend.ia.diagnostico > logs\ia.txt 2>&1
type logs\ia.txt
pause
