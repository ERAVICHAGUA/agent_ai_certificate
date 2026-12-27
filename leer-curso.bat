@echo off
cd /d "%~dp0"
if not exist .venv (echo Ejecuta primero iniciar.bat & pause & exit /b)
.venv\Scripts\python -m backend.browser.asistente
pause
