@echo off
rem Starts the development server on the local network. Stop it with Ctrl+C.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo Falta el entorno .venv con las dependencias del proyecto.
    exit /b 1
)
if not exist .env (
    echo Falta el archivo .env. Copia .env.example como .env y completalo.
    exit /b 1
)

"%PY%" -c "import sys; from dotenv import dotenv_values; v = dotenv_values('.env'); m = [k for k in ('DB_PASSWORD', 'SECRET_KEY') if not v.get(k) and not (k == 'DB_PASSWORD' and v.get('DATABASE_URL'))]; sys.exit('Falta completar en .env: ' + ', '.join(m) if m else 0)" || exit /b 1

rem Creates or updates the tables. If it is not possible, nothing is changed.
"%PY%" -m app.db.migrate
if errorlevel 1 (
    echo.
    echo No se pudo preparar la base de datos. El motivo esta arriba.
    echo Si es de conexion, revisa que PostgreSQL este iniciado y los datos DB_ del .env.
    exit /b 1
)

echo.
echo En esta notebook: http://localhost:8000
for /f "delims=" %%I in ('powershell -NoProfile -Command "(Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | Select-Object -First 1).IPv4Address.IPAddress"') do echo En la MacBook:     http://%%I:8000
echo Para detenerlo: Ctrl+C
echo.

"%PY%" -m uvicorn main:app --host 0.0.0.0 --port 8000 --no-proxy-headers --reload --reload-dir app --reload-dir services
