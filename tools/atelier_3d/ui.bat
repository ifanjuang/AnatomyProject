@echo off
setlocal
if not defined ATELIER_RACINE (
  echo Definis ATELIER_RACINE, voir README.md
  exit /b 1
)
if not defined TETE_WORKER_PYTHON set "TETE_WORKER_PYTHON=%ATELIER_RACINE%\AnatomyProject-9F\generation\sharp2\.sharp2-worker\Scripts\python.exe"
pushd "%~dp0..\..\atelier" || exit /b 1
if not exist dist\index.html (
  echo Installer et compiler React selon atelier\README.md
  exit /b 1
)
start "Atelier Worker" "%TETE_WORKER_PYTHON%" -I -u "%~dp0tete\atelier.py" 8780
start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:8000/"
uv run --locked uvicorn server:app --host 127.0.0.1 --port 8000 --no-access-log
popd
