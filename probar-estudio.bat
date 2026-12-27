@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Ejecuta primero iniciar.bat & pause & exit /b 1)
if not exist logs mkdir logs
echo Probando Qwen3 real con la demo. Puede tardar unos minutos...
.venv\Scripts\python scripts\probar_estudio.py > logs\estudio-qwen.txt 2>&1
type logs\estudio-qwen.txt
pause
