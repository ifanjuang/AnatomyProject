@echo off
rem Une ou plusieurs photos vers une tete 3D. ATELIER_RACINE : dossier des outils et des modeles.
if not defined ATELIER_RACINE echo Definis ATELIER_RACINE, voir README.md & exit /b 1
if not defined TETE_WORKER_PYTHON set "TETE_WORKER_PYTHON=%ATELIER_RACINE%\AnatomyProject-9F\generation\sharp2\.sharp2-worker\Scripts\python.exe"
"%TETE_WORKER_PYTHON%" -I -u "%~dp0tete\tete.py" %*
