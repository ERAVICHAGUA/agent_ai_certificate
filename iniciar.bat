@echo off
cd /d "%~dp0"
if not exist .venv py -3.11 -m venv .venv || goto error
.venv\Scripts\python -m pip install -q -r requirements.txt || goto error
.venv\Scripts\python -m playwright install chromium || goto error
echo Abre http://127.0.0.1:8000/docs en tu navegador. Ctrl+C para detener.
.venv\Scripts\python -m uvicorn backend.main:crear_app --factory --host 127.0.0.1 --port 8000
pause
exit /b
:error
echo Algo fallo. Copia el mensaje de arriba.
pause
