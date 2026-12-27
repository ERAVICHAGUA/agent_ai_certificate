@echo off
cd /d "%~dp0"
if not exist .venv (echo Ejecuta primero iniciar.bat ^& pause & exit /b)
if not exist logs mkdir logs
.venv\Scripts\python scripts\verificar_qwen.py
pause
