@echo off
setlocal
cd /d "%~dp0"
if not exist .env (
  echo Falta .env. Copia .env.example y configura POSTGRES_PASSWORD y JWT_SECRET.
  pause
  exit /b 1
)
if not exist .env.demo (
  copy .env.demo.example .env.demo >nul
  echo Se creo .env.demo. Escribe SIMULACION_ADMIN_CLAVE ^(12 caracteres o mas^) y vuelve a ejecutar.
  notepad .env.demo
  exit /b 1
)
docker compose -p foodsave-demo --env-file .env --env-file .env.demo up -d --build
if errorlevel 1 (
  pause
  exit /b 1
)
echo FoodSave demo en vivo: http://localhost:3200  ^(API http://localhost:8100^)
echo La primera vez carga los datos y entrena el modelo: espera unos minutos.
start "" http://localhost:3200
exit /b 0
