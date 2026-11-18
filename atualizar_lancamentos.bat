@echo off
rem Busca agora os proximos lancamentos na loja Steam (sem chave) e grava no banco do JogoTeca.
rem A API ja faz isso sozinha ao ligar e a cada 24 horas; use este arquivo so para forcar.
cd /d "%~dp0backend"

if not exist .venv\Scripts\python.exe (
  echo Rode o iniciar.bat ao menos uma vez antes.
  pause
  exit /b 1
)

.venv\Scripts\python.exe -m app.rotina_lancamentos
echo.
pause
