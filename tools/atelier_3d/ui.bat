@echo off
rem Atelier 3D : http://127.0.0.1:8780
if not defined ATELIER_RACINE echo Definis ATELIER_RACINE, voir README.md & pause & exit /b 1
if not defined TETE_WORKER_PYTHON set "TETE_WORKER_PYTHON=%ATELIER_RACINE%\AnatomyProject-9F\generation\sharp2\.sharp2-worker\Scripts\python.exe"
start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:8780/"
"%TETE_WORKER_PYTHON%" -I -u "%~dp0tete\atelier.py" 8780
pause
