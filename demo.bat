@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Ejecuta primero iniciar.bat & pause & exit /b 1)
echo Deja esta ventana abierta. Cierrala para terminar.
.venv\Scripts\python scripts\servidor_demo.py
if errorlevel 1 pause
